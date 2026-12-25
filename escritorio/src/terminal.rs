//! Una terminal: VTE pinta lo que manda el servidor y lo que se teclea sale por una función. No tiene pseudoterminal
//! propia: la orden corre en el servidor, que es quien sabe qué se ejecuta.

use std::cell::{Cell, RefCell};
use std::rc::Rc;

use gtk::prelude::*;
use gtk::{gdk, glib, pango};
use vte::prelude::*;

use crate::piezas::color;

const PALETA: [&str; 16] = [
    "#0b1026", "#ff6b4a", "#5cc8b8", "#f2c14e", "#a9c4ff", "#9b8cff", "#7fd6e8", "#cdd4ee", "#a3adcf", "#ff8f75", "#8fe0d3",
    "#ffd873", "#c4d6ff", "#bbb0ff", "#a8e6f2", "#ffffff",
];
/// «¿Estás bien?»: cualquier terminal contesta `ESC [ 0 n`. Puesta detrás de la foto, su respuesta dice que ya la ha leído.
const PREGUNTA: &[u8] = b"\x1b[5n";
const RESPUESTA: &str = "\x1b[0n";

/// Por qué no se le hace caso a lo que VTE dice que hay que mandar.
#[derive(Clone, Copy, PartialEq)]
enum Repintado {
    No,
    /// Llega la foto: aún puede venir más.
    Llegando,
    /// Ha llegado entera y falta que VTE acabe de leerla.
    Leyendo,
}

/// Lo que tiene que llevar el hueco sin cambiar para que la sesión se entere de su tamaño.
const QUIETO: std::time::Duration = std::time::Duration::from_millis(100);

type Medir = Rc<dyn Fn()>;

pub struct Terminal {
    pub nodo: gtk::Overlay,
    pub vte: vte::Terminal,
    medir: Medir,
    repintado: Rc<Cell<Repintado>>,
    tamano: Rc<Cell<(i64, i64)>>,
}

impl Terminal {
    /// `al_teclear` recibe lo que hay que mandar a la sesión; `al_medir`, las filas y columnas del hueco si no son las
    /// que tiene la sesión.
    pub fn nueva(
        filas: i64,
        columnas: i64,
        al_teclear: impl Fn(&str) + 'static,
        al_medir: impl Fn(i64, i64) + 'static,
    ) -> Terminal {
        let nodo = vte::Terminal::builder().hexpand(true).vexpand(true).scrollback_lines(10_000).allow_hyperlink(true).build();
        let paleta = PALETA.map(color);
        nodo.set_colors(Some(&color("#eef1ff")), Some(&color("#030511")), &paleta.iter().collect::<Vec<_>>());
        nodo.set_color_cursor(Some(&color("#f2c14e")));
        nodo.set_color_cursor_foreground(Some(&color("#030511")));
        nodo.set_color_highlight(Some(&color("#33406f")));
        let mut fuente =
            pango::FontDescription::from_string("JetBrains Mono, JetBrainsMono Nerd Font Mono, Noto Sans Mono, monospace Medium");
        fuente.set_absolute_size(15.0 * pango::SCALE as f64);
        nodo.set_font(Some(&fuente));
        nodo.set_cell_height_scale(1.15);
        nodo.set_size(columnas, filas);
        nodo.add_css_class("terminal");

        let repintado = Rc::new(Cell::new(Repintado::No));
        let estado = repintado.clone();
        let pendiente: Rc<RefCell<Option<Medir>>> = Rc::default();
        let al_acabar = pendiente.clone();
        nodo.connect_commit(move |_, texto, _| match estado.get() {
            Repintado::No => al_teclear(texto),
            // Lo que contesta VTE a preguntas que la herramienta hizo hace rato: ya se le respondió entonces.
            Repintado::Leyendo if texto.ends_with(RESPUESTA) => {
                estado.set(Repintado::No);
                let medir = al_acabar.borrow().clone();
                if let Some(medir) = medir {
                    glib::idle_add_local_once(move || medir());
                }
            }
            _ => {}
        });

        // VTE no avisa de su tamaño si no lleva pseudoterminal: lo dice un lienzo vacío que ocupa lo mismo.
        let tamano = Rc::new(Cell::new((filas, columnas)));
        let testigo = gtk::DrawingArea::new();
        let caja = gtk::Overlay::builder().child(&testigo).css_classes(["caja-de-terminal"]).build();
        caja.add_overlay(&nodo);
        let (suya, conocido, estado) = (nodo.downgrade(), tamano.clone(), repintado.clone());
        let medir: Medir = Rc::new(move || {
            let Some(suya) = suya.upgrade() else { return };
            let ahora = (suya.row_count(), suya.column_count());
            // A media foto no: tiene que llegar entera al tamaño con el que se hizo.
            if estado.get() == Repintado::No && suya.is_mapped() && conocido.replace(ahora) != ahora {
                al_medir(ahora.0, ahora.1);
            }
        });
        pendiente.replace(Some(medir.clone()));
        let (suyo, turno) = (medir.clone(), Rc::new(Cell::new(0u32)));
        testigo.connect_resize(move |_, _, _| {
            // Cuando avisa, VTE aún no ha repartido el hueco nuevo; y en una animación avisa a cada paso: vale el último.
            let (suyo, turnos, este) = (suyo.clone(), turno.clone(), turno.get().wrapping_add(1));
            turno.set(este);
            glib::timeout_add_local_once(QUIETO, move || {
                if turnos.get() == este {
                    suyo();
                }
            });
        });

        let teclas = gtk::EventControllerKey::new();
        teclas.set_propagation_phase(gtk::PropagationPhase::Capture);
        let copia = nodo.downgrade();
        teclas.connect_key_pressed(move |_, tecla, _, mas| {
            let Some(copia) = copia.upgrade() else { return glib::Propagation::Proceed };
            if !mas.contains(gdk::ModifierType::CONTROL_MASK | gdk::ModifierType::SHIFT_MASK) {
                return glib::Propagation::Proceed;
            }
            match tecla {
                gdk::Key::C => copia.copy_clipboard_format(vte::Format::Text),
                gdk::Key::V => copia.paste_clipboard(),
                _ => return glib::Propagation::Proceed,
            }
            glib::Propagation::Stop
        });
        nodo.add_controller(teclas);
        Terminal { nodo: caja, vte: nodo, medir, repintado, tamano }
    }

    /// Filas y columnas que caben en su hueco.
    pub fn cabe(&self) -> (i64, i64) {
        (self.vte.row_count(), self.vte.column_count())
    }

    pub fn escribir(&self, bytes: &[u8]) {
        self.vte.feed(bytes);
    }

    /// Empieza de cero, al tamaño que tiene ahora la sesión: lo siguiente que llega es su foto.
    pub fn repintar(&self, filas: i64, columnas: i64) {
        self.repintado.set(Repintado::Llegando);
        self.vte.reset(true, true);
        self.tamano.set((filas, columnas));
        self.vte.set_size(columnas, filas);
    }

    /// La foto ha llegado entera. Hasta que VTE la lea, lo que diga son respuestas a preguntas viejas.
    pub fn repintada(&self) {
        if self.repintado.get() == Repintado::Llegando {
            self.repintado.set(Repintado::Leyendo);
            self.vte.feed(PREGUNTA);
        }
    }

    /// Al volver a enseñarla: mientras no se veía, el hueco ha podido cambiar.
    pub fn enfocar(&self) {
        self.vte.grab_focus();
        let medir = self.medir.clone();
        glib::idle_add_local_once(move || medir());
    }

    #[cfg(test)]
    fn callada(&self) -> bool {
        self.repintado.get() != Repintado::No
    }
}

/// Lo que se le manda a una sesión.
#[derive(Debug, Clone, PartialEq)]
pub enum Envio {
    Teclas(String),
    /// Filas y columnas.
    Tamano(i64, i64),
}

/// Qué hacer con lo que queda tras un envío.
#[derive(Debug, Clone, Copy, PartialEq)]
pub enum Despues {
    Seguir,
    /// No ha llegado: lo que iba detrás se tira, y lo que se teclee luego se intenta mandar.
    Tirar,
    /// La sesión ya no está.
    Acabar,
}

/// Lo que se manda a una terminal, en orden y sin parar la ventana: un hilo lo junta y lo manda de uno en uno.
pub struct Cola(std::sync::mpsc::Sender<Envio>);

/// Caracteres por envío: un pegado largo sale en varios.
const TROZO: usize = 8192;

impl Cola {
    pub fn nueva(mandar: impl Fn(&Envio) -> Despues + Send + 'static) -> Cola {
        let (enviar, recibir) = std::sync::mpsc::channel::<Envio>();
        let hilo = std::thread::Builder::new().name("teclas".into());
        hilo.spawn(move || {
            while let Ok(primero) = recibir.recv() {
                for envio in juntar(std::iter::once(primero).chain(recibir.try_iter())) {
                    match mandar(&envio) {
                        Despues::Seguir => {}
                        Despues::Tirar => break,
                        Despues::Acabar => return,
                    }
                }
            }
        })
        .expect("no se pudo crear el hilo de las teclas");
        Cola(enviar)
    }

    pub fn mandar(&self, envio: Envio) {
        let _ = self.0.send(envio);
    }
}

/// Las teclas seguidas van juntas, en trozos, y de varios tamaños seguidos solo vale el último.
fn juntar(envios: impl Iterator<Item = Envio>) -> Vec<Envio> {
    let mut juntos: Vec<Envio> = Vec::new();
    for envio in envios {
        match (juntos.last_mut(), envio) {
            (Some(Envio::Teclas(antes)), Envio::Teclas(texto)) => antes.push_str(&texto),
            (Some(antes @ Envio::Tamano(..)), tamano @ Envio::Tamano(..)) => *antes = tamano,
            (_, envio) => juntos.push(envio),
        }
    }
    let partir = |envio| match envio {
        Envio::Teclas(texto) => en_trozos(&texto).map(|trozo| Envio::Teclas(trozo.into())).collect(),
        otro => vec![otro],
    };
    juntos.into_iter().flat_map(partir).collect()
}

fn en_trozos(texto: &str) -> impl Iterator<Item = &str> {
    let resto = RefCell::new(texto);
    std::iter::from_fn(move || {
        let entero: &str = *resto.borrow();
        let corte = entero.char_indices().nth(TROZO).map_or(entero.len(), |(i, _)| i);
        let (trozo, sigue) = entero.split_at(corte);
        resto.replace(sigue);
        (!trozo.is_empty()).then_some(trozo)
    })
}

#[cfg(test)]
mod pruebas {
    use super::*;

    #[test]
    fn un_pegado_largo_sale_en_trozos_sin_partir_caracteres() {
        let texto = "ñ🙂".repeat(TROZO);
        let trozos: Vec<&str> = en_trozos(&texto).collect();
        assert_eq!(trozos.iter().map(|t| t.chars().count()).collect::<Vec<_>>(), [TROZO, TROZO]);
        assert_eq!(trozos.concat(), texto);
        assert_eq!(en_trozos("").count(), 0);
    }

    #[test]
    fn lo_seguido_se_junta_sin_cambiar_el_orden() {
        let tecla = |texto: &str| Envio::Teclas(texto.into());
        let envios = [tecla("a"), tecla("b"), Envio::Tamano(1, 2), Envio::Tamano(3, 4), tecla("c"), Envio::Tamano(5, 6)];
        assert_eq!(juntar(envios.into_iter()), [tecla("ab"), Envio::Tamano(3, 4), tecla("c"), Envio::Tamano(5, 6)]);
    }

    #[test]
    fn las_teclas_llegan_en_orden_y_al_acabar_la_sesion_se_deja_de_mandar() {
        let (enviar, recibir) = std::sync::mpsc::channel();
        let cola = Cola::nueva(move |envio| {
            let Envio::Teclas(texto) = envio else { unreachable!() };
            enviar.send(texto.clone()).unwrap();
            if texto.ends_with('.') {
                Despues::Acabar
            } else {
                Despues::Seguir
            }
        });
        "hola, ñandú.".chars().for_each(|letra| cola.mandar(Envio::Teclas(letra.into())));
        let mut llegado = String::new();
        while let Ok(trozo) = recibir.recv() {
            llegado += &trozo;
        }
        assert_eq!(llegado, "hola, ñandú.");
    }

    #[test]
    fn tras_un_corte_se_tira_lo_que_quedaba_y_se_sigue_mandando() {
        let (enviar, recibir) = std::sync::mpsc::channel();
        let cola = Cola::nueva(move |envio| {
            let Envio::Teclas(texto) = envio else { unreachable!() };
            enviar.send(texto.chars().next().unwrap()).unwrap();
            if texto.starts_with('x') {
                Despues::Tirar
            } else {
                Despues::Seguir
            }
        });
        // Dos trozos: el segundo empieza por «y» y no llega a salir.
        cola.mandar(Envio::Teclas("x".repeat(TROZO) + "y"));
        assert_eq!(recibir.recv(), Ok('x'));
        cola.mandar(Envio::Teclas("z".into()));
        assert_eq!(recibir.recv(), Ok('z'));
    }

    /// Necesita pantalla: `cargo test -- --ignored`, dentro de una sesión gráfica.
    #[test]
    #[ignore]
    fn repintar_no_contesta_a_las_preguntas_de_antes() {
        gtk::init().unwrap();
        let mandado: Rc<RefCell<String>> = Rc::default();
        let suyo = mandado.clone();
        let terminal = Terminal::nueva(24, 80, move |texto| suyo.borrow_mut().push_str(texto), |_, _| {});
        let ventana = gtk::Window::builder().child(&terminal.nodo).build();
        ventana.present();
        let esperar = |vale: &dyn Fn() -> bool| {
            let limite = std::time::Instant::now() + std::time::Duration::from_secs(5);
            while !vale() {
                assert!(std::time::Instant::now() < limite, "no llega; mandado: {:?}", mandado.borrow());
                glib::MainContext::default().iteration(false);
            }
        };
        const PREGUNTAS: &[u8] = b"hola \x1b[c\x1b[6n\x1b]11;?\x07";
        terminal.repintar(24, 80);
        terminal.escribir(PREGUNTAS);
        terminal.repintada();
        esperar(&|| !terminal.callada());
        // Con margen: VTE contesta después de volver de `feed`, y sin el filtro las respuestas llegarían ahora.
        let despues = std::time::Instant::now() + std::time::Duration::from_millis(300);
        esperar(&|| std::time::Instant::now() > despues);
        assert_eq!(*mandado.borrow(), "", "la foto ha contestado");
        // Con la sesión en marcha sí se contesta: si no, esta prueba no distinguiría nada.
        terminal.escribir(PREGUNTAS);
        esperar(&|| mandado.borrow().contains("rgb:"));
    }
}
