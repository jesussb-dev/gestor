//! La ventana, con el reparto de la web: la escena al fondo, a toda la ventana, y encima la cabecera y una de las dos
//! vistas. La cabina tiene el proyecto a la izquierda, el sistema y las sesiones en el centro y las notas a la derecha; el
//! modo sesión, la terminal y, a su lado, «En vivo» o las tareas.

use std::cell::{Cell, RefCell};
use std::collections::{HashMap, HashSet};
use std::rc::Rc;
use std::sync::Arc;
use std::time::Duration;

use adw::prelude::*;
use gtk::gdk::ModifierType;
use gtk::{gio, glib};
use serde_json::{json, Value};

use crate::agentes::Marcha;
use crate::cabecera::{nombre_de_herramienta, Cabecera};
use crate::datos::{
    self, Abierta, Archivadas, Baja, Cambiadas, Cargando, Costes, Cuotas, Detalle, Proyecto, Proyectos, Reglas, Vivo,
};
use crate::dialogo::Dialogo;
use crate::encuentro::{self, Opciones};
use crate::escena::{color_de_proyecto, Escena};
use crate::flujo::{self, Aviso, Suceso, REINTENTOS};
use crate::http::{con_consulta, Cliente, Fallo};
use crate::idioma::{t, t_con};
use crate::piezas::{
    barra, boton, boton_con, boton_de_icono, columna, cuenta, dar_el_teclado, etiqueta, fila, icono, luz, muelle, parrafo,
    recortada, sin_perder_el_teclado, trazos, vaciar, CORAL, TINTA_3, VERDE,
};
use crate::recuerdo::{self, Recuerdo};
use crate::registro::Registro;
use crate::sesiones::{Centro, Contenido};
use crate::terminal::{Cola, Despues, Envio, Terminal};
use crate::{alta, baja, identidad, notas, reglas, vivo};

mod marcha;

#[derive(Debug, Clone, PartialEq)]
pub enum Vista {
    Nada,
    Proyecto(String),
    Terminal(String),
}

/// Lo que se puede pedir desde cualquier parte de la ventana.
#[derive(Debug, Clone, PartialEq)]
pub enum Accion {
    VerProyecto(String),
    VerTerminal(String),
    /// Desde la cabina, a la sesión abierta que se vio la última vez.
    VerSesiones,
    Actualizar,
    Nueva,
    /// La última sesión de la carpeta, con una herramienta que sepa seguirla.
    Continuar,
    Reanudar(String),
    /// En la terminal de siempre: una sesión que reanudar o, sin ella, una nueva.
    EnKonsole(Option<String>),
    /// Con cuál se abre la sesión nueva de este proyecto; si no se puede usar, por qué.
    ElegirHerramienta(String),
    CancelarCarga,
    /// Si está viva, la primera vez pregunta.
    Cerrar(String),
    CerrarLaVista,
    /// ManAgents ha dejado de contestar: arrancar otro.
    Arrancar,
    /// Cerrar la ventana y también las sesiones.
    Salir,
    Ensanchar,
    /// Una de las caras de la columna de la derecha: vivo, tareas, bitacora o ficha.
    VerCara(String),
    /// Solo las tareas y sesiones del proyecto que contienen ese texto.
    Buscar(String),
    /// Quita la búsqueda y devuelve el teclado a donde estaba.
    DejarDeBuscar,
    Marcar {
        linea: u32,
        /// Tal como está escrita: si en el fichero ya no es esa, no se marca nada.
        texto: String,
        hecha: bool,
    },
    Archivar,
    VerArchivadas,
    /// Una conversación, ya confirmada en la lista.
    Borrar(String),
    Copiar(String),
    Obsidian,
    NuevoProyecto,
    BorrarProyecto,
    Reglas,
    /// Arrancar o parar un servicio.
    MandarAlServicio {
        id: String,
        que: &'static str,
    },
    LeerServicio(String),
    /// Adjuntar, parar, conservar o borrar un agente.
    MandarAlAgente {
        id: String,
        que: &'static str,
    },
    /// Su registro o su informe.
    LeerAgente {
        id: String,
        informe: bool,
    },
    /// Si se borra ese agente; sin él, deja de preguntarlo.
    PreguntarPorAgente(Option<String>),
    /// Los agentes más antiguos, o solo los últimos.
    VerAnteriores,
    /// Un agente sobre la tarea de esa línea, ya elegido el modelo.
    Lanzar {
        linea: u32,
        texto: String,
        modelo: datos::Modelo,
    },
    /// El informe de la tarea por revisar de esa línea.
    LeerInformeDe(u32),
    InformesGuardados,
    /// Una dirección, en el navegador.
    AbrirEnlace(String),
    Idioma(String),
    /// Encender o apagar la escena 3D, y recordarlo.
    Escena(bool),
    /// Este equipo no da OpenGL: se sigue sin escena.
    SinGrafica,
}

pub type Acciones = Rc<dyn Fn(Accion)>;

struct Sesion {
    datos: datos::Terminal,
    vivo: Option<Vivo>,
    terminal: Terminal,
    /// Si está viva, para lo que se teclea: a una terminada no se le manda nada.
    escucha: Rc<Cell<bool>>,
    /// Ha salido en la foto que está llegando.
    vista: bool,
    /// Su planeta, que con `/clear` sigue siendo el mismo.
    planeta: Option<String>,
}

/// La sesión viva que se ha pedido cerrar una vez: su botón dice «¿Cerrar?» un momento.
#[derive(Debug, Clone, PartialEq)]
struct PorCerrar {
    id: String,
    /// Desde la cabecera de la terminal, y no desde su pestaña.
    de_cabecera: bool,
}

/// Lo que dura el «¿Cerrar?».
const CONFIRMAR: Duration = Duration::from_secs(4);
/// Tras abrir una sesión, lo que se tarda en atender otra petición igual: es un doble clic.
const DOBLE_CLIC: Duration = Duration::from_millis(1500);
/// Cada cuánto se pregunta si la herramienta ya ha instalado lo de sus plugins, y lo que suele tardar (en segundos).
const CADA_CARGA: Duration = Duration::from_millis(1500);
const CARGA_SUELE: f64 = 180.0;
/// La línea de estado de Claude Code apunta la cuota poco después de acabar el turno: se pide ahora y otra vez luego.
const CUOTA_LUEGO: Duration = Duration::from_secs(4);

struct Panel {
    cliente: Arc<Cliente>,
    opciones: Opciones,
    ventana: adw::ApplicationWindow,
    avisos: adw::ToastOverlay,
    ultimo_aviso: RefCell<Option<adw::Toast>>,
    corte: adw::Banner,
    /// Lo que se ve mientras la herramienta instala lo de sus plugins.
    carga: gtk::Box,
    cabecera: Cabecera,
    escena: Option<Rc<Escena>>,
    vistas: gtk::Stack,
    // La cabina.
    identidad: gtk::Box,
    centro: Centro,
    notas: Caras,
    con_identidad: adw::OverlaySplitView,
    con_notas: adw::OverlaySplitView,
    // El modo sesión.
    titulo: gtk::Box,
    pie: gtk::Box,
    terminales: gtk::Stack,
    /// Una terminal sin sesión: dice cuánto cabe antes de abrir la primera.
    probeta: Terminal,
    lado: Caras,
    /// En su pestaña, encendida mientras la sesión trabaja.
    luz_de_vivo: gtk::Box,
    columna_viva: vivo::Columna,
    /// De qué sesión es lo que enseña.
    vivo_de: RefCell<String>,
    con_lado: adw::OverlaySplitView,
    ensanchar: gtk::Button,
    cierre: gtk::Button,
    acciones: Acciones,
    proyectos: RefCell<Proyectos>,
    costes: RefCell<Costes>,
    cuotas: RefCell<Cuotas>,
    detalle: RefCell<Option<Detalle>>,
    /// Los servicios y los agentes. También la leen los botones de lanzar de las tareas.
    marcha: Rc<RefCell<Marcha>>,
    /// Cada vez que se empieza a vigilar deja sin efecto la anterior; y las vueltas que lleva sin preguntar por los agentes.
    vuelta: Cell<u64>,
    sin_agentes: Cell<u32>,
    /// Las veces que se ha preguntado si se borra un agente: cada pregunta caduca por su lado.
    preguntas: Cell<u32>,
    /// La ventana donde se lee un registro o un informe, si está abierta.
    registro: RefCell<Option<Rc<Registro>>>,
    sesiones: RefCell<Vec<Sesion>>,
    vista: RefCell<Vista>,
    /// Lo de la última vez, hasta que llega la primera foto; y lo que se guarda para la siguiente.
    al_empezar: RefCell<Option<Recuerdo>>,
    recuerdo: RefCell<Recuerdo>,
    en_foto: Cell<bool>,
    /// Por qué no se habla con ManAgents, si no se habla.
    cortado: RefCell<Option<Fallo>>,
    por_cerrar: RefCell<Option<PorCerrar>>,
    /// Lo elegido en «Abrir con» para cada proyecto, y la que se ha pulsado sin que se pueda usar.
    herramienta_de: RefCell<HashMap<String, String>>,
    motivo_de: RefCell<HashMap<String, String>>,
    /// Cada petición de abrir deja sin efecto la espera de la anterior.
    espera: Cell<u64>,
    pedida: RefCell<Option<(String, Value)>>,
    /// Lo que no ha llegado a una terminal, desde el hilo de sus teclas.
    perdidas: async_channel::Sender<(String, Fallo)>,
    /// Lo que se busca, tal como se ha escrito; vacía, si no se busca.
    busqueda: RefCell<String>,
    /// Las tareas que se están marcando, por su línea.
    marcando: RefCell<HashSet<u32>>,
    /// Se ha pedido lo que enseña una ventana y aún no ha llegado: otro clic no abre otra.
    abriendo: Cell<bool>,
    /// De qué proyecto son las notas que se ven.
    notas_de: RefCell<String>,
    /// Lo que enseña cada parte: si no cambia, no se vuelve a pintar (se perdería el clic que estuviera a medias).
    pintado: RefCell<[String; 3]>,
}

/// Unas pestañas con icono y, debajo, lo que enseña la elegida.
struct Caras {
    nodo: gtk::Box,
    pila: gtk::Stack,
    botones: Vec<(&'static str, gtk::ToggleButton)>,
    /// Cuántas tareas quedan, en su pestaña.
    tareas: gtk::Box,
    /// La que se veía antes de buscar: con una búsqueda se ven las tareas encontradas.
    antes: Rc<Cell<Option<&'static str>>>,
}

impl Caras {
    fn nuevas(cuales: &[(&'static str, gtk::Widget, String)], acciones: &Acciones) -> Caras {
        let (pestanas, pila, tareas) = (fila(4, &[]), gtk::Stack::builder().vexpand(true).build(), fila(0, &[]));
        pestanas.add_css_class("pestanas");
        let mut botones: Vec<(&'static str, gtk::ToggleButton)> = Vec::new();
        let antes: Rc<Cell<Option<&'static str>>> = Rc::default();
        for (cual, marca, rotulo) in cuales {
            let dentro = fila(8, &[marca, etiqueta(rotulo, &[]).upcast_ref()]);
            if *cual == "tareas" {
                dentro.append(&tareas);
            }
            let boton = gtk::ToggleButton::builder().child(&dentro).active(botones.is_empty()).build();
            boton.set_group(botones.first().map(|(_, primero)| primero));
            // Con el ratón no se queda el teclado, que es de la terminal.
            boton.set_focus_on_click(false);
            let (suya, cual) = (pila.downgrade(), *cual);
            boton.connect_toggled(move |boton| {
                if let Some(pila) = suya.upgrade().filter(|_| boton.is_active()) {
                    pila.set_visible_child_name(cual);
                }
            });
            // Pulsar una pestaña acaba la búsqueda, si la hay, y se queda en ella.
            let (suya, acciones) = (antes.clone(), acciones.clone());
            boton.connect_clicked(move |_| {
                if suya.take().is_some() {
                    acciones(Accion::Buscar(String::new()));
                }
            });
            pestanas.append(&boton);
            pila.add_named(&gtk::Box::new(gtk::Orientation::Vertical, 0), Some(cual));
            botones.push((cual, boton));
        }
        let nodo = columna(0, &[pestanas.upcast_ref(), pila.upcast_ref()]);
        nodo.add_css_class("panel");
        nodo.set_overflow(gtk::Overflow::Hidden);
        Caras { nodo, pila, botones, tareas, antes }
    }

    fn ver(&self, cual: &str) {
        if let Some((_, boton)) = self.botones.iter().find(|(suya, _)| *suya == cual) {
            boton.set_active(true);
        }
    }

    fn se_ve(&self, cual: &str) -> bool {
        self.pila.visible_child_name().is_some_and(|suya| suya == cual)
    }

    fn poner(&self, cual: &str, contenido: &gtk::Widget) {
        let hueco: gtk::Box = self.pila.child_by_name(cual).and_downcast().expect("una cara que no existe");
        vaciar(&hueco);
        contenido.set_vexpand(true);
        hueco.append(contenido);
    }

    /// Con su barra de desplazamiento. Si ya la tenía, sigue por donde iba, salvo que lo que llega sea de otro proyecto.
    fn poner_largo(&self, cual: &str, contenido: &gtk::Widget, clase: &str, desde_arriba: bool) {
        contenido.add_css_class(clase);
        let hueco: gtk::Box = self.pila.child_by_name(cual).and_downcast().expect("una cara que no existe");
        let Some(desplaza) = hueco.first_child().and_downcast::<gtk::ScrolledWindow>() else {
            return self.poner(cual, &desplazable(contenido));
        };
        if let Some(vista) = desplaza.child().and_downcast::<gtk::Viewport>() {
            vista.set_child(Some(contenido));
        }
        if desde_arriba {
            desplaza.vadjustment().set_value(0.0);
        }
    }

    /// Pinta sus tareas otra vez sin que se muevan ni pierdan el teclado: sigue en la misma casilla o, al archivar, en
    /// el botón que enseña a dónde han ido.
    fn sin_moverse(&self, pintar: impl FnOnce()) {
        if sin_perder_el_teclado(&self.nodo, pintar).is_some_and(|perdido| perdido == "archivar") {
            dar_el_teclado(&self.nodo, "archivadas");
        }
    }

    fn buscar(&self, si: bool) {
        if si && self.antes.get().is_none() {
            let ahora = self.pila.visible_child_name();
            self.antes.set(self.botones.iter().map(|(cual, _)| *cual).find(|cual| ahora.as_deref() == Some(cual)));
            self.ver("tareas");
        } else if !si {
            if let Some(antes) = self.antes.take() {
                self.ver(antes);
            }
        }
    }

    /// Sin ficha no se cuenta nada.
    fn contar(&self, tareas: Option<usize>) {
        vaciar(&self.tareas);
        if let Some(tareas) = tareas {
            self.tareas.append(&cuenta(tareas));
        }
    }
}

/// Un contenido con su barra de desplazamiento.
fn desplazable(contenido: &impl IsA<gtk::Widget>) -> gtk::Widget {
    let hecho = gtk::ScrolledWindow::builder().child(contenido).hscrollbar_policy(gtk::PolicyType::Never).vexpand(true);
    hecho.build().upcast()
}

/// Los márgenes de la web alrededor de una columna: arriba, a la derecha, abajo y a la izquierda.
fn con_aire(widget: &impl IsA<gtk::Widget>, [arriba, derecha, abajo, izquierda]: [i32; 4]) {
    widget.set_margin_top(arriba);
    widget.set_margin_end(derecha);
    widget.set_margin_bottom(abajo);
    widget.set_margin_start(izquierda);
}

/// Una petición en otro hilo, para no parar la ventana.
pub async fn pedir<T: serde::de::DeserializeOwned + Send + 'static>(cliente: &Arc<Cliente>, ruta: String) -> Result<T, Fallo> {
    let cliente = cliente.clone();
    gio::spawn_blocking(move || cliente.pedir(&ruta)).await.unwrap_or(Err(Fallo::SinRespuesta))
}

pub async fn mandar<T: serde::de::DeserializeOwned + Send + 'static>(
    cliente: &Arc<Cliente>,
    ruta: &'static str,
    cuerpo: Value,
) -> Result<T, Fallo> {
    let cliente = cliente.clone();
    gio::spawn_blocking(move || cliente.mandar(ruta, &cuerpo)).await.unwrap_or(Err(Fallo::SinRespuesta))
}

/// Lo que miden las columnas de los lados, con sus márgenes: 344 y 420 px de panel, como en la web.
const DE_IDENTIDAD: f64 = 378.0;
const DE_NOTAS: f64 = 454.0;
/// Por debajo de este alto de ventana, las sesiones importan más que el cielo.
const ALTO_CON_CIELO: i32 = 640;

fn partida(
    contenido: &impl IsA<gtk::Widget>,
    lado: &impl IsA<gtk::Widget>,
    donde: gtk::PackType,
    ancho: [f64; 3],
) -> adw::OverlaySplitView {
    let hecha = adw::OverlaySplitView::builder()
        .content(contenido)
        .sidebar(lado)
        .sidebar_position(donde)
        .min_sidebar_width(ancho[0])
        .max_sidebar_width(ancho[1])
        .sidebar_width_fraction(ancho[2])
        .build();
    hecha.connect_collapsed_notify(|hecha| {
        if hecha.is_collapsed() {
            hecha.add_css_class("plegada");
        } else {
            hecha.remove_css_class("plegada");
        }
    });
    hecha
}

thread_local! {
    /// El panel de la ventana, que se va con ella. Al cambiar de idioma lo sustituye otro.
    static PANEL: RefCell<Option<Rc<Panel>>> = const { RefCell::new(None) };
}

/// Pone el contenido de la ventana, con el servidor ya contestando. Lo que devuelve sirve también para el que lo sustituya.
pub fn montar(ventana: &adw::ApplicationWindow, cliente: Arc<Cliente>, opciones: Opciones, con_escena: bool) -> Acciones {
    let anterior = PANEL.take();
    let primero = anterior.is_none();
    let acciones: Acciones = Rc::new(|accion| {
        let panel = PANEL.with_borrow(Clone::clone);
        if let Some(panel) = panel {
            panel.hacer(accion);
        }
    });
    let marca = |trazo| icono(trazo, 15).upcast::<gtk::Widget>();

    // La cabina.
    let identidad = columna(0, &[]);
    let del_proyecto = gtk::Box::builder().css_classes(["panel"]).overflow(gtk::Overflow::Hidden).build();
    del_proyecto.append(&desplazable(&identidad));
    identidad.add_css_class("del-proyecto");
    identidad.set_hexpand(true);
    con_aire(&del_proyecto, [15, 15, 19, 19]);
    let centro = Centro::nuevo(con_escena, &acciones);
    con_aire(&centro.nodo, [15, 0, 19, 0]);
    let notas = [
        ("tareas", marca(trazos::HECHO), t("Tareas")),
        ("bitacora", marca(trazos::LIBRO), t("Bitácora")),
        ("ficha", marca(trazos::DOCUMENTO), t("Ficha")),
    ];
    let notas = Caras::nuevas(&notas, &acciones);
    con_aire(&notas.nodo, [15, 19, 19, 15]);
    let con_notas = partida(&centro.nodo, &notas.nodo, gtk::PackType::End, [DE_NOTAS, DE_NOTAS, 0.5]);
    let con_identidad = partida(&con_notas, &del_proyecto, gtk::PackType::Start, [DE_IDENTIDAD, DE_IDENTIDAD, 0.5]);

    // El modo sesión.
    let titulo = fila(11, &[]);
    titulo.set_hexpand(true);
    let boton_de_cabecera = |trazo, rotulo: String, accion: Accion| {
        let suyas = acciones.clone();
        let boton = boton_de_icono(trazo, 16, &rotulo, &["de-cabecera"], move || suyas(accion.clone()));
        boton.set_focus_on_click(false);
        boton
    };
    let ensanchar = boton_de_cabecera(trazos::ENSANCHAR, t("Terminal a todo lo ancho"), Accion::Ensanchar);
    let cierre = boton_de_cabecera(trazos::ASPA, t("Cerrar la sesión"), Accion::CerrarLaVista);
    let copia = copia_la_seleccion();
    copia.set_visible(false);
    let arriba = fila(2, &[titulo.upcast_ref(), copia.upcast_ref(), ensanchar.upcast_ref(), cierre.upcast_ref()]);
    arriba.add_css_class("cabecera-de-terminal");
    let terminales = gtk::Stack::builder().vexpand(true).css_classes(["de-terminal"]).build();
    let probeta = Terminal::nueva(24, 80, |_| {}, |_, _| {});
    terminales.add_named(&probeta.nodo, Some("probeta"));
    let pie = fila(11, &[]);
    pie.add_css_class("pie-de-terminal");
    pie.set_visible(false);
    let de_la_terminal = columna(0, &[arriba.upcast_ref(), terminales.upcast_ref(), pie.upcast_ref()]);
    de_la_terminal.add_css_class("panel");
    de_la_terminal.set_overflow(gtk::Overflow::Hidden);
    con_aire(&de_la_terminal, [15, 0, 19, 19]);
    let luz_de_vivo = fila(0, &[]);
    let lado = [("vivo", luz_de_vivo.clone().upcast(), t("En vivo")), ("tareas", marca(trazos::HECHO), t("Tareas"))];
    let lado = Caras::nuevas(&lado, &acciones);
    lado.nodo.first_child().unwrap().add_css_class("bajas");
    let columna_viva = vivo::Columna::nueva(con_escena);
    lado.poner("vivo", columna_viva.nodo.upcast_ref());
    con_aire(&lado.nodo, [15, 19, 19, 15]);
    let con_lado = partida(&de_la_terminal, &lado.nodo, gtk::PackType::End, [370.0, 578.0, 0.286]);

    let vistas = gtk::Stack::builder().vexpand(true).build();
    vistas.add_named(&con_identidad, Some("cabina"));
    vistas.add_named(&con_lado, Some("sesion"));
    vistas.add_named(&sin_proyectos(&acciones), Some("vacia"));
    let cabecera = Cabecera::nueva(&acciones);
    let corte = adw::Banner::builder().button_label(t("Arrancarlo otra vez")).build();
    let suyas = acciones.clone();
    corte.connect_button_clicked(move |_| suyas(Accion::Arrancar));
    let encima = columna(0, &[cabecera.nodo.upcast_ref(), corte.upcast_ref(), vistas.upcast_ref()]);

    // Al fondo, la escena; mientras no se ve, el degradado de la web.
    let paneles = [del_proyecto.clone().upcast(), centro.panel.clone().upcast(), notas.nodo.clone().upcast()];
    let suyas = acciones.clone();
    // Se sabe al ir a pintarla, con la ventana a medio poner: se deja para después.
    let al_fallar = move || {
        let suyas = suyas.clone();
        glib::idle_add_local_once(move || suyas(Accion::SinGrafica));
    };
    let escena =
        con_escena.then(|| Rc::new(Escena::nueva(centro.visor.upcast_ref(), centro.leyenda.upcast_ref(), &paneles, al_fallar)));
    if let Some(escena) = &escena {
        centro.unir(escena);
    }
    let todo = gtk::Overlay::builder().css_classes(["fondo"]).build();
    let detras =
        escena.as_ref().map_or_else(|| gtk::Box::default().upcast(), |escena| escena.nodo.clone().upcast::<gtk::Widget>());
    let al_fondo = gtk::Box::default();
    detras.set_hexpand(true);
    al_fondo.append(&detras);
    todo.set_child(Some(&al_fondo));
    todo.add_overlay(&encima);
    todo.set_measure_overlay(&encima, true);
    let carga = columna(8, &[]);
    carga.add_css_class("carga");
    carga.set_halign(gtk::Align::Center);
    carga.set_valign(gtk::Align::End);
    carga.set_size_request(460, -1);
    carga.set_visible(false);
    todo.add_overlay(&carga);
    let avisos = adw::ToastOverlay::new();
    avisos.set_child(Some(&todo));
    // Los cortes de ancho van con el contenido, y no con la ventana, que no sabe quitarlos cuando se vuelve a montar.
    let a_medida = adw::BreakpointBin::builder().child(&avisos).width_request(620).height_request(440).build();
    ventana.set_content(Some(&a_medida));
    drop(anterior);

    // Con la ventana estrecha, las columnas se pliegan y cada una se saca con su botón de la cabecera.
    let estrecha = |hasta_donde: f64, plegadas: &[&adw::OverlaySplitView]| {
        let hasta =
            adw::BreakpointCondition::new_length(adw::BreakpointConditionLengthType::MaxWidth, hasta_donde, adw::LengthUnit::Px);
        let corte = adw::Breakpoint::new(hasta);
        for plegada in plegadas {
            corte.add_setter(*plegada, "collapsed", Some(&true.to_value()));
        }
        // En el modo sesión la cabecera lleva también la cuota: si no cede, no cabe y se sale media ventana.
        corte.add_setter(&cabecera.cuota_entera, "visible", Some(&false.to_value()));
        if hasta_donde <= 1240.0 {
            corte.add_setter(&cabecera.nombre, "visible", Some(&false.to_value()));
            corte.add_setter(&cabecera.buscador, "width-chars", Some(&3.to_value()));
        }
        if plegadas.len() > 1 {
            corte.add_setter(&cabecera.de_la_cuota, "visible", Some(&false.to_value()));
            corte.add_setter(&cabecera.buscador, "max-width-chars", Some(&3.to_value()));
        }
        a_medida.add_breakpoint(corte);
    };
    estrecha(1430.0, &[]);
    estrecha(1310.0, &[&con_notas]);
    estrecha(1240.0, &[&con_notas]);
    estrecha(980.0, &[&con_notas, &con_lado]);
    estrecha(900.0, &[&con_notas, &con_lado, &con_identidad]);
    let ancha = adw::BreakpointCondition::new_length(adw::BreakpointConditionLengthType::MinWidth, 1536.0, adw::LengthUnit::Px);
    let ancha = adw::Breakpoint::new(ancha);
    ancha.add_setter(&copia, "visible", Some(&true.to_value()));
    ancha.add_setter(&cabecera.cuota_con_nombre, "visible", Some(&true.to_value()));
    a_medida.add_breakpoint(ancha);

    let recuerdo = Recuerdo::leer(&recuerdo::fichero(opciones.demo));
    let (perdidas, sin_llegar) = async_channel::unbounded();
    let panel = Rc::new(Panel {
        cliente,
        opciones,
        ventana: ventana.clone(),
        avisos,
        ultimo_aviso: RefCell::default(),
        corte,
        carga,
        cabecera,
        escena,
        vistas,
        identidad,
        centro,
        notas,
        con_identidad,
        con_notas,
        titulo,
        pie,
        terminales,
        probeta,
        lado,
        luz_de_vivo,
        columna_viva,
        vivo_de: RefCell::default(),
        con_lado,
        ensanchar,
        cierre,
        acciones: acciones.clone(),
        proyectos: RefCell::default(),
        costes: RefCell::default(),
        cuotas: RefCell::default(),
        detalle: RefCell::default(),
        marcha: Rc::default(),
        vuelta: Cell::new(0),
        sin_agentes: Cell::new(0),
        preguntas: Cell::new(0),
        registro: RefCell::default(),
        sesiones: RefCell::default(),
        vista: RefCell::new(Vista::Nada),
        al_empezar: RefCell::new(Some(recuerdo.clone())),
        recuerdo: RefCell::new(recuerdo.clone()),
        en_foto: Cell::new(false),
        cortado: RefCell::default(),
        por_cerrar: RefCell::default(),
        herramienta_de: RefCell::default(),
        motivo_de: RefCell::default(),
        espera: Cell::new(0),
        pedida: RefCell::default(),
        perdidas,
        busqueda: RefCell::default(),
        marcando: RefCell::default(),
        abriendo: Cell::new(false),
        notas_de: RefCell::default(),
        pintado: RefCell::default(),
    });
    PANEL.set(Some(panel.clone()));
    panel.atender_al_tamano();
    panel.lado.ver(recuerdo.cara.as_deref().unwrap_or("vivo"));
    panel.notas.ver(recuerdo.pestana.as_deref().unwrap_or("tareas"));
    panel.atender_a_la_cara();
    panel.atender_al_teclado();
    panel.atender_a_si_se_ve();
    if recuerdo.ancha {
        panel.ensanchar(true);
    }
    panel.escuchar();
    panel.escuchar_lo_perdido(sin_llegar);
    glib::spawn_future_local(panel.empezar());
    if primero {
        ventana.connect_destroy(|_| drop(PANEL.take()));
    }
    acciones
}

/// El de la última vez, si sigue ahí; si no, el primero con ficha.
fn el_primero_que_se_ve(proyectos: &[Proyecto], recordado: Option<&str>) -> Option<String> {
    let recordado = proyectos.iter().find(|proyecto| Some(proyecto.nombre.as_str()) == recordado);
    let elegido = recordado.or_else(|| proyectos.iter().find(|proyecto| proyecto.tiene_ficha)).or(proyectos.first());
    elegido.map(|proyecto| proyecto.nombre.clone())
}

/// Lo que se ve cuando no hay ninguno.
fn sin_proyectos(acciones: &Acciones) -> gtk::Box {
    let como = t("Aparecen aquí las carpetas de tu directorio de proyectos y las fichas de la bóveda.");
    let suyas = acciones.clone();
    let crear = boton(Some(trazos::MAS), &t("Crear el primero"), &["boton"], move || suyas(Accion::NuevoProyecto));
    crear.set_halign(gtk::Align::Start);
    let titulo = etiqueta(&t("Todavía no hay proyectos"), &["h3"]);
    let hecho = columna(12, &[titulo.upcast_ref(), parrafo(&como, &["texto", "secundario"]).upcast_ref(), crear.upcast_ref()]);
    hecho.add_css_class("panel");
    hecho.add_css_class("inicio");
    hecho.set_halign(gtk::Align::Center);
    hecho.set_valign(gtk::Align::Center);
    hecho
}

/// Python da en negativo la señal que mató al proceso.
fn como_termino(codigo: Option<i32>) -> String {
    let motivo = match codigo {
        None => String::new(),
        Some(codigo) if codigo < 0 => format!(" ({})", t_con("señal {n}", &[("n", &-codigo)])),
        Some(codigo) => format!(" ({})", t_con("código {n}", &[("n", &codigo)])),
    };
    t_con("La sesión terminó{motivo}. Cierra la pestaña cuando quieras.", &[("motivo", &motivo)])
}

/// «Ctrl+Mayús+C copia la selección», con las teclas en su recuadro esté donde esté en la frase.
fn copia_la_seleccion() -> gtk::Box {
    let hecha = fila(6, &[]);
    hecha.set_valign(gtk::Align::Center);
    hecha.set_margin_end(9);
    let frase = t("{teclas} copia la selección");
    let (antes, despues) = frase.split_once("{teclas}").unwrap_or(("", &frase));
    for (texto, clases) in [(antes, "menor"), (&t("Ctrl+Mayús+C"), "tecla"), (despues, "menor")] {
        if !texto.trim().is_empty() {
            hecha.append(&etiqueta(texto.trim(), &[clases]));
        }
    }
    hecha
}

impl Panel {
    /// Los botones que sacan las columnas plegadas, y el cielo, que con poco alto deja su sitio a las sesiones.
    fn atender_al_tamano(self: &Rc<Self>) {
        for columna in [&self.con_identidad, &self.con_notas, &self.con_lado] {
            let suyo = Rc::downgrade(self);
            columna.connect_collapsed_notify(move |_| {
                if let Some(panel) = suyo.upgrade() {
                    panel.poner_botones_de_sacar();
                    panel.poner_margenes();
                }
            });
            let suyo = Rc::downgrade(self);
            columna.connect_show_sidebar_notify(move |_| {
                if let Some(panel) = suyo.upgrade() {
                    panel.poner_margenes();
                }
            });
        }
        let suyo = Rc::downgrade(self);
        self.cabecera.sacar_proyecto.connect_clicked(move |_| {
            if let Some(panel) = suyo.upgrade() {
                panel.con_identidad.set_show_sidebar(!panel.con_identidad.shows_sidebar());
            }
        });
        let suyo = Rc::downgrade(self);
        self.cabecera.sacar_notas.connect_clicked(move |_| {
            if let Some(panel) = suyo.upgrade() {
                let columna = if panel.en_sesion() { &panel.con_lado } else { &panel.con_notas };
                columna.set_show_sidebar(!columna.shows_sidebar());
            }
        });
        let suyo = Rc::downgrade(self);
        let plegar = move |ventana: &adw::ApplicationWindow| {
            if let Some(panel) = suyo.upgrade().filter(|panel| panel.escena.is_some()) {
                panel.centro.plegar(ventana.default_height() < ALTO_CON_CIELO);
            }
        };
        plegar(&self.ventana);
        self.ventana.connect_default_height_notify(plegar);
        self.poner_botones_de_sacar();
    }

    fn en_sesion(&self) -> bool {
        matches!(*self.vista.borrow(), Vista::Terminal(_))
    }

    /// Cuando una columna no está a su lado, el centro guarda él la distancia al borde de la ventana.
    fn poner_margenes(&self) {
        let hueco = |columna: &adw::OverlaySplitView| if columna.is_collapsed() || !columna.shows_sidebar() { 19 } else { 0 };
        self.centro.nodo.set_margin_end(hueco(&self.con_notas));
        self.centro.nodo.set_margin_start(hueco(&self.con_identidad));
        if let Some(terminal) = self.con_lado.content() {
            terminal.set_margin_end(hueco(&self.con_lado));
        }
    }

    fn poner_botones_de_sacar(&self) {
        let en_sesion = self.en_sesion();
        self.cabecera.sacar_proyecto.set_visible(!en_sesion && self.con_identidad.is_collapsed());
        self.cabecera.sacar_notas.set_visible(if en_sesion { &self.con_lado } else { &self.con_notas }.is_collapsed());
    }

    fn esta_abierta(&self, id: &str) -> bool {
        self.sesiones.borrow().iter().any(|sesion| sesion.datos.id == id)
    }

    fn enfocar(&self) {
        let Vista::Terminal(id) = &*self.vista.borrow() else { return };
        if let Some(sesion) = self.sesiones.borrow().iter().find(|sesion| sesion.datos.id == *id) {
            sesion.terminal.enfocar();
        }
    }

    fn recordar(&self, cambiar: impl FnOnce(&mut Recuerdo)) {
        let mut recuerdo = self.recuerdo.borrow_mut();
        let antes = recuerdo.clone();
        cambiar(&mut recuerdo);
        if *recuerdo != antes {
            recuerdo.guardar(&recuerdo::fichero(self.opciones.demo));
        }
    }

    /// Se recuerda si la columna de la sesión enseña «En vivo» o las tareas, que al verlas se vuelven a leer.
    fn atender_a_la_cara(self: &Rc<Self>) {
        let panel = Rc::downgrade(self);
        self.lado.pila.connect_visible_child_name_notify(move |pila| {
            let Some(panel) = panel.upgrade() else { return };
            let cara = pila.visible_child_name().map(String::from);
            // Al buscar se ven las tareas, pero no se han elegido.
            if !panel.busqueda.borrow().is_empty() {
                return;
            }
            if cara.as_deref() == Some("tareas") && panel.en_sesion() {
                panel.cargar();
            }
            panel.recordar(|recuerdo| recuerdo.cara = cara);
        });
        let panel = Rc::downgrade(self);
        self.notas.pila.connect_visible_child_name_notify(move |pila| {
            if let Some(panel) = panel.upgrade().filter(|panel| panel.busqueda.borrow().is_empty()) {
                panel.recordar(|recuerdo| recuerdo.pestana = pila.visible_child_name().map(String::from));
            }
        });
    }

    /// «/» lleva al buscador, salvo que se esté escribiendo: ahí la tecla no llega hasta la ventana.
    fn atender_al_teclado(self: &Rc<Self>) {
        let (teclas, panel) = (gtk::EventControllerKey::new(), Rc::downgrade(self));
        teclas.connect_key_pressed(move |_, tecla, _, con| {
            let con_otra = con.intersects(ModifierType::CONTROL_MASK | ModifierType::ALT_MASK | ModifierType::SUPER_MASK);
            let panel = panel.upgrade().filter(|panel| panel.ventana.visible_dialog().is_none());
            let Some(panel) = panel.filter(|_| tecla.to_unicode() == Some('/') && !con_otra) else {
                return glib::Propagation::Proceed;
            };
            panel.cabecera.buscador.grab_focus();
            glib::Propagation::Stop
        });
        self.ventana.add_controller(teclas);
    }

    /// La terminal a todo lo ancho, sin la columna de al lado.
    fn ensanchar(&self, ancha: bool) {
        self.con_lado.set_show_sidebar(!ancha);
        let (trazo, rotulo) =
            if ancha { (trazos::ESTRECHAR, t("Mostrar la columna")) } else { (trazos::ENSANCHAR, t("Terminal a todo lo ancho")) };
        self.ensanchar.set_child(Some(&icono(trazo, 16)));
        self.ensanchar.set_tooltip_text(Some(&rotulo));
    }

    async fn cargar_cuota(self: Rc<Self>) {
        if let Ok(cuotas) = pedir(&self.cliente, "/api/cuota".into()).await {
            self.cuotas.replace(cuotas);
            self.pintar_barra();
        }
    }

    async fn empezar(self: Rc<Self>) {
        match pedir::<Proyectos>(&self.cliente, "/api/proyectos".into()).await {
            Err(fallo) => self.avisar(&fallo.to_string()),
            Ok(proyectos) => {
                let elegido = el_primero_que_se_ve(&proyectos.proyectos, self.recuerdo.borrow().proyecto.as_deref());
                let esta = |nombre: &str| proyectos.proyectos.iter().any(|proyecto| proyecto.nombre == nombre);
                let falta = match &*self.vista.borrow() {
                    Vista::Nada => true,
                    Vista::Proyecto(nombre) => !esta(nombre),
                    Vista::Terminal(_) => false,
                };
                self.proyectos.replace(proyectos);
                if let Ok(costes) = pedir(&self.cliente, "/api/coste".into()).await {
                    self.costes.replace(costes);
                }
                self.clone().cargar_cuota().await;
                match elegido {
                    Some(elegido) if falta => self.hacer(Accion::VerProyecto(elegido)),
                    None if falta => {
                        self.vista.replace(Vista::Nada);
                        self.detalle.replace(None);
                        self.vistas.set_visible_child_name("vacia");
                    }
                    _ => {}
                }
                self.pintar_barra();
            }
        }
    }

    fn avisar(&self, texto: &str) {
        let aviso = adw::Toast::builder().title(glib::markup_escape_text(texto)).timeout(5).build();
        // Uno cada vez: los de antes ya no dicen nada nuevo, y harían cola.
        if let Some(anterior) = self.ultimo_aviso.replace(Some(aviso.clone())) {
            anterior.dismiss();
        }
        self.avisos.add_toast(aviso);
    }

    fn hacer(self: &Rc<Self>, accion: Accion) {
        match accion {
            Accion::VerProyecto(nombre) => self.ver(Vista::Proyecto(nombre)),
            Accion::VerTerminal(id) => self.ver(Vista::Terminal(id)),
            Accion::Nueva => self.abrir_nueva(json!({})),
            Accion::Continuar => self.abrir_nueva(json!({ "continuar": true })),
            Accion::Reanudar(id) => self.abrir("/api/sesion", json!({ "reanudar": id })),
            Accion::EnKonsole(id) => self.abrir_en_konsole(id),
            Accion::ElegirHerramienta(nombre) => self.elegir_herramienta(nombre),
            Accion::CancelarCarga => {
                self.espera.set(self.espera.get() + 1);
                self.pedida.replace(None);
                self.carga.set_visible(false);
            }
            Accion::Cerrar(id) => self.pedir_cierre(PorCerrar { id, de_cabecera: false }),
            Accion::Arrancar => self.arrancar(),
            Accion::Salir => {
                let panel = self.clone();
                glib::spawn_future_local(async move { panel.salir().await });
            }
            Accion::VerSesiones => {
                let recordada = self.recuerdo.borrow().terminal.clone().filter(|id| self.esta_abierta(id));
                let ultima = || self.sesiones.borrow().last().map(|sesion| sesion.datos.id.clone());
                if let Some(id) = recordada.or_else(ultima) {
                    self.ver(Vista::Terminal(id));
                }
            }
            Accion::Actualizar => {
                let panel = self.clone();
                glib::spawn_future_local(async move { panel.empezar().await });
                self.cargar();
            }
            Accion::CerrarLaVista => {
                let vista = self.vista.borrow().clone();
                if let Vista::Terminal(id) = vista {
                    self.pedir_cierre(PorCerrar { id, de_cabecera: true });
                }
            }
            Accion::Ensanchar => {
                let ancha = self.con_lado.shows_sidebar();
                self.ensanchar(ancha);
                self.recordar(|recuerdo| recuerdo.ancha = ancha);
                self.enfocar();
            }
            Accion::VerCara(cual) => {
                let (caras, columna) =
                    if self.en_sesion() { (&self.lado, &self.con_lado) } else { (&self.notas, &self.con_notas) };
                caras.ver(&cual);
                if columna.is_collapsed() {
                    columna.set_show_sidebar(true);
                }
            }
            Accion::Buscar(texto) => self.buscar(&texto),
            Accion::DejarDeBuscar => {
                self.buscar("");
                if self.en_sesion() {
                    self.enfocar();
                } else {
                    GtkWindowExt::set_focus(&self.ventana, None::<&gtk::Widget>);
                }
            }
            Accion::Marcar { linea, texto, hecha } => self.marcar(linea, texto, hecha),
            Accion::Archivar => self.archivar(),
            Accion::VerArchivadas => self.abrir_archivadas(),
            Accion::Borrar(id) => self.borrar_conversacion(id),
            Accion::Copiar(texto) => {
                self.ventana.clipboard().set_text(&texto);
                self.avisar(&t("Copiado al portapapeles."));
            }
            Accion::Obsidian => self.abrir_en_obsidian(),
            Accion::NuevoProyecto => self.abrir_alta(),
            Accion::BorrarProyecto => self.abrir_baja(),
            Accion::Reglas => self.abrir_reglas(),
            Accion::MandarAlServicio { id, que } => self.mandar_al_servicio(id, que),
            Accion::LeerServicio(id) => self.leer_servicio(&id),
            Accion::MandarAlAgente { id, que } => self.mandar_al_agente(id, que),
            Accion::LeerAgente { id, informe } => self.leer_agente(&id, informe),
            Accion::PreguntarPorAgente(id) => self.preguntar_por_agente(id),
            Accion::VerAnteriores => {
                let todos = self.marcha.borrow().anteriores;
                self.marcha.borrow_mut().anteriores = !todos;
                self.pintar_proyecto();
            }
            Accion::Lanzar { linea, texto, modelo } => self.lanzar(linea, texto, modelo),
            Accion::LeerInformeDe(linea) => self.leer_informe_de(linea),
            Accion::InformesGuardados => self.ver_informes_guardados(),
            Accion::AbrirEnlace(enlace) => self.abrir_enlace(&enlace),
            Accion::Idioma(codigo) => self.cambiar_de_idioma(codigo),
            Accion::Escena(puesta) => self.poner_escena(puesta),
            Accion::SinGrafica => self.volver_a_montar(false),
        }
    }

    /// El proyecto que se mira, sea el suyo o el de la sesión abierta.
    fn proyecto(&self) -> Option<String> {
        match &*self.vista.borrow() {
            Vista::Nada => None,
            Vista::Proyecto(nombre) => Some(nombre.clone()),
            Vista::Terminal(id) => self.sesiones.borrow().iter().find(|s| s.datos.id == *id).map(|s| s.datos.proyecto.clone()),
        }
    }

    fn ver(self: &Rc<Self>, vista: Vista) {
        let estaba_en_sesion = self.en_sesion();
        let otra = self.vista.replace(vista.clone()) != vista;
        let en_sesion = self.en_sesion();
        if en_sesion != estaba_en_sesion {
            self.buscar(""); // lo que se buscaba era de lo que se estaba viendo
        }
        self.vistas.set_visible_child_name(if en_sesion { "sesion" } else { "cabina" });
        if let Some(escena) = &self.escena {
            escena.nodo.set_visible(!en_sesion);
            if let Vista::Proyecto(nombre) = &vista {
                escena.esperar_a(nombre);
            }
        }
        self.poner_botones_de_sacar();
        if let Vista::Terminal(id) = &vista {
            self.terminales.set_visible_child_name(id);
            self.enfocar();
            if otra {
                glib::spawn_future_local(self.clone().cargar_cuota());
            }
        }
        let proyecto = self.proyecto();
        self.recordar(|recuerdo| {
            if let Vista::Terminal(id) = vista {
                recuerdo.terminal = Some(id);
            }
            (recuerdo.en_sesion, recuerdo.proyecto) = (en_sesion, proyecto.or(recuerdo.proyecto.take()));
        });
        self.pintar_corte();
        self.pintar_barra();
        self.pintar_vivo();
        self.cargar();
    }

    /// Lee el proyecto que se mira y lo pinta, si al llegar la respuesta se sigue mirando.
    fn cargar(self: &Rc<Self>) {
        let Some(nombre) = self.proyecto() else { return };
        let panel = self.clone();
        glib::spawn_future_local(async move {
            let detalle = pedir::<Detalle>(&panel.cliente, con_consulta("/api/proyecto", &[("nombre", &nombre)])).await;
            if panel.proyecto().as_ref() != Some(&nombre) {
                return;
            }
            match detalle {
                Err(fallo) => {
                    panel.avisar(&fallo.to_string());
                    // Sigue a la vista el de antes: que su pestaña lo diga y se pueda volver a pulsar el que ha fallado.
                    let previo = panel.detalle.borrow().as_ref().map(|detalle| detalle.nombre.clone());
                    if let Some(previo) = previo.filter(|previo| *previo != nombre && !panel.en_sesion()) {
                        panel.ver(Vista::Proyecto(previo));
                    }
                    return panel.pintar_proyecto();
                }
                Ok(detalle) => {
                    let otro = panel.detalle.borrow().as_ref().is_none_or(|previo| previo.nombre != detalle.nombre);
                    panel.detalle.replace(Some(detalle));
                    if otro {
                        panel.marcha.borrow_mut().olvidar();
                    }
                }
            }
            panel.pintar_proyecto();
            panel.pintar_notas();
            panel.vigilar();
        });
    }

    // ---------- Buscar ----------

    fn buscar(self: &Rc<Self>, texto: &str) {
        if self.cabecera.buscador.text() != texto {
            return self.cabecera.buscador.set_text(texto); // y vuelve por aquí
        }
        let busqueda = texto.trim();
        if self.busqueda.replace(busqueda.into()) == busqueda {
            return;
        }
        [&self.notas, &self.lado].into_iter().for_each(|caras| caras.buscar(!busqueda.is_empty()));
        // Con la terminal a todo lo ancho, la columna sale mientras se busca.
        self.con_lado.set_show_sidebar(!busqueda.is_empty() || !self.recuerdo.borrow().ancha);
        self.centro.buscar(busqueda);
        self.pintar_notas();
    }

    // ---------- Tareas y sesiones del proyecto ----------

    /// Marca una tarea y enseña cómo queda el fichero. Si su línea ya no está, no se ha escrito nada: se dice y se relee.
    fn marcar(self: &Rc<Self>, linea: u32, texto: String, hecha: bool) {
        let Some(proyecto) = self.proyecto_que_se_ve() else { return };
        if !self.marcando.borrow_mut().insert(linea) {
            return;
        }
        let panel = self.clone();
        glib::spawn_future_local(async move {
            let cuerpo = json!({ "proyecto": proyecto, "linea": linea, "texto": texto, "hecha": hecha });
            let contestado = mandar::<Cambiadas>(&panel.cliente, "/api/tarea", cuerpo).await;
            panel.marcando.borrow_mut().remove(&linea);
            match contestado {
                Ok(cambiadas) => panel.poner_tareas(&proyecto, cambiadas).await,
                Err(fallo) => {
                    panel.avisar(&fallo.to_string());
                    // La casilla pulsada dice lo que no es: se vuelve a pintar aunque las tareas sigan igual.
                    panel.repintar_notas();
                    panel.cargar();
                }
            }
        });
    }

    fn archivar(self: &Rc<Self>) {
        let Some(proyecto) = self.proyecto_que_se_ve() else { return };
        let panel = self.clone();
        glib::spawn_future_local(async move {
            match mandar::<Cambiadas>(&panel.cliente, "/api/archivar", json!({ "proyecto": proyecto })).await {
                Err(fallo) => panel.avisar(&fallo.to_string()),
                Ok(cambiadas) => {
                    panel.avisar(&match cambiadas.movidas.unwrap_or_default() {
                        1 => t("Tarea archivada en Tareas-hechas.md."),
                        n => t_con("{movidas} tareas archivadas en Tareas-hechas.md.", &[("movidas", &n)]),
                    });
                    panel.poner_tareas(&proyecto, cambiadas).await;
                }
            }
        });
    }

    async fn poner_tareas(self: &Rc<Self>, proyecto: &str, cambiadas: Cambiadas) {
        if let Some(detalle) = self.detalle.borrow_mut().as_mut().filter(|detalle| detalle.nombre == proyecto) {
            detalle.tareas = cambiadas.tareas;
            detalle.archivadas = cambiadas.archivadas.unwrap_or(detalle.archivadas);
        }
        self.repintar_notas();
        self.pintar_proyecto();
        // La cuenta de la barra.
        if let Ok(proyectos) = pedir::<Proyectos>(&self.cliente, "/api/proyectos".into()).await {
            self.proyectos.replace(proyectos);
            self.pintar_barra();
        }
    }

    fn borrar_conversacion(self: &Rc<Self>, id: String) {
        let Some(proyecto) = self.proyecto_que_se_ve() else { return };
        let panel = self.clone();
        glib::spawn_future_local(async move {
            match mandar::<Value>(&panel.cliente, "/api/borrar", json!({ "proyecto": proyecto, "sesion": id })).await {
                Ok(_) => panel.avisar(&t("Conversación borrada. Su coste sigue en el libro.")),
                Err(fallo) => panel.avisar(&fallo.to_string()),
            }
            panel.hacer(Accion::Actualizar);
        });
    }

    /// El que está pintado, si es el que se mira: mientras llega otro, sus botones son aún los del de antes.
    fn proyecto_que_se_ve(&self) -> Option<String> {
        let pintado = self.detalle.borrow().as_ref().map(|detalle| detalle.nombre.clone());
        pintado.filter(|pintado| self.proyecto().as_ref() == Some(pintado))
    }

    // ---------- Las ventanas de encima ----------

    /// Pide lo que enseña una ventana y la abre, si al llegar se sigue mirando ese proyecto.
    fn consultar<T>(self: &Rc<Self>, ruta: &str, abrir: impl FnOnce(&Rc<Self>, T) + 'static)
    where
        T: serde::de::DeserializeOwned + Send + 'static,
    {
        let Some(proyecto) = self.proyecto_que_se_ve() else { return };
        if self.ventana.visible_dialog().is_some() || self.abriendo.replace(true) {
            return;
        }
        let (panel, ruta) = (self.clone(), con_consulta(ruta, &[("nombre", &proyecto)]));
        glib::spawn_future_local(async move {
            let datos = pedir::<T>(&panel.cliente, ruta).await;
            panel.abriendo.set(false);
            match datos {
                Err(fallo) => panel.avisar(&fallo.to_string()),
                Ok(datos) if panel.proyecto().as_ref() == Some(&proyecto) => abrir(&panel, datos),
                Ok(_) => {}
            }
        });
    }

    fn abrir_archivadas(self: &Rc<Self>) {
        self.consultar("/api/archivadas", |panel, Archivadas { archivadas }| {
            let Some(proyecto) = panel.proyecto() else { return };
            let dialogo = Dialogo::nuevo(&t("Tareas archivadas"), 760);
            dialogo.cuerpo.append(&notas::archivadas(&archivadas));
            let cerrar = dialogo.boton_de_cerrar(&t("Cerrar"));
            dialogo.botones(&[&cerrar]);
            let de_donde = t_con(
                "Las de {proyecto}, en Tareas-hechas.md de su carpeta de la bóveda. Llegan con «Archivar» o con /bitacora.",
                &[("proyecto", &proyecto)],
            );
            dialogo.pie.prepend(&parrafo(&glib::markup_escape_text(&de_donde), &["menor"]));
            dialogo.nodo.set_focus(Some(&cerrar));
            dialogo.nodo.present(Some(&panel.ventana));
        });
    }

    fn abrir_alta(self: &Rc<Self>) {
        if self.ventana.visible_dialog().is_some() {
            return;
        }
        let (panel, carpeta) = (self.clone(), self.proyectos.borrow().carpeta.clone());
        alta::abrir(&self.ventana, self.cliente.clone(), &carpeta, move |creado| {
            let (proyecto, definir) = match creado {
                Ok(creado) => creado,
                Err(fallo) => return panel.avisar(&fallo.to_string()),
            };
            let panel = panel.clone();
            glib::spawn_future_local(async move {
                panel.ver(Vista::Proyecto(proyecto.clone()));
                panel.avisar(&t_con("Proyecto «{proyecto}» creado.", &[("proyecto", &proyecto)]));
                panel.clone().empezar().await;
                // El proyecto ya está: si la sesión no se abre, se dice aparte y se puede seguir con «Nueva sesión».
                if definir && panel.proyecto() == Some(proyecto) {
                    panel.abrir("/api/definir", json!({}));
                }
            });
        });
    }

    fn abrir_baja(self: &Rc<Self>) {
        self.consultar("/api/baja", |panel, datos: Baja| {
            let suyo = panel.clone();
            baja::abrir(&panel.ventana, panel.cliente.clone(), datos, move |borrado| match borrado {
                Err(fallo) => suyo.avisar(&fallo.to_string()),
                Ok(proyecto) => {
                    suyo.avisar(&t_con("Proyecto «{proyecto}» borrado: está en la papelera.", &[("proyecto", &proyecto)]));
                    // Ya no está en la lista: se pasa al primero que quede.
                    glib::spawn_future_local(suyo.clone().empezar());
                }
            });
        });
    }

    fn abrir_reglas(self: &Rc<Self>) {
        self.consultar("/api/reglas", |panel, datos: Reglas| {
            let suyo = panel.clone();
            let al_perder = move |fallo: Fallo| suyo.avisar(&fallo.to_string());
            reglas::abrir(&panel.ventana, panel.cliente.clone(), datos, &panel.acciones, al_perder);
        });
    }

    fn abrir_en_obsidian(self: &Rc<Self>) {
        let notas = self.detalle.borrow().as_ref().and_then(|detalle| detalle.notas.clone());
        let Some(notas) = notas else { return };
        self.abrir_enlace(&con_consulta("obsidian://open", &[("path", &format!("{notas}/Ficha.md"))]));
    }

    fn abrir_enlace(self: &Rc<Self>, enlace: &str) {
        let panel = self.clone();
        gtk::UriLauncher::new(enlace).launch(Some(&self.ventana), gio::Cancellable::NONE, move |abierto| {
            if let Err(error) = abierto {
                panel.avisar(error.message());
            }
        });
    }

    // ---------- Abrir ----------

    /// Una sesión nueva del proyecto que se mira; si no tiene ficha, la que la redacta. En la cabina, con la herramienta
    /// elegida; el «+» de las sesiones, con la del proyecto.
    fn abrir_nueva(self: &Rc<Self>, mut cuerpo: Value) {
        let proyecto = self.proyecto();
        let detalle = self.detalle.borrow();
        let detalle = detalle.as_ref().filter(|detalle| Some(&detalle.nombre) == proyecto.as_ref() && !self.en_sesion());
        if detalle.is_some_and(|detalle| !detalle.tiene_ficha) {
            return self.abrir("/api/ficha", cuerpo);
        }
        if let Some(detalle) = detalle {
            let elegida = self.herramienta_de.borrow().get(&detalle.nombre).cloned();
            if let Some(herramienta) = detalle.herramienta_elegida(elegida.as_deref()) {
                cuerpo["herramienta"] = herramienta.nombre.clone().into();
            }
        }
        self.abrir("/api/sesion", cuerpo);
    }

    /// La abre y la enseña. Mientras la herramienta instala lo de sus plugins, enseña cuánto lleva y vuelve a pedirla.
    fn abrir(self: &Rc<Self>, ruta: &'static str, mut cuerpo: Value) {
        let Some(proyecto) = self.proyecto() else { return };
        cuerpo["proyecto"] = proyecto.into();
        let pedida = Some((ruta.to_string(), cuerpo.clone()));
        if *self.pedida.borrow() == pedida {
            return;
        }
        self.pedida.replace(pedida.clone());
        let espera = self.espera.get() + 1;
        self.espera.set(espera);
        self.carga.set_visible(false);
        self.medir_el_hueco();
        let panel = self.clone();
        glib::spawn_future_local(async move {
            loop {
                let abierta = mandar::<Abierta>(&panel.cliente, ruta, cuerpo.clone()).await;
                if panel.espera.get() != espera {
                    return;
                }
                if let Ok(Abierta { cargando: Some(cargando), .. }) = &abierta {
                    panel.pintar_carga(cargando);
                    glib::timeout_future(CADA_CARGA).await;
                    if panel.espera.get() != espera {
                        return;
                    }
                    continue;
                }
                panel.carga.set_visible(false);
                match abierta {
                    Err(fallo) => panel.avisar(&fallo.to_string()),
                    Ok(Abierta { terminal: Some(datos), .. }) => {
                        let id = datos.id.clone();
                        // Por el flujo ha podido llegar antes, y ya se sabe más de ella que lo que dice esta respuesta.
                        if !panel.esta_abierta(&id) {
                            panel.alta(datos);
                        }
                        panel.ver(Vista::Terminal(id));
                    }
                    Ok(_) => {}
                }
                break;
            }
            glib::timeout_future(DOBLE_CLIC).await;
            if *panel.pedida.borrow() == pedida {
                panel.pedida.replace(None);
            }
        });
    }

    fn abrir_en_konsole(self: &Rc<Self>, reanudar: Option<String>) {
        let Some(proyecto) = self.proyecto() else { return };
        let detalle = self.detalle.borrow();
        let Some(detalle) = detalle.as_ref().filter(|detalle| detalle.nombre == proyecto) else { return };
        let mut cuerpo = json!({ "proyecto": proyecto, "fuera": true });
        let (ruta, dicho) = if let Some(id) = reanudar {
            cuerpo["reanudar"] = id.into();
            ("/api/sesion", t("Sesión reanudada en Konsole."))
        } else if detalle.tiene_ficha {
            let elegida = self.herramienta_de.borrow().get(&proyecto).cloned();
            if let Some(herramienta) = detalle.herramienta_elegida(elegida.as_deref()) {
                cuerpo["herramienta"] = herramienta.nombre.clone().into();
            }
            ("/api/sesion", t("Sesión nueva abierta en Konsole."))
        } else {
            ("/api/ficha", t("Sesión abierta en Konsole para redactar la ficha."))
        };
        let pedida = Some((ruta.to_string(), cuerpo.clone()));
        if *self.pedida.borrow() == pedida {
            return;
        }
        self.pedida.replace(pedida.clone());
        let panel = self.clone();
        glib::spawn_future_local(async move {
            let hecho = mandar::<Value>(&panel.cliente, ruta, cuerpo).await;
            panel.avisar(&hecho.map_or_else(|fallo| fallo.to_string(), |_| dicho));
            glib::timeout_future(DOBLE_CLIC).await;
            if *panel.pedida.borrow() == pedida {
                panel.pedida.replace(None);
            }
        });
    }

    fn elegir_herramienta(self: &Rc<Self>, nombre: String) {
        let Some(proyecto) = self.proyecto() else { return };
        let disponible = self.detalle.borrow().as_ref().is_some_and(|detalle| {
            detalle.herramientas.iter().any(|herramienta| herramienta.disponible && herramienta.nombre == nombre)
        });
        let ya = self.motivo_de.borrow_mut().remove(&proyecto);
        if disponible {
            self.herramienta_de.borrow_mut().insert(proyecto, nombre);
        } else if ya.as_ref() != Some(&nombre) {
            // Pulsarla otra vez quita el motivo.
            self.motivo_de.borrow_mut().insert(proyecto, nombre);
        }
        self.pintar_proyecto();
    }

    /// Cuánto cabe en la terminal, aunque aún no se haya visto ninguna, para que la sesión nazca con ese tamaño.
    fn medir_el_hueco(&self) {
        let (ancho, alto) = (self.vistas.width(), self.vistas.height());
        if self.en_sesion() || ancho == 0 {
            return;
        }
        self.terminales.set_visible_child_name("probeta");
        let _ = self.con_lado.measure(gtk::Orientation::Horizontal, -1);
        let _ = self.con_lado.measure(gtk::Orientation::Vertical, ancho);
        self.con_lado.allocate(ancho, alto, -1, None);
        let (filas, columnas) = self.probeta.cabe();
        self.cliente.recordar_tamano(filas, columnas);
    }

    fn pintar_carga(&self, cargando: &Cargando) {
        vaciar(&self.carga);
        let herramienta = nombre_de_herramienta(&cargando.herramienta);
        let que = etiqueta(&t_con("Cargando los plugins de {herramienta}…", &[("herramienta", &herramienta)]), &["negrita"]);
        que.set_hexpand(true);
        que.set_xalign(0.0);
        let cuanto = etiqueta(&format!("{} s", cargando.segundos), &["menor", "cifras"]);
        self.carga.append(&fila(11, &[que.upcast_ref(), cuanto.upcast_ref()]));
        self.carga.append(&barra((cargando.segundos as f64 / CARGA_SUELE).min(0.95), 6, VERDE, 60));
        let tarda = parrafo(&t("La primera vez tarda unos minutos; la sesión se abre sola al acabar."), &["menor"]);
        tarda.set_hexpand(true);
        let suyas = self.acciones.clone();
        let cancelar = boton_con(&etiqueta(&t("Cancelar"), &["enlazado"]), &["suelto"], move || suyas(Accion::CancelarCarga));
        cancelar.set_valign(gtk::Align::Start);
        self.carga.append(&fila(11, &[tarda.upcast_ref(), cancelar.upcast_ref()]));
        self.carga.set_visible(true);
    }

    // ---------- Cerrar ----------

    /// Una viva pide dos pulsaciones: la primera cambia el aspa por «¿Cerrar?», que caduca.
    fn pedir_cierre(self: &Rc<Self>, cual: PorCerrar) {
        let viva = self.sesiones.borrow().iter().find(|s| s.datos.id == cual.id).map(|s| s.datos.viva);
        let Some(viva) = viva else { return };
        let confirmado = self.por_cerrar.replace(None).as_ref() == Some(&cual);
        if viva && !confirmado {
            self.por_cerrar.replace(Some(cual.clone()));
            let panel = Rc::downgrade(self);
            glib::timeout_add_local_once(CONFIRMAR, move || {
                let Some(panel) = panel.upgrade() else { return };
                if panel.por_cerrar.borrow_mut().take_if(|suyo| *suyo == cual).is_some() {
                    panel.pintar_barra();
                }
            });
            return self.pintar_barra();
        }
        self.pintar_barra();
        let (panel, id) = (self.clone(), cual.id);
        glib::spawn_future_local(async move {
            match mandar::<Value>(&panel.cliente, "/api/terminal", json!({ "id": id, "accion": "cerrar" })).await {
                Ok(_) | Err(Fallo::DelServidor { estado: 404, .. }) => panel.baja(&id),
                Err(fallo) => panel.avisar(&fallo.to_string()),
            }
        });
    }

    /// El ManAgents que arrancó la aplicación, que es el que le toca parar. El que arrancó la persona no se toca.
    fn es_suyo(&self) -> Option<i32> {
        // Si no contesta puede que ya no esté, y ese número ser de otro proceso.
        if self.cortado.borrow().is_some() {
            return None;
        }
        let apuntado = encuentro::leer(&self.opciones.fichero())?;
        (apuntado.escritorio && self.cliente.habla_con(apuntado.puerto, &apuntado.llave)).then_some(apuntado.pid)
    }

    async fn salir(self: Rc<Self>) {
        let suyo = self.es_suyo();
        let vivas = self.sesiones.borrow().iter().filter(|sesion| sesion.datos.viva).count();
        if suyo.is_some() && vivas > 0 {
            let cuantas = if vivas == 1 {
                t("Se cerrará la sesión que está abierta. La conversación se guarda y se puede reanudar.")
            } else {
                t_con(
                    "Se cerrarán las {n} sesiones abiertas. Las conversaciones se guardan y se pueden reanudar.",
                    &[("n", &vivas)],
                )
            };
            let pregunta = adw::AlertDialog::new(Some(&t("¿Salir de ManAgents?")), Some(&cuantas));
            pregunta.add_responses(&[("no", &t("Cancelar")), ("si", &t("Salir"))]);
            pregunta.set_response_appearance("si", adw::ResponseAppearance::Destructive);
            pregunta.set_default_response(Some("no"));
            pregunta.set_close_response("no");
            if pregunta.choose_future(Some(&self.ventana)).await != "si" {
                return;
            }
        }
        // El de la demostración lo para el programa al acabar: pedírselo dos veces le cortaría la limpieza.
        if let Some(pid) = suyo.filter(|_| !self.opciones.demo) {
            let _ = std::process::Command::new("kill").arg(pid.to_string()).status();
        }
        self.ventana.close();
    }

    // ---------- Lo que llega por el flujo ----------

    fn escuchar(self: &Rc<Self>) {
        let (enviar, recibir) = async_channel::bounded(256);
        let fichero = self.opciones.fichero();
        let (decir, dicho) = (enviar.clone(), RefCell::new(None));
        let buscar = move |cliente: &Cliente| {
            let motivo = encuentro::leer(&fichero).and_then(|apuntado| apuntado.se_entiende().err());
            if *dicho.borrow() != motivo {
                dicho.replace(motivo.clone());
                if let Some(motivo) = motivo {
                    let _ = decir.send_blocking(Aviso::OtraVersion(motivo));
                }
            }
            encuentro::reencontrar(&fichero, cliente)
        };
        flujo::seguir(self.cliente.clone(), &REINTENTOS, buscar, move |aviso| enviar.send_blocking(aviso).is_ok());
        let panel = Rc::downgrade(self);
        glib::spawn_future_local(async move {
            while let Ok(aviso) = recibir.recv().await {
                let Some(panel) = panel.upgrade() else { return };
                panel.atender(aviso);
            }
        });
    }

    fn escuchar_lo_perdido(self: &Rc<Self>, sin_llegar: async_channel::Receiver<(String, Fallo)>) {
        let panel = Rc::downgrade(self);
        glib::spawn_future_local(async move {
            while let Ok((id, fallo)) = sin_llegar.recv().await {
                let Some(panel) = panel.upgrade() else { return };
                if matches!(fallo, Fallo::DelServidor { estado: 404 | 409, .. }) {
                    panel.terminar(&id, None);
                    panel.avisar(&t("Esa sesión ya terminó: lo último que escribiste no llegó."));
                } else if panel.cortado.borrow().is_none() {
                    // Con la conexión cortada ya lo dice la sesión.
                    panel.avisar(&fallo.to_string());
                }
            }
        });
    }

    /// Arranca otro ManAgents si el de antes no vuelve. El flujo da con él en su siguiente intento.
    fn arrancar(self: &Rc<Self>) {
        let (panel, opciones) = (self.clone(), self.opciones.clone());
        self.corte.set_sensitive(false);
        self.pie.set_sensitive(false);
        glib::spawn_future_local(async move {
            let hecho = gio::spawn_blocking(move || encuentro::conectar_o_arrancar(&opciones)).await;
            panel.corte.set_sensitive(true);
            panel.pie.set_sensitive(true);
            if let Ok(Err(motivo)) = hecho {
                panel.avisar(&motivo);
            }
        });
    }

    fn atender(self: &Rc<Self>, aviso: Aviso) {
        match aviso {
            Aviso::Conectado => {
                if self.cortado.take().is_some() {
                    // Mientras no se hablaba ha podido cambiar todo, o ser otro ManAgents.
                    self.pintar_corte();
                    self.hacer(Accion::Actualizar);
                }
                self.en_foto.set(true);
                self.sesiones.borrow_mut().iter_mut().for_each(|sesion| sesion.vista = false);
            }
            Aviso::Desconectado | Aviso::SinLlave | Aviso::OtraVersion(_) => {
                let porque = match aviso {
                    Aviso::SinLlave => Fallo::SinLlave,
                    Aviso::OtraVersion(motivo) => Fallo::OtraVersion(motivo),
                    _ => Fallo::SinRespuesta,
                };
                self.cortado.replace(Some(porque));
                self.pintar_corte();
                self.pintar_barra();
            }
            Aviso::Suceso(Suceso::Alta { terminal }) => self.alta(terminal),
            Aviso::Suceso(Suceso::Salida { id, bytes }) => {
                if let Some(sesion) = self.sesiones.borrow().iter().find(|s| s.datos.id == id) {
                    sesion.terminal.escribir(&bytes);
                }
            }
            Aviso::Suceso(Suceso::Vivo { id, vivo }) => {
                let Ok(vivo) = serde_json::from_value::<Vivo>(vivo) else { return };
                let (mut es_otra, mut acaba) = (false, false);
                if let Some(sesion) = self.sesiones.borrow_mut().iter_mut().find(|s| s.datos.id == id) {
                    // Tras un `/clear` la sesión de Claude Code es otra: la terminal pasa a ser la de esa.
                    es_otra = vivo.sesion.is_some() && vivo.sesion != sesion.datos.sesion;
                    if es_otra {
                        sesion.datos.sesion = vivo.sesion.clone();
                    }
                    acaba = sesion.vivo.as_ref().is_some_and(|antes| antes.trabajando) && !vivo.trabajando;
                    sesion.vivo = Some(vivo);
                }
                self.pintar_barra();
                self.pintar_vivo();
                if es_otra {
                    self.pintar_proyecto();
                }
                if acaba {
                    self.al_acabar_el_turno(&id);
                }
            }
            Aviso::Suceso(Suceso::Fin { id, codigo }) => {
                self.terminar(&id, codigo);
            }
            Aviso::Suceso(Suceso::Baja { id }) => self.baja(&id),
            Aviso::Suceso(Suceso::AlDia) => {
                self.en_foto.set(false);
                let idas: Vec<String> = self.sesiones.borrow().iter().filter(|s| !s.vista).map(|s| s.datos.id.clone()).collect();
                idas.iter().for_each(|id| self.baja(id));
                self.sesiones.borrow().iter().for_each(|sesion| sesion.terminal.repintada());
                self.pintar_barra();
                self.pintar_vivo();
                self.pintar_corte();
                // Se cerró la ventana viendo una sesión, y sigue abierta: se vuelve a ella.
                let antes = self.al_empezar.take().filter(|antes| antes.en_sesion).and_then(|antes| antes.terminal);
                if let Some(id) = antes.filter(|id| self.esta_abierta(id)) {
                    self.ver(Vista::Terminal(id));
                }
            }
            Aviso::Suceso(Suceso::Otro) => {}
        }
    }

    fn alta(self: &Rc<Self>, datos: datos::Terminal) {
        let (filas, columnas, en_foto) = (datos.filas, datos.columnas, self.en_foto.get());
        let mut sesiones = self.sesiones.borrow_mut();
        let puesto = sesiones.iter().position(|s| s.datos.id == datos.id);
        let puesto = puesto.unwrap_or_else(|| {
            let id = datos.id.clone();
            let (cliente, suyo) = (self.cliente.clone(), id.clone());
            let perdidas = self.perdidas.clone();
            let cola = Rc::new(Cola::nueva(move |envio| {
                let cuerpo = match envio {
                    Envio::Teclas(texto) => json!({ "id": suyo, "accion": "teclas", "datos": texto }),
                    Envio::Tamano(filas, columnas) => {
                        json!({ "id": suyo, "accion": "tamano", "filas": filas, "columnas": columnas })
                    }
                };
                let Err(fallo) = cliente.mandar::<Value>("/api/terminal", &cuerpo) else { return Despues::Seguir };
                let acabada = matches!(fallo, Fallo::DelServidor { estado: 404 | 409, .. });
                if matches!(envio, Envio::Teclas(_)) {
                    let _ = perdidas.send_blocking((suyo.clone(), fallo));
                }
                if acabada {
                    Despues::Acabar
                } else {
                    Despues::Tirar
                }
            }));
            let (cliente, suya, escucha) = (self.cliente.clone(), cola.clone(), Rc::new(Cell::new(true)));
            let al_medir = move |filas, columnas| {
                cliente.recordar_tamano(filas, columnas);
                suya.mandar(Envio::Tamano(filas, columnas));
            };
            let viva = escucha.clone();
            let al_teclear = move |texto: &str| {
                if viva.get() {
                    cola.mandar(Envio::Teclas(texto.into()));
                }
            };
            let terminal = Terminal::nueva(filas, columnas, al_teclear, al_medir);
            self.terminales.add_named(&terminal.nodo, Some(&id));
            sesiones.push(Sesion { datos: datos.clone(), vivo: None, terminal, escucha, vista: true, planeta: None });
            sesiones.len() - 1
        });
        let sesion = &mut sesiones[puesto];
        sesion.escucha.set(datos.viva);
        (sesion.datos, sesion.vista) = (datos, true);
        if en_foto {
            sesion.terminal.repintar(filas, columnas);
        }
        drop(sesiones);
        self.pintar_barra();
        if !en_foto {
            self.pintar_proyecto();
        }
    }

    fn terminar(self: &Rc<Self>, id: &str, codigo: Option<i32>) {
        if let Some(sesion) = self.sesiones.borrow_mut().iter_mut().find(|s| s.datos.id == id && s.datos.viva) {
            (sesion.datos.viva, sesion.datos.codigo) = (false, codigo);
            sesion.escucha.set(false);
        } else {
            return;
        }
        self.por_cerrar.borrow_mut().take_if(|suyo| suyo.id == id);
        self.pintar_barra();
        self.pintar_vivo();
        self.pintar_corte();
        self.pintar_proyecto();
    }

    /// La sesión ha podido tocar las tareas, si se están viendo, y ha gastado.
    fn al_acabar_el_turno(self: &Rc<Self>, id: &str) {
        let se_ve = *self.vista.borrow() == Vista::Terminal(id.into());
        if se_ve && self.con_lado.shows_sidebar() && self.lado.se_ve("tareas") {
            self.cargar();
        }
        let panel = self.clone();
        glib::spawn_future_local(async move {
            panel.clone().cargar_cuota().await;
            glib::timeout_future(CUOTA_LUEGO).await;
            panel.cargar_cuota().await;
        });
    }

    fn baja(self: &Rc<Self>, id: &str) {
        let puesto = self.sesiones.borrow().iter().position(|s| s.datos.id == id);
        let Some(puesto) = puesto else { return };
        let ida = self.sesiones.borrow_mut().remove(puesto);
        self.terminales.remove(&ida.terminal.nodo);
        self.por_cerrar.borrow_mut().take_if(|suyo| suyo.id == id);
        let se_veia = *self.vista.borrow() == Vista::Terminal(id.into());
        if se_veia {
            // La de al lado: la que ocupa ahora su sitio o, si era la última, la anterior.
            let sesiones = self.sesiones.borrow();
            let vecina = sesiones.get(puesto).or(sesiones.last()).map(|sesion| sesion.datos.id.clone());
            drop(sesiones);
            self.ver(vecina.map_or(Vista::Proyecto(ida.datos.proyecto), Vista::Terminal));
        } else {
            self.pintar_barra();
            self.pintar_proyecto();
        }
    }

    // ---------- Pintar ----------

    /// Si lo que enseña esa columna ha cambiado desde la última vez.
    fn cambia(&self, cual: usize, ahora: String) -> bool {
        let mut pintado = self.pintado.borrow_mut();
        let cambia = pintado[cual] != ahora;
        pintado[cual] = ahora;
        cambia
    }

    fn pintar_barra(self: &Rc<Self>) {
        let (sesiones, vista, proyectos) = (self.sesiones.borrow(), self.vista.borrow(), self.proyectos.borrow());
        let abiertas: Vec<&datos::Terminal> = sesiones.iter().map(|sesion| &sesion.datos).collect();
        let (cuotas, por_cerrar) = (self.cuotas.borrow(), self.por_cerrar.borrow());
        self.cabecera.salir.set_visible(self.es_suyo().is_some());
        if !self.cambia(0, format!("{vista:?}{:?}{abiertas:?}{cuotas:?}{por_cerrar:?}", proyectos.proyectos)) {
            return;
        }
        let confirmando =
            |de_cabecera| por_cerrar.as_ref().filter(|una| una.de_cabecera == de_cabecera).map(|una| una.id.as_str());
        let activa = match &*vista {
            Vista::Terminal(id) => sesiones.iter().find(|sesion| sesion.datos.id == *id),
            _ => None,
        };
        if let Some(Sesion { datos: activa, .. }) = activa {
            self.cabecera.pintar_sesiones(abiertas.into_iter(), &activa.id, &activa.proyecto, confirmando(false));
            self.pintar_cierre(confirmando(true) == Some(&activa.id));
            let suya = activa.herramienta.as_deref().unwrap_or("claude-code");
            self.cabecera.pintar_cuota(cuotas.herramientas.iter().find(|una| una.nombre == suya));
            self.cabecera.pintar_acceso(0, false);
        } else {
            let elegido = if let Vista::Proyecto(nombre) = &*vista { Some(nombre.as_str()) } else { None };
            self.cabecera.pintar_proyectos(&proyectos.proyectos, elegido);
            self.cabecera.pintar_cuota(None);
            self.cabecera.pintar_acceso(abiertas.len(), abiertas.iter().any(|sesion| sesion.viva));
        }
    }

    fn pintar_vivo(self: &Rc<Self>) {
        let Vista::Terminal(id) = &*self.vista.borrow() else { return };
        let sesiones = self.sesiones.borrow();
        let Some(Sesion { datos, vivo, .. }) = sesiones.iter().find(|s| s.datos.id == *id) else { return };
        let cortado = self.cortado.borrow().is_some();
        if !self.cambia(1, format!("{datos:?}{vivo:?}{cortado}")) {
            return;
        }
        vaciar(&self.titulo);
        let tono = match (datos.viva, cortado) {
            (false, _) => TINTA_3,
            (true, true) => CORAL,
            (true, false) => VERDE,
        };
        self.titulo.append(&luz(8, tono, datos.viva));
        self.titulo.append(&recortada(&datos.titulo, &["texto", "gorda"]));
        let proyecto = luz(6, color_de_proyecto(&datos.proyecto), true);
        let proyecto = fila(6, &[proyecto.upcast_ref(), etiqueta(&datos.proyecto, &[]).upcast_ref()]);
        proyecto.add_css_class("chip");
        proyecto.set_valign(gtk::Align::Center);
        self.titulo.append(&proyecto);
        let modelo = vivo.as_ref().and_then(|v| v.modelo.clone()).filter(|modelo| !modelo.is_empty());
        let rama = vivo.as_ref().and_then(|v| v.rama.clone()).filter(|rama| !rama.is_empty());
        let detalle: Vec<String> = modelo.into_iter().chain(rama.map(|rama| t_con("rama {rama}", &[("rama", &rama)]))).collect();
        self.titulo.append(&recortada(&detalle.join(" · "), &["texto", "apagado"]));
        self.titulo.append(&muelle());
        let trabaja = datos.viva && vivo.as_ref().is_some_and(|vivo| vivo.trabajando);
        vaciar(&self.luz_de_vivo);
        self.luz_de_vivo.append(&luz(6, if trabaja { VERDE } else { TINTA_3 }, trabaja));
        let otra = self.vivo_de.replace(datos.id.clone()) != datos.id;
        self.columna_viva.poner(vivo.as_ref(), otra);
    }

    /// El botón de cerrar de la cabecera de la terminal: un aspa o, al pulsarla en una viva, «¿Cerrar?».
    fn pintar_cierre(&self, confirmando: bool) {
        let rotulo = if confirmando { t("Confirmar el cierre de la sesión") } else { t("Cerrar la sesión") };
        self.cierre.set_tooltip_text(Some(&rotulo));
        if confirmando {
            self.cierre.set_child(Some(&etiqueta(&t("¿Cerrar?"), &[])));
            self.cierre.add_css_class("seguro");
        } else {
            self.cierre.set_child(Some(&icono(trazos::ASPA, 16)));
            self.cierre.remove_css_class("seguro");
        }
    }

    /// Que no se habla con ManAgents o que la sesión ha terminado: al pie de la terminal o, en la cabina, arriba.
    fn pintar_corte(self: &Rc<Self>) {
        self.pintar_vivo();
        let (cortado, vista) = (self.cortado.borrow(), self.vista.borrow());
        let dicho = cortado.as_ref().map(|porque| match porque {
            Fallo::SinLlave | Fallo::OtraVersion(_) => porque.to_string(),
            _ => t("Se ha perdido la conexión con ManAgents. Reintentando…"),
        });
        self.corte.set_title(dicho.as_deref().unwrap_or_default());
        self.corte.set_revealed(dicho.is_some() && !self.en_sesion());
        let Vista::Terminal(id) = &*vista else { return };
        let sesiones = self.sesiones.borrow();
        let Some(Sesion { datos, .. }) = sesiones.iter().find(|s| s.datos.id == *id) else { return };
        vaciar(&self.pie);
        if !datos.viva {
            self.pie.append(&parrafo(&glib::markup_escape_text(&como_termino(datos.codigo)), &[]));
        } else if let Some(dicho) = &dicho {
            let dicho = parrafo(&glib::markup_escape_text(dicho), &[]);
            dicho.set_hexpand(true);
            self.pie.append(&dicho);
            let (suyas, rotulo) = (self.acciones.clone(), etiqueta(&t("Arrancarlo otra vez"), &["enlazado"]));
            self.pie.append(&boton_con(&rotulo, &["suelto"], move || suyas(Accion::Arrancar)));
        }
        self.pie.set_visible(self.pie.first_child().is_some());
    }

    fn pintar_notas(self: &Rc<Self>) {
        let detalle = self.detalle.borrow();
        let Some(detalle) = detalle.as_ref() else { return };
        let (busqueda, aviso) = (self.busqueda.borrow(), self.proyectos.borrow().aviso_contexto);
        // Las sesiones encontradas dicen si están abiertas.
        let abiertas = if busqueda.is_empty() { HashMap::new() } else { self.abiertas_de(detalle) };
        let mut suyas: Vec<_> = abiertas.iter().collect();
        suyas.sort();
        if !self.cambia(2, format!("{detalle:?}{busqueda}{suyas:?}")) {
            return;
        }
        let otro = self.notas_de.replace(detalle.nombre.clone()) != detalle.nombre;
        let quedan = detalle.tareas.iter().filter(|tarea| !tarea.hecha).count();
        for caras in [&self.notas, &self.lado] {
            caras.contar(detalle.tiene_ficha.then_some(quedan));
        }
        self.lado.sin_moverse(|| {
            let suyas = notas::junto_a_la_terminal(detalle, &busqueda, aviso, &abiertas, &self.marcha, &self.acciones);
            self.lado.poner_largo("tareas", &suyas, "notas", otro);
        });
        self.notas.sin_moverse(|| {
            self.notas.poner_largo("tareas", &notas::tareas(detalle, &busqueda, &self.marcha, &self.acciones), "notas", otro);
            self.notas.poner_largo("bitacora", &notas::bitacora(detalle), "notas", otro);
            self.notas.poner_largo("ficha", &notas::ficha(detalle, &self.acciones), "notas", otro);
        });
        // Sin ficha no hay pestañas que valgan: se dice qué falta.
        self.notas.nodo.first_child().unwrap().set_visible(detalle.tiene_ficha);
        if !detalle.tiene_ficha {
            let texto = t("Esta carpeta no tiene notas en la bóveda. Con su ficha aparecerán aquí sus tareas y su bitácora, y las sesiones nuevas arrancarán con un resumen.");
            let falta = columna(
                8,
                &[
                    etiqueta(&t("Sin ficha todavía"), &["h3"]).upcast_ref(),
                    parrafo(&texto, &["texto", "secundario"]).upcast_ref(),
                ],
            );
            self.notas.ver("tareas");
            self.notas.poner_largo("tareas", falta.upcast_ref(), "sin-notas", otro);
        }
    }

    /// Aunque enseñen lo mismo que ya enseñaban.
    fn repintar_notas(self: &Rc<Self>) {
        self.pintado.borrow_mut()[2].clear();
        self.pintar_notas();
    }

    /// De cada hilo del proyecto abierto en el panel, la sesión que hay en su terminal.
    fn abiertas_de(&self, detalle: &Detalle) -> HashMap<String, String> {
        let mut abiertas = HashMap::new();
        for suya in self.sesiones.borrow_mut().iter_mut().filter(|s| s.datos.viva) {
            if let Some(sesion) = &suya.datos.sesion {
                let planeta = datos::planeta_de(&detalle.sesiones, sesion, suya.planeta.as_deref());
                suya.planeta = Some(planeta.clone());
                abiertas.insert(planeta, sesion.clone());
            }
        }
        abiertas
    }

    fn pintar_proyecto(self: &Rc<Self>) {
        if !self.busqueda.borrow().is_empty() {
            self.pintar_notas();
        }
        let detalle = self.detalle.borrow();
        let Some(detalle) = detalle.as_ref() else { return };
        let abiertas = self.abiertas_de(detalle);
        let (marcha, costes, aviso) = (self.marcha.borrow(), self.costes.borrow(), self.proyectos.borrow().aviso_contexto);
        let (herramienta_de, motivo_de) = (self.herramienta_de.borrow(), self.motivo_de.borrow());
        let motivo = motivo_de.get(&detalle.nombre);
        let contenido = Contenido {
            detalle,
            herramienta: detalle.herramienta_elegida(herramienta_de.get(&detalle.nombre).map(String::as_str)),
            sin_poder: detalle.herramientas.iter().find(|una| !una.disponible && Some(&una.nombre) == motivo),
            marcha: &marcha,
            coste: costes.proyectos.get(&detalle.nombre),
            aviso,
            abiertas: &abiertas,
        };
        identidad::pintar(&self.identidad, &contenido, &self.acciones);
        self.centro.pintar(&contenido);
        // Mientras llegan los datos del que se acaba de elegir, aquí sigue el de antes: su sistema ya se ha ido.
        let se_mira = self.proyecto().as_ref() == Some(&detalle.nombre);
        if let Some(escena) = self.escena.as_ref().filter(|_| se_mira) {
            escena.poner(&detalle.nombre, &detalle.planetas, aviso, &abiertas.keys().cloned().collect());
        }
    }
}

#[cfg(test)]
mod pruebas {
    use super::*;

    #[test]
    fn se_empieza_por_el_ultimo_proyecto_o_por_uno_con_ficha() {
        let lista: Proyectos = serde_json::from_value(json!({ "aviso_contexto": 1, "carpeta": "/", "proyectos": [
            { "nombre": "Suelta", "estado": "", "tiene_ficha": false, "resumen": "", "existe": true, "tareas_abiertas": 0, "sesiones": 0, "planetas": 0 },
            { "nombre": "Faro", "estado": "", "tiene_ficha": true, "resumen": "", "existe": true, "tareas_abiertas": 0, "sesiones": 0, "planetas": 0 },
        ]}))
        .unwrap();
        let con = |recordado| el_primero_que_se_ve(&lista.proyectos, recordado);
        assert_eq!(con(Some("Suelta")).as_deref(), Some("Suelta"));
        assert_eq!(con(Some("Borrado")).as_deref(), Some("Faro"));
        assert_eq!(el_primero_que_se_ve(&lista.proyectos[..1], None).as_deref(), Some("Suelta"));
        assert_eq!(el_primero_que_se_ve(&[], Some("Faro")), None);
    }

    #[test]
    fn el_final_de_una_sesion_dice_su_codigo_o_su_senal() {
        assert_eq!(como_termino(Some(3)), "La sesión terminó (código 3). Cierra la pestaña cuando quieras.");
        assert_eq!(como_termino(Some(-9)), "La sesión terminó (señal 9). Cierra la pestaña cuando quieras.");
        assert_eq!(como_termino(None), "La sesión terminó. Cierra la pestaña cuando quieras.");
    }
}
