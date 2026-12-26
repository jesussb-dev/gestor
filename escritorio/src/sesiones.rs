//! El centro de la cabina: el hueco por el que se ve la escena, con su leyenda, y debajo las sesiones del proyecto.

use std::cell::{Cell, RefCell};
use std::collections::{HashMap, HashSet};
use std::rc::{Rc, Weak};
use std::time::Duration;

use adw::prelude::*;

use crate::agentes::Marcha;
use crate::cabecera::nombre_de_herramienta;
use crate::datos::{Coste, Detalle, Herramienta, Hilo, Sesion};
use crate::escena::{Escena, SIN_GRAFICA};
use crate::idioma::{cifra, coincide, en_dolares, en_miles, t, t_con};
use crate::piezas::{
    boton, boton_con, boton_de_icono, buscar_por_nombre, color, columna, cuenta, etiqueta, fila, franja, icono, luz, medidor,
    muelle, parrafo, pintar_redondo, recortada, trazos, vaciar, Lienzo, CORAL, ORO, TINTA_2, TINTA_3, VERDE,
};
use crate::tiempo::cuando;
use crate::ventana::{Accion, Acciones};

/// Todo lo que hace falta para pintar un proyecto.
#[derive(Clone, Copy)]
pub struct Contenido<'a> {
    pub detalle: &'a Detalle,
    /// Con la que se abre la sesión nueva, y la que se ha pulsado sin que se pueda usar.
    pub herramienta: Option<&'a Herramienta>,
    pub sin_poder: Option<&'a Herramienta>,
    pub marcha: &'a Marcha,
    pub coste: Option<&'a Coste>,
    pub aviso: u64,
    /// De cada hilo abierto en el panel, la sesión que hay en su terminal.
    pub abiertas: &'a HashMap<String, String>,
}

#[derive(Clone, Copy, PartialEq)]
enum Orden {
    Recientes,
    Contexto,
    Coste,
}

/// Las sesiones en el orden pedido. Las que no tienen el dato, al final.
fn ordenar(sesiones: &[Sesion], orden: Orden) -> Vec<Sesion> {
    let mut puestas = sesiones.to_vec();
    match orden {
        Orden::Recientes => puestas.sort_by(|a, b| b.fecha.cmp(&a.fecha)),
        Orden::Contexto => puestas.sort_by_key(|sesion| std::cmp::Reverse(sesion.contexto)),
        Orden::Coste => puestas.sort_by(|a, b| b.coste.unwrap_or(-1.0).total_cmp(&a.coste.unwrap_or(-1.0))),
    }
    puestas
}

/// Lo que mira el buscador de cada sesión: también encuentra «opencode».
pub fn texto_de(sesion: &Sesion) -> String {
    let otra = if sesion.herramienta == "claude-code" { "" } else { nombre_de_herramienta(&sesion.herramienta) };
    format!("{} {} {otra}", sesion.titulo, sesion.rama)
}

/// El contexto que llena un medidor: el mayor de todas, y como poco dos umbrales.
pub fn maximo_de(sesiones: &[Sesion], aviso: u64) -> f64 {
    sesiones.iter().filter_map(|sesion| sesion.contexto).fold(2 * aviso, u64::max) as f64
}

/// Las filas de la rejilla se reparten el alto a partes iguales: con 14 y 13, el visor y la lista quedan como en la web.
const FILAS: (i32, i32) = (14, 13);
/// Desde este ancho, cada sesión va en una sola línea.
const ANCHO_DE_UNA_LINEA: f64 = 768.0;
/// Lo que se espera a que se confirme un borrado antes de quitar la pregunta.
const CONFIRMAR: Duration = Duration::from_secs(30);

pub struct Centro {
    pub nodo: gtk::Grid,
    pub visor: gtk::Overlay,
    pub leyenda: gtk::Box,
    pub panel: gtk::Box,
    umbral: gtk::Label,
    /// Lo que no se pudo leer: la lista sigue con lo demás.
    avisos: gtk::Box,
    lista: Rc<Lista>,
}

/// Las sesiones, el umbral de contexto y cuáles están abiertas en el panel.
type Datos = (Vec<Sesion>, u64, HashMap<String, String>);

/// Una sesión en la lista: su fila y el botón que la elige.
struct Fila {
    nodo: gtk::Box,
    elegir: gtk::Button,
}

impl Fila {
    fn marcar(&self, elegida: bool) {
        if elegida {
            self.nodo.add_css_class("elegida");
        } else {
            self.nodo.remove_css_class("elegida");
        }
        let pulsado = if elegida { gtk::AccessibleTristate::True } else { gtk::AccessibleTristate::False };
        self.elegir.update_state(&[gtk::accessible::State::Pressed(pulsado)]);
    }
}

/// La lista de sesiones, que se vuelve a pintar al cambiar de orden o de ancho.
pub struct Lista {
    caja: gtk::Box,
    cuantas: gtk::Box,
    selector: gtk::Box,
    orden: Cell<Orden>,
    ancha: Cell<bool>,
    datos: RefCell<Option<Datos>>,
    acciones: Acciones,
    proyecto: RefCell<String>,
    elegida: RefCell<Option<String>>,
    filas: RefCell<HashMap<String, Fila>>,
    planetas: RefCell<Vec<Hilo>>,
    busqueda: RefCell<String>,
    /// La conversación que se ha pedido borrar y espera el sí, y cuántas veces se ha pedido: cada una caduca por su lado.
    borrando: RefCell<Option<String>>,
    peticiones: Cell<u64>,
    escena: RefCell<Weak<Escena>>,
}

fn leyenda() -> (gtk::Box, gtk::Label) {
    let glifo = |dibujo: fn(&gtk::Snapshot)| {
        let hecho = Lienzo::nuevo(26, 12, move |_, foto, _, _| dibujo(foto));
        hecho.set_valign(gtk::Align::Center);
        hecho
    };
    fn punto(foto: &gtk::Snapshot, x: f32, r: f32, tono: &str) {
        pintar_redondo(foto, x - r, 6.0 - r, 2.0 * r, 2.0 * r, &color(tono));
    }
    let lejos = glifo(|foto| {
        pintar_redondo(foto, 4.0, 5.5, 18.0, 1.0, &color(TINTA_3));
        punto(foto, 4.0, 3.0, ORO);
        punto(foto, 22.0, 2.2, TINTA_2);
    });
    let grande = glifo(|foto| {
        punto(foto, 5.0, 2.0, VERDE);
        punto(foto, 18.0, 5.0, VERDE);
    });
    let anillo = glifo(|foto| {
        let trazo = gtk::gsk::Path::parse("M3 6a10 4.2 0 1 0 20 0a10 4.2 0 1 0 -20 0z").expect("un trazo mal escrito");
        foto.append_stroke(&trazo, &gtk::gsk::Stroke::new(1.8), &color(ORO));
    });
    let hecha = columna(4, &[]);
    let umbral = etiqueta("", &["chico", "secundario"]);
    for (glifo, texto) in [
        (lejos, etiqueta(&t("Más lejos del astro, más contexto"), &["chico", "secundario"])),
        (grande, etiqueta(&t("Más grande, más coste"), &["chico", "secundario"])),
        (anillo, umbral.clone()),
    ] {
        hecha.append(&fila(9, &[glifo.upcast_ref(), texto.upcast_ref()]));
    }
    hecha.add_css_class("leyenda");
    hecha.set_halign(gtk::Align::Start);
    hecha.set_valign(gtk::Align::End);
    hecha.set_can_target(false);
    (hecha, umbral)
}

impl Centro {
    pub fn nuevo(con_escena: bool, acciones: &Acciones) -> Centro {
        let (leyenda, umbral) = leyenda();
        let girar = etiqueta(&t("Arrastra para girar"), &["menor", "girar"]);
        girar.set_halign(gtk::Align::End);
        girar.set_valign(gtk::Align::Start);
        girar.set_can_target(false);
        let suyas = acciones.clone();
        let apagar = boton_de_icono(trazos::SIN_PLANETA, 16, &t("Apagar la escena 3D"), &["de-cabecera"], move || {
            suyas(Accion::Escena(false))
        });
        apagar.set_halign(gtk::Align::End);
        apagar.set_valign(gtk::Align::Start);
        let hueco = gtk::Box::builder().hexpand(true).vexpand(true).build();
        let visor = gtk::Overlay::builder().child(&hueco).visible(con_escena).css_classes(["visor"]).build();
        visor.add_overlay(&leyenda);
        visor.add_overlay(&girar);
        visor.add_overlay(&apagar);
        visor.update_property(&[gtk::accessible::Property::Label(&t(
            "Las sesiones del proyecto, en órbita según el contexto que arrastran",
        ))]);

        let selector = fila(0, &[]);
        selector.add_css_class("selector");
        selector.set_valign(gtk::Align::Center);
        let lista = Rc::new(Lista {
            caja: columna(2, &[]),
            cuantas: fila(0, &[]),
            selector: selector.clone(),
            orden: Cell::new(Orden::Recientes),
            ancha: Cell::new(false),
            datos: RefCell::default(),
            acciones: acciones.clone(),
            proyecto: RefCell::default(),
            elegida: RefCell::default(),
            filas: RefCell::default(),
            planetas: RefCell::default(),
            busqueda: RefCell::default(),
            borrando: RefCell::default(),
            peticiones: Cell::new(0),
            escena: RefCell::default(),
        });
        let mut primero: Option<gtk::ToggleButton> = None;
        for (cual, rotulo) in [(Orden::Recientes, t("Recientes")), (Orden::Contexto, t("Contexto")), (Orden::Coste, t("Coste"))] {
            let uno = gtk::ToggleButton::builder().label(rotulo).active(primero.is_none()).build();
            uno.set_group(primero.as_ref());
            let suya = Rc::downgrade(&lista);
            uno.connect_toggled(move |uno| {
                if let Some(lista) = suya.upgrade().filter(|_| uno.is_active()) {
                    lista.orden.set(cual);
                    lista.pintar();
                }
            });
            selector.append(&uno);
            primero.get_or_insert(uno);
        }
        let titulo = etiqueta(&t("Sesiones"), &["texto", "gorda"]);
        let cabecera = fila(9, &[titulo.upcast_ref(), lista.cuantas.upcast_ref(), muelle().upcast_ref(), selector.upcast_ref()]);
        cabecera.add_css_class("cabecera-de-panel");
        if !con_escena && !SIN_GRAFICA.get() {
            let (suyas, rotulo) = (acciones.clone(), t("Encender la escena 3D"));
            let encender = boton_de_icono(trazos::PLANETA, 16, &rotulo, &["de-cabecera"], move || suyas(Accion::Escena(true)));
            cabecera.insert_child_after(&encender, Some(&lista.cuantas));
        }
        lista.caja.add_css_class("lista-de-sesiones");
        let desplaza = gtk::ScrolledWindow::builder()
            .child(&lista.caja)
            .hscrollbar_policy(gtk::PolicyType::Never)
            .vexpand(true)
            .min_content_height(90)
            .build();
        let avisos = columna(0, &[]);
        avisos.add_css_class("avisos-de-sesiones");
        let dentro = columna(0, &[cabecera.upcast_ref(), avisos.upcast_ref(), desplaza.upcast_ref()]);
        let mide = adw::BreakpointBin::builder().child(&dentro).width_request(380).height_request(150).build();
        let ancha = adw::Breakpoint::new(adw::BreakpointCondition::new_length(
            adw::BreakpointConditionLengthType::MinWidth,
            ANCHO_DE_UNA_LINEA,
            adw::LengthUnit::Px,
        ));
        for (llega, valor) in [(true, true), (false, false)] {
            let suya = Rc::downgrade(&lista);
            let cambiar = move |_: &adw::Breakpoint| {
                // Se avisa a mitad de repartir el sitio: repintar entonces dejaría la lista a medias.
                let suya = suya.clone();
                gtk::glib::idle_add_local_once(move || {
                    if let Some(lista) = suya.upgrade() {
                        lista.ancha.set(valor);
                        lista.pintar();
                    }
                });
            };
            if llega {
                ancha.connect_apply(cambiar);
            } else {
                ancha.connect_unapply(cambiar);
            }
        }
        mide.add_breakpoint(ancha);
        let panel = gtk::Box::builder().css_classes(["panel"]).overflow(gtk::Overflow::Hidden).build();
        mide.set_hexpand(true);
        panel.append(&mide);

        let nodo = gtk::Grid::builder().row_homogeneous(true).hexpand(true).vexpand(true).build();
        if con_escena {
            nodo.attach(&visor, 0, 0, 1, FILAS.0);
            panel.set_margin_top(8);
            visor.set_margin_bottom(7);
        }
        nodo.attach(&panel, 0, FILAS.0, 1, FILAS.1);
        Centro { nodo, visor, leyenda, panel, umbral, avisos, lista }
    }

    /// Lo que se apunta o se elige en la escena se marca en la lista, y al revés.
    pub fn unir(&self, escena: &Rc<Escena>) {
        self.lista.escena.replace(Rc::downgrade(escena));
        escena.unir(&self.lista);
    }

    /// Con poco alto, las sesiones importan más que el cielo.
    pub fn plegar(&self, plegado: bool) {
        self.visor.set_visible(!plegado);
    }

    /// Solo las sesiones que contienen ese texto; las demás se atenúan en la escena.
    pub fn buscar(&self, busqueda: &str) {
        self.lista.busqueda.replace(busqueda.into());
        self.lista.pintar();
    }

    pub fn pintar(&self, contenido: &Contenido) {
        let Contenido { detalle, aviso, abiertas, .. } = *contenido;
        self.umbral.set_label(&t_con("Anillo dorado: {tokens} tokens", &[("tokens", &en_miles(aviso))]));
        vaciar(&self.avisos);
        self.avisos.set_visible(!detalle.aviso_sesiones.is_empty());
        for aviso in &detalle.aviso_sesiones {
            self.avisos.append(&parrafo(&gtk::glib::markup_escape_text(aviso), &["chico", "coral"]));
        }
        let otro = self.lista.proyecto.replace(detalle.nombre.clone()) != detalle.nombre;
        if otro {
            self.lista.borrando.replace(None);
        }
        // La elegida puede haber dejado paso a otra con un `/clear`: se sigue en su hilo.
        let en_su_hilo = |id: String| {
            let hilo = &detalle.sesiones.iter().find(|sesion| sesion.id == id)?.hilo;
            detalle.planetas.iter().find(|planeta| planeta.id == *hilo).map(|planeta| planeta.sesion.clone())
        };
        let elegida = self.lista.elegida.take().filter(|_| !otro).and_then(en_su_hilo);
        self.lista.elegida.replace(elegida);
        self.lista.planetas.replace(detalle.planetas.clone());
        self.lista.datos.replace(Some((detalle.en_lista(), aviso, abiertas.clone())));
        self.lista.pintar();
    }
}

impl Lista {
    fn en_la_escena(&self, hacer: impl FnOnce(&Escena)) {
        let escena = self.escena.borrow().upgrade();
        if let Some(escena) = escena {
            hacer(&escena);
        }
    }

    /// En la lista, un planeta es su sesión más reciente.
    fn mas_reciente(&self, planeta: Option<&str>) -> Option<String> {
        self.planetas.borrow().iter().find(|suyo| Some(suyo.id.as_str()) == planeta).map(|suyo| suyo.sesion.clone())
    }

    /// La de su planeta, si se apunta en la escena.
    pub fn sobrevolar(&self, planeta: Option<&str>) {
        let id = self.mas_reciente(planeta);
        for (suya, fila) in self.filas.borrow().iter() {
            if Some(suya) == id.as_ref() {
                fila.nodo.add_css_class("sobre");
            } else {
                fila.nodo.remove_css_class("sobre");
            }
        }
    }

    /// En la escena se elige un planeta; en la lista, una de sus sesiones.
    pub fn elegir(&self, id: Option<String>, desde_la_escena: bool) {
        let id = if desde_la_escena { self.mas_reciente(id.as_deref()) } else { id };
        let planeta = id.as_ref().and_then(|id| {
            let datos = self.datos.borrow();
            datos.as_ref()?.0.iter().find(|sesion| sesion.id == *id).map(|sesion| sesion.hilo.clone())
        });
        self.elegida.replace(id.clone());
        for (suya, fila) in self.filas.borrow().iter() {
            let elegida = Some(suya) == id.as_ref();
            fila.marcar(elegida);
            if elegida && desde_la_escena {
                if let Some(vista) = fila.nodo.ancestor(gtk::Viewport::static_type()).and_downcast::<gtk::Viewport>() {
                    vista.scroll_to(&fila.nodo, None);
                }
            }
        }
        self.en_la_escena(|escena| escena.seleccionar(planeta.as_deref()));
    }

    /// La primera pulsación pregunta en el sitio; si no se contesta, la pregunta se quita sola.
    fn pedir_borrar(self: &Rc<Self>, id: &str) {
        self.borrando.replace(Some(id.into()));
        let peticion = self.peticiones.get() + 1;
        self.peticiones.set(peticion);
        let suya = Rc::downgrade(self);
        gtk::glib::timeout_add_local_once(CONFIRMAR, move || {
            if let Some(lista) = suya.upgrade().filter(|lista| lista.peticiones.get() == peticion) {
                lista.dejar_de_borrar();
            }
        });
        self.pintar();
        self.enfocar(&format!("borrar-{id}"));
    }

    fn dejar_de_borrar(self: &Rc<Self>) {
        if self.borrando.take().is_some() {
            self.pintar();
        }
    }

    fn enfocar(&self, nombre: &str) {
        if let Some(suyo) = buscar_por_nombre(self.caja.upcast_ref(), nombre) {
            suyo.grab_focus();
        }
    }

    fn pregunta(self: &Rc<Self>, sesion: &Sesion) -> gtk::Widget {
        let mut texto =
            t("¿Borrar esta conversación? No se puede deshacer: ya no se podrá reanudar. Su coste sigue en el libro.");
        if sesion.enlazadas > 1 {
            texto = format!("{texto} {}", t("Se borra solo la última: aquí quedará la de antes de su /clear."));
        }
        let texto = parrafo(&gtk::glib::markup_escape_text(&texto), &["chico", "secundario"]);
        texto.set_hexpand(true);
        let (suya, id) = (Rc::downgrade(self), sesion.id.clone());
        let borrar = boton(Some(trazos::PAPELERA), &t("Borrar"), &["boton", "de-peligro"], move || {
            if let Some(lista) = suya.upgrade() {
                lista.dejar_de_borrar();
                (lista.acciones)(Accion::Borrar(id.clone()));
            }
        });
        borrar.set_widget_name(&format!("borrar-{}", sesion.id));
        let (suya, id) = (Rc::downgrade(self), sesion.id.clone());
        let cancelar = boton_con(&etiqueta(&t("Cancelar"), &["enlazado"]), &["suelto"], move || {
            if let Some(lista) = suya.upgrade() {
                lista.dejar_de_borrar();
                lista.enfocar(&format!("pedir-borrar-{id}"));
            }
        });
        let hecha = fila(9, &[texto.upcast_ref(), borrar.upcast_ref(), cancelar.upcast_ref()]);
        hecha.add_css_class("recuadro");
        hecha.add_css_class("de-coral");
        hecha.set_margin_top(7);
        hecha.upcast()
    }

    /// Al volver a pintar, el teclado se queda en el mismo botón, si estaba en uno de la lista.
    fn pintar(self: &Rc<Self>) {
        let foco = self.caja.root().and_then(|raiz| raiz.focus()).filter(|foco| foco.is_ancestor(&self.caja));
        let foco = foco.map(|foco| foco.widget_name());
        self.poner_filas();
        if let Some(foco) = foco {
            self.enfocar(&foco);
        }
    }

    fn poner_filas(self: &Rc<Self>) {
        let datos = self.datos.borrow();
        let Some((sesiones, aviso, abiertas)) = datos.as_ref() else { return };
        vaciar(&self.caja);
        vaciar(&self.cuantas);
        self.filas.borrow_mut().clear();
        // Si la fila que estaba bajo el puntero ya no existe, no avisa de que se ha salido de ella.
        self.en_la_escena(|escena| escena.resaltar(None));
        self.selector.set_visible(sesiones.len() > 1);
        if sesiones.is_empty() {
            let texto = t("Aún no hay sesiones en esta carpeta. La primera la abre el botón «Nueva sesión».");
            self.caja.append(&parrafo(&texto, &["texto", "secundario", "vacio"]));
            return;
        }
        let busqueda = self.busqueda.borrow();
        let halladas: Vec<Sesion> = sesiones.iter().filter(|sesion| coincide(&texto_de(sesion), &busqueda)).cloned().collect();
        let suyos: HashSet<String> = halladas.iter().map(|sesion| sesion.hilo.clone()).collect();
        self.en_la_escena(|escena| escena.filtrar((!busqueda.is_empty()).then_some(suyos)));
        self.cuantas.append(&if busqueda.is_empty() {
            cuenta(sesiones.len())
        } else {
            cuenta(t_con("{n} de {total}", &[("n", &halladas.len()), ("total", &sesiones.len())]))
        });
        if halladas.is_empty() {
            let texto = t_con("Ninguna sesión contiene «{busqueda}».", &[("busqueda", &*busqueda)]);
            self.caja.append(&parrafo(&gtk::glib::markup_escape_text(&texto), &["texto", "secundario", "vacio"]));
            return;
        }
        let maximo = maximo_de(sesiones, *aviso);
        for sesion in ordenar(&halladas, self.orden.get()) {
            self.caja.append(&self.una(&sesion, *aviso, maximo, abiertas));
        }
    }

    fn una(self: &Rc<Self>, sesion: &Sesion, aviso: u64, maximo: f64, abiertas: &HashMap<String, String>) -> gtk::Widget {
        let (ancha, pesada) = (self.ancha.get(), sesion.contexto.is_some_and(|n| n >= aviso));
        let tono = if pesada {
            CORAL
        } else if sesion.contexto.is_some() {
            VERDE
        } else {
            TINTA_3
        };
        let titulo = recortada(&sesion.nombre(), &["texto", "negrita"]);
        let datos = fila(
            11,
            &[fila(4, &[icono(trazos::RELOJ, 12).upcast_ref(), etiqueta(&cuando(&sesion.fecha), &[]).upcast_ref()]).upcast_ref()],
        );
        if sesion.herramienta != "claude-code" {
            let suya = etiqueta(nombre_de_herramienta(&sesion.herramienta), &["de-herramienta"]);
            datos.append(&suya);
        }
        if !sesion.rama.is_empty() {
            datos.append(&fila(4, &[icono(trazos::RAMA, 12).upcast_ref(), recortada(&sesion.rama, &["mono"]).upcast_ref()]));
        }
        datos.add_css_class("menor");
        let textos = columna(2, &[titulo.upcast_ref(), datos.upcast_ref()]);
        textos.set_hexpand(true);
        textos.set_valign(gtk::Align::Center);

        let tokens = etiqueta(&sesion.contexto.map_or("—".into(), en_miles), &["texto", "gorda", "cifras"]);
        if pesada {
            tokens.add_css_class("coral");
        }
        tokens.set_width_request(46);
        tokens.set_xalign(1.0);
        let barra = medidor(sesion.contexto.unwrap_or(0) as f64 / maximo, aviso as f64 / maximo, pesada);
        let contexto = fila(9, &[barra.upcast_ref(), tokens.upcast_ref()]);
        contexto.set_tooltip_text(Some(&match sesion.contexto {
            None => t("Sin turnos"),
            Some(n) => t_con("{n} tokens de contexto", &[("n", &cifra(n))]),
        }));
        let coste = etiqueta(&sesion.coste.map_or(String::new(), en_dolares), &["texto", "secundario", "cifras"]);
        coste.set_width_request(if ancha { 88 } else { 77 });
        coste.set_xalign(1.0);

        let rejilla = gtk::Grid::builder().column_spacing(13).row_spacing(5).hexpand(true).build();
        let franja = franja(tono, sesion.contexto.is_some());
        if ancha {
            contexto.set_width_request(208);
            contexto.set_hexpand(false);
            contexto.set_valign(gtk::Align::Center);
            rejilla.attach(&franja, 0, 0, 1, 1);
            rejilla.attach(&textos, 1, 0, 1, 1);
            rejilla.attach(&contexto, 2, 0, 1, 1);
            rejilla.attach(&coste, 3, 0, 1, 1);
        } else {
            rejilla.attach(&franja, 0, 0, 1, 2);
            rejilla.attach(&textos, 1, 0, 1, 1);
            rejilla.attach(&coste, 2, 0, 1, 1);
            rejilla.attach(&contexto, 1, 1, 2, 1);
        }
        let botones = botones_de_reanudar(sesion, abiertas, &self.acciones);
        // Solo las de una herramienta que sabe borrarlas, y no la que está abierta en el panel.
        let se_borra = sesion.borrable && !abiertas.contains_key(&sesion.hilo);
        if se_borra {
            let (suya, id) = (Rc::downgrade(self), sesion.id.clone());
            let pedir = move || {
                if let Some(lista) = suya.upgrade() {
                    lista.pedir_borrar(&id);
                }
            };
            let clases = ["boton", "de-icono", "borra"];
            let pedir = boton_de_icono(trazos::PAPELERA, 13, &t("Borrar esta conversación"), &clases, pedir);
            pedir.set_widget_name(&format!("pedir-borrar-{}", sesion.id));
            botones.append(&pedir);
        }
        botones.set_valign(gtk::Align::Center);
        let elegir = gtk::Button::builder().child(&rejilla).hexpand(true).css_classes(["elegir-sesion"]);
        let elegir = elegir.accessible_role(gtk::AccessibleRole::ToggleButton).build();
        let (suya, id) = (Rc::downgrade(self), sesion.id.clone());
        elegir.connect_clicked(move |_| {
            if let Some(lista) = suya.upgrade() {
                lista.elegir(Some(id.clone()), false);
            }
        });
        elegir.set_widget_name(&format!("elegir-{}", sesion.id));
        let hecha = columna(0, &[fila(12, &[elegir.upcast_ref(), botones.upcast_ref()]).upcast_ref()]);
        if se_borra && self.borrando.borrow().as_ref() == Some(&sesion.id) {
            hecha.append(&self.pregunta(sesion));
        }
        let encima = gtk::EventControllerMotion::new();
        let (suya, planeta) = (Rc::downgrade(self), sesion.hilo.clone());
        encima.connect_enter(move |_, _, _| {
            if let Some(lista) = suya.upgrade() {
                lista.en_la_escena(|escena| escena.resaltar(Some(&planeta)));
            }
        });
        let suya = Rc::downgrade(self);
        encima.connect_leave(move |_| {
            if let Some(lista) = suya.upgrade() {
                lista.en_la_escena(|escena| escena.resaltar(None));
            }
        });
        hecha.add_controller(encima);
        hecha.set_vexpand(false); // la franja crece con su fila, no con la lista
        hecha.add_css_class("sesion");
        let suya = Fila { nodo: hecha.clone(), elegir };
        suya.marcar(self.elegida.borrow().as_ref() == Some(&sesion.id));
        self.filas.borrow_mut().insert(sesion.id.clone(), suya);
        hecha.upcast()
    }
}

/// «Reanudar» y su Konsole o, si ya está abierta en el panel, «Volver».
pub fn botones_de_reanudar(sesion: &Sesion, abiertas: &HashMap<String, String>, acciones: &Acciones) -> gtk::Box {
    let abierta = abiertas.get(&sesion.hilo);
    let (suyas, id) = (acciones.clone(), abierta.unwrap_or(&sesion.id).clone());
    let ir = move || suyas(Accion::Reanudar(id.clone()));
    if abierta.is_some() {
        let dentro = fila(6, &[luz(6, VERDE, true).upcast_ref(), etiqueta(&t("Volver"), &[]).upcast_ref()]);
        let volver = boton_con(&dentro, &["boton", "abierta"], ir);
        volver.set_tooltip_text(Some(&t("Esta sesión está abierta en el panel")));
        return fila(5, &[volver.upcast_ref()]);
    }
    let (suyas, id) = (acciones.clone(), sesion.id.clone());
    let en_konsole = move || suyas(Accion::EnKonsole(Some(id.clone())));
    let fuera = boton_de_icono(trazos::FUERA, 13, &t("Reanudar en Konsole"), &["boton", "de-icono"], en_konsole);
    fila(5, &[boton(Some(trazos::REPRODUCIR), &t("Reanudar"), &["boton"], ir).upcast_ref(), fuera.upcast_ref()])
}

#[cfg(test)]
mod pruebas {
    use super::*;

    #[test]
    fn las_sesiones_se_ordenan_y_las_que_no_tienen_el_dato_van_al_final() {
        let una = |id: &str, fecha: &str, contexto, coste| Sesion {
            id: id.into(),
            titulo: id.into(),
            fecha: fecha.into(),
            contexto,
            coste,
            rama: String::new(),
            herramienta: "claude-code".into(),
            hilo: id.into(),
            borrable: true,
            enlazadas: 1,
        };
        let sesiones = [
            una("a", "2026-12-01", None, Some(0.0)),
            una("b", "2026-12-03", Some(10), None),
            una("c", "2026-12-02", Some(90), Some(5.0)),
        ];
        let en = |orden| ordenar(&sesiones, orden).into_iter().map(|s| s.id).collect::<String>();
        assert_eq!([en(Orden::Recientes), en(Orden::Contexto), en(Orden::Coste)], ["bca", "cba", "cab"]);
        let de_otra = Sesion { rama: "umbrales".into(), herramienta: "opencode".into(), ..sesiones[0].clone() };
        assert!(["OPENCODE", "umbral", "a"].iter().all(|busca| coincide(&texto_de(&de_otra), busca)));
        assert!(!coincide(&texto_de(&sesiones[0]), "claude"), "de la de siempre no se dice, así que tampoco se busca");
    }
}
