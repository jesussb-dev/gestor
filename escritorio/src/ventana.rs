//! La ventana, con el reparto de la web: la escena al fondo, a toda la ventana, y encima la cabecera y una de las dos
//! vistas. La cabina tiene el proyecto a la izquierda, el sistema y las sesiones en el centro y las notas a la derecha; el
//! modo sesión, la terminal y, a su lado, «En vivo» o las tareas.

use std::cell::{Cell, RefCell};
use std::collections::HashSet;
use std::rc::Rc;
use std::sync::Arc;

use adw::prelude::*;
use gtk::{gio, glib};
use serde_json::{json, Value};

use crate::cabecera::Cabecera;
use crate::datos::{self, Abierta, Costes, Cuotas, Detalle, Proyectos, Servicios, Vivo};
use crate::escena::{color_de_proyecto, Escena};
use crate::flujo::{self, Aviso, Suceso, REINTENTOS};
use crate::http::{con_consulta, Cliente, Fallo};
use crate::idioma::{t, t_con};
use crate::piezas::{
    boton_de_icono, columna, cuenta, etiqueta, fila, icono, luz, muelle, parrafo, recortada, trazos, vaciar, TINTA_3, VERDE,
};
use crate::sesiones::{Centro, Contenido};
use crate::terminal::{Cola, Terminal};
use crate::{identidad, notas, vivo};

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
    Reanudar(String),
    Cerrar(String),
    CerrarLaVista,
    Ensanchar,
    /// Una de las caras de la columna de la derecha: vivo, tareas, bitacora o ficha.
    VerCara(String),
    /// Un botón que en la maqueta aún no hace nada.
    Pendiente,
}

pub type Acciones = Rc<dyn Fn(Accion)>;

struct Sesion {
    datos: datos::Terminal,
    vivo: Option<Vivo>,
    terminal: Terminal,
    /// Ha salido en la foto que está llegando.
    vista: bool,
}

struct Panel {
    cliente: Arc<Cliente>,
    ventana: adw::ApplicationWindow,
    avisos: adw::ToastOverlay,
    corte: adw::Banner,
    cabecera: Cabecera,
    escena: Option<Escena>,
    vistas: gtk::Stack,
    // La cabina.
    identidad: gtk::Box,
    centro: Centro,
    notas: Caras,
    con_identidad: adw::OverlaySplitView,
    con_notas: adw::OverlaySplitView,
    // El modo sesión.
    titulo: gtk::Box,
    terminales: gtk::Stack,
    lado: Caras,
    con_lado: adw::OverlaySplitView,
    ensanchar: gtk::Button,
    acciones: Acciones,
    proyectos: RefCell<Proyectos>,
    costes: RefCell<Costes>,
    cuotas: RefCell<Cuotas>,
    detalle: RefCell<Option<Detalle>>,
    servicios: RefCell<Servicios>,
    sesiones: RefCell<Vec<Sesion>>,
    vista: RefCell<Vista>,
    /// La sesión que se vio la última vez.
    ultima: RefCell<Option<String>>,
    en_foto: Cell<bool>,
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
}

impl Caras {
    fn nuevas(cuales: &[(&'static str, gtk::Widget, String)]) -> Caras {
        let (pestanas, pila, tareas) = (fila(4, &[]), gtk::Stack::builder().vexpand(true).build(), fila(0, &[]));
        pestanas.add_css_class("pestanas");
        let mut botones: Vec<(&'static str, gtk::ToggleButton)> = Vec::new();
        for (cual, marca, rotulo) in cuales {
            let dentro = fila(8, &[marca, etiqueta(rotulo, &[]).upcast_ref()]);
            if *cual == "tareas" {
                dentro.append(&tareas);
            }
            let boton = gtk::ToggleButton::builder().child(&dentro).active(botones.is_empty()).build();
            boton.set_group(botones.first().map(|(_, primero)| primero));
            let (suya, cual) = (pila.downgrade(), *cual);
            boton.connect_toggled(move |boton| {
                if let Some(pila) = suya.upgrade().filter(|_| boton.is_active()) {
                    pila.set_visible_child_name(cual);
                }
            });
            pestanas.append(&boton);
            pila.add_named(&gtk::Box::new(gtk::Orientation::Vertical, 0), Some(cual));
            botones.push((cual, boton));
        }
        let nodo = columna(0, &[pestanas.upcast_ref(), pila.upcast_ref()]);
        nodo.add_css_class("panel");
        nodo.set_overflow(gtk::Overflow::Hidden);
        Caras { nodo, pila, botones, tareas }
    }

    fn ver(&self, cual: &str) {
        if let Some((_, boton)) = self.botones.iter().find(|(suya, _)| *suya == cual) {
            boton.set_active(true);
        }
    }

    fn poner(&self, cual: &str, contenido: &gtk::Widget) {
        let hueco: gtk::Box = self.pila.child_by_name(cual).and_downcast().expect("una cara que no existe");
        vaciar(&hueco);
        contenido.set_vexpand(true);
        hueco.append(contenido);
    }

    fn contar(&self, tareas: usize) {
        vaciar(&self.tareas);
        self.tareas.append(&cuenta(tareas));
    }
}

/// Un contenido con sus márgenes y su barra de desplazamiento.
fn desplazable(contenido: &impl IsA<gtk::Widget>, clase: &str) -> gtk::Widget {
    contenido.add_css_class(clase);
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
async fn pedir<T: serde::de::DeserializeOwned + Send + 'static>(cliente: &Arc<Cliente>, ruta: String) -> Result<T, Fallo> {
    let cliente = cliente.clone();
    gio::spawn_blocking(move || cliente.pedir(&ruta)).await.unwrap_or(Err(Fallo::SinRespuesta))
}

async fn mandar<T: serde::de::DeserializeOwned + Send + 'static>(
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

/// Pone el contenido de la ventana. Llamar una vez, con el servidor ya contestando.
pub fn montar(ventana: &adw::ApplicationWindow, cliente: Arc<Cliente>, con_escena: bool) -> Acciones {
    let hueco: Rc<RefCell<std::rc::Weak<Panel>>> = Rc::default();
    let suyo = hueco.clone();
    let acciones: Acciones = Rc::new(move |accion| {
        let panel = suyo.borrow().upgrade();
        if let Some(panel) = panel {
            panel.hacer(accion);
        }
    });
    let marca = |trazo| icono(trazo, 15).upcast::<gtk::Widget>();

    // La cabina.
    let identidad = columna(0, &[]);
    let del_proyecto = gtk::Box::builder().css_classes(["panel"]).overflow(gtk::Overflow::Hidden).build();
    del_proyecto.append(&desplazable(&identidad, "del-proyecto"));
    identidad.set_hexpand(true);
    con_aire(&del_proyecto, [15, 15, 19, 19]);
    let centro = Centro::nuevo(con_escena, &acciones);
    con_aire(&centro.nodo, [15, 0, 19, 0]);
    let notas = Caras::nuevas(&[
        ("tareas", marca(trazos::HECHO), t("Tareas")),
        ("bitacora", marca(trazos::LIBRO), t("Bitácora")),
        ("ficha", marca(trazos::DOCUMENTO), t("Ficha")),
    ]);
    con_aire(&notas.nodo, [15, 19, 19, 15]);
    let con_notas = partida(&centro.nodo, &notas.nodo, gtk::PackType::End, [DE_NOTAS, DE_NOTAS, 0.5]);
    let con_identidad = partida(&con_notas, &del_proyecto, gtk::PackType::Start, [DE_IDENTIDAD, DE_IDENTIDAD, 0.5]);

    // El modo sesión.
    let titulo = fila(11, &[]);
    titulo.set_hexpand(true);
    let boton_de_cabecera = |trazo, rotulo: String, accion: Accion| {
        let suyas = acciones.clone();
        boton_de_icono(trazo, 16, &rotulo, &["de-cabecera"], move || suyas(accion.clone()))
    };
    let ensanchar = boton_de_cabecera(trazos::ENSANCHAR, t("Terminal a todo lo ancho"), Accion::Ensanchar);
    let cerrar = boton_de_cabecera(trazos::ASPA, t("Cerrar la sesión"), Accion::CerrarLaVista);
    let arriba = fila(2, &[titulo.upcast_ref(), ensanchar.upcast_ref(), cerrar.upcast_ref()]);
    arriba.add_css_class("cabecera-de-terminal");
    let terminales = gtk::Stack::builder().vexpand(true).css_classes(["de-terminal"]).build();
    let de_la_terminal = columna(0, &[arriba.upcast_ref(), terminales.upcast_ref()]);
    de_la_terminal.add_css_class("panel");
    de_la_terminal.set_overflow(gtk::Overflow::Hidden);
    con_aire(&de_la_terminal, [15, 0, 19, 19]);
    let lado =
        Caras::nuevas(&[("vivo", luz(6, VERDE, true).upcast(), t("En vivo")), ("tareas", marca(trazos::HECHO), t("Tareas"))]);
    lado.nodo.first_child().unwrap().add_css_class("bajas");
    con_aire(&lado.nodo, [15, 19, 19, 15]);
    let con_lado = partida(&de_la_terminal, &lado.nodo, gtk::PackType::End, [370.0, 578.0, 0.286]);

    let vistas = gtk::Stack::builder().vexpand(true).build();
    vistas.add_named(&con_identidad, Some("cabina"));
    vistas.add_named(&con_lado, Some("sesion"));
    let cabecera = Cabecera::nueva(&acciones);
    let corte = adw::Banner::new(&Fallo::SinRespuesta.to_string());
    let encima = columna(0, &[cabecera.nodo.upcast_ref(), corte.upcast_ref(), vistas.upcast_ref()]);

    // Al fondo, la escena; mientras no se ve, el degradado de la web.
    let paneles = [del_proyecto.clone().upcast(), centro.panel.clone().upcast(), notas.nodo.clone().upcast()];
    let escena = con_escena.then(|| Escena::nueva(centro.visor.upcast_ref(), centro.leyenda.upcast_ref(), &paneles));
    let todo = gtk::Overlay::builder().css_classes(["fondo"]).build();
    let detras =
        escena.as_ref().map_or_else(|| gtk::Box::default().upcast(), |escena| escena.nodo.clone().upcast::<gtk::Widget>());
    let al_fondo = gtk::Box::default();
    detras.set_hexpand(true);
    al_fondo.append(&detras);
    todo.set_child(Some(&al_fondo));
    todo.add_overlay(&encima);
    todo.set_measure_overlay(&encima, true);
    let avisos = adw::ToastOverlay::new();
    avisos.set_child(Some(&todo));
    ventana.set_content(Some(&avisos));
    ventana.set_size_request(620, 440);

    // Con la ventana estrecha, las columnas se pliegan y cada una se saca con su botón de la cabecera.
    let estrecha = |hasta: f64, plegadas: &[&adw::OverlaySplitView]| {
        let hasta =
            adw::BreakpointCondition::new_length(adw::BreakpointConditionLengthType::MaxWidth, hasta, adw::LengthUnit::Px);
        let corte = adw::Breakpoint::new(hasta);
        for plegada in plegadas {
            corte.add_setter(*plegada, "collapsed", Some(&true.to_value()));
        }
        for sobra in cabecera.prescindibles.iter().filter(|_| plegadas.len() > 1) {
            corte.add_setter(sobra, "visible", Some(&false.to_value()));
        }
        ventana.add_breakpoint(corte);
    };
    estrecha(1310.0, &[&con_notas]);
    estrecha(980.0, &[&con_notas, &con_lado]);
    estrecha(900.0, &[&con_notas, &con_lado, &con_identidad]);

    let panel = Rc::new(Panel {
        cliente,
        ventana: ventana.clone(),
        avisos,
        corte,
        cabecera,
        escena,
        vistas,
        identidad,
        centro,
        notas,
        con_identidad,
        con_notas,
        titulo,
        terminales,
        lado,
        con_lado,
        ensanchar,
        acciones: acciones.clone(),
        proyectos: RefCell::default(),
        costes: RefCell::default(),
        cuotas: RefCell::default(),
        detalle: RefCell::default(),
        servicios: RefCell::default(),
        sesiones: RefCell::default(),
        vista: RefCell::new(Vista::Nada),
        ultima: RefCell::default(),
        en_foto: Cell::new(false),
        pintado: RefCell::default(),
    });
    hueco.replace(Rc::downgrade(&panel));
    panel.atender_al_tamano();
    panel.escuchar();
    let suyo = panel.clone();
    glib::spawn_future_local(async move { suyo.empezar().await });
    // La ventana es la dueña del panel: se va con ella.
    let dueno = RefCell::new(Some(panel));
    ventana.connect_destroy(move |_| drop(dueno.take()));
    acciones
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

    async fn empezar(self: Rc<Self>) {
        match pedir::<Proyectos>(&self.cliente, "/api/proyectos".into()).await {
            Err(fallo) => self.avisar(&fallo.to_string()),
            Ok(proyectos) => {
                let primero = proyectos.proyectos.first().map(|proyecto| proyecto.nombre.clone());
                self.proyectos.replace(proyectos);
                if let Ok(costes) = pedir(&self.cliente, "/api/coste".into()).await {
                    self.costes.replace(costes);
                }
                if let Ok(cuotas) = pedir(&self.cliente, "/api/cuota".into()).await {
                    self.cuotas.replace(cuotas);
                }
                let en_nada = *self.vista.borrow() == Vista::Nada;
                if let Some(primero) = primero.filter(|_| en_nada) {
                    self.hacer(Accion::VerProyecto(primero));
                }
                self.pintar_barra();
            }
        }
    }

    fn avisar(&self, texto: &str) {
        self.avisos.add_toast(adw::Toast::builder().title(glib::markup_escape_text(texto)).timeout(5).build());
    }

    fn hacer(self: &Rc<Self>, accion: Accion) {
        match accion {
            Accion::VerProyecto(nombre) => self.ver(Vista::Proyecto(nombre)),
            Accion::VerTerminal(id) => self.ver(Vista::Terminal(id)),
            Accion::Nueva => self.abrir(None),
            Accion::Reanudar(id) => self.abrir(Some(id)),
            Accion::Cerrar(id) => self.cerrar(id),
            Accion::VerSesiones => {
                let ultima = self.ultima.borrow().clone();
                let primera = || self.sesiones.borrow().first().map(|sesion| sesion.datos.id.clone());
                if let Some(id) = ultima.or_else(primera) {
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
                    self.cerrar(id);
                }
            }
            Accion::Ensanchar => {
                let ancha = self.con_lado.shows_sidebar();
                self.con_lado.set_show_sidebar(!ancha);
                let (trazo, rotulo) = if ancha {
                    (trazos::ESTRECHAR, t("Mostrar la columna"))
                } else {
                    (trazos::ENSANCHAR, t("Terminal a todo lo ancho"))
                };
                self.ensanchar.set_child(Some(&icono(trazo, 16)));
                self.ensanchar.set_tooltip_text(Some(&rotulo));
            }
            Accion::VerCara(cual) => if self.en_sesion() { &self.lado } else { &self.notas }.ver(&cual),
            Accion::Pendiente => self.avisar(&t("En esta maqueta, ese botón aún no hace nada.")),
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
        self.vista.replace(vista.clone());
        let en_sesion = self.en_sesion();
        self.vistas.set_visible_child_name(if en_sesion { "sesion" } else { "cabina" });
        if let Some(escena) = &self.escena {
            escena.nodo.set_visible(!en_sesion);
        }
        self.poner_botones_de_sacar();
        if let Vista::Terminal(id) = &vista {
            self.ultima.replace(Some(id.clone()));
            self.terminales.set_visible_child_name(id);
            if let Some(sesion) = self.sesiones.borrow().iter().find(|s| s.datos.id == *id) {
                sesion.terminal.enfocar();
            }
        }
        self.pintar_barra();
        self.pintar_vivo();
        self.cargar();
    }

    /// Lee el proyecto que se mira y lo pinta, si al llegar la respuesta se sigue mirando.
    fn cargar(self: &Rc<Self>) {
        let Some(nombre) = self.proyecto() else { return };
        let panel = self.clone();
        glib::spawn_future_local(async move {
            let ruta = |que: &str| con_consulta(que, &[("nombre", &nombre)]);
            let detalle = pedir::<Detalle>(&panel.cliente, ruta("/api/proyecto")).await;
            if panel.proyecto().as_ref() != Some(&nombre) {
                return;
            }
            match detalle {
                Err(fallo) => return panel.avisar(&fallo.to_string()),
                Ok(detalle) => {
                    let otro = panel.detalle.borrow().as_ref().is_none_or(|previo| previo.nombre != detalle.nombre);
                    panel.detalle.replace(Some(detalle));
                    if otro {
                        panel.servicios.replace(Servicios::default());
                    }
                }
            }
            panel.pintar_proyecto();
            panel.pintar_notas();
            if let Ok(servicios) = pedir::<Servicios>(&panel.cliente, ruta("/api/servicios")).await {
                if panel.proyecto().as_ref() == Some(&nombre) {
                    panel.servicios.replace(servicios);
                    panel.pintar_proyecto();
                }
            }
        });
    }

    fn abrir(self: &Rc<Self>, reanudar: Option<String>) {
        let Some(proyecto) = self.proyecto() else { return };
        let (ruta, mut cuerpo) = ("/api/sesion", json!({ "proyecto": proyecto }));
        if let Some(id) = reanudar {
            cuerpo["reanudar"] = id.into();
        } else if self.detalle.borrow().as_ref().is_some_and(|detalle| !detalle.tiene_ficha) {
            return self.hacer(Accion::Pendiente);
        }
        let panel = self.clone();
        glib::spawn_future_local(async move {
            match mandar::<Abierta>(&panel.cliente, ruta, cuerpo).await {
                Err(fallo) => panel.avisar(&fallo.to_string()),
                Ok(Abierta { terminal: Some(datos) }) => {
                    let id = datos.id.clone();
                    panel.alta(datos);
                    panel.ver(Vista::Terminal(id));
                }
                Ok(_) => {}
            }
        });
    }

    fn cerrar(self: &Rc<Self>, id: String) {
        let Some((titulo, viva)) =
            self.sesiones.borrow().iter().find(|s| s.datos.id == id).map(|s| (s.datos.titulo.clone(), s.datos.viva))
        else {
            return;
        };
        let panel = self.clone();
        glib::spawn_future_local(async move {
            if viva {
                let pregunta = adw::AlertDialog::new(Some(&t_con("¿Cerrar «{titulo}»?", &[("titulo", &titulo)])), None);
                pregunta.set_body(&t("La conversación se guarda y se puede reanudar."));
                pregunta.add_responses(&[("no", &t("Cancelar")), ("si", &t("Cerrar la sesión"))]);
                pregunta.set_response_appearance("si", adw::ResponseAppearance::Destructive);
                pregunta.set_default_response(Some("no"));
                if pregunta.choose_future(Some(&panel.ventana)).await != "si" {
                    return;
                }
            }
            match mandar::<Value>(&panel.cliente, "/api/terminal", json!({ "id": id, "accion": "cerrar" })).await {
                Ok(_) | Err(Fallo::DelServidor { estado: 404, .. }) => panel.baja(&id),
                Err(fallo) => panel.avisar(&fallo.to_string()),
            }
        });
    }

    // ---------- Lo que llega por el flujo ----------

    fn escuchar(self: &Rc<Self>) {
        let (enviar, recibir) = async_channel::bounded(256);
        flujo::seguir(self.cliente.clone(), &REINTENTOS, move |aviso| enviar.send_blocking(aviso).is_ok());
        let panel = Rc::downgrade(self);
        glib::spawn_future_local(async move {
            while let Ok(aviso) = recibir.recv().await {
                let Some(panel) = panel.upgrade() else { return };
                panel.atender(aviso);
            }
        });
    }

    fn atender(self: &Rc<Self>, aviso: Aviso) {
        match aviso {
            Aviso::Conectado => {
                self.corte.set_revealed(false);
                self.en_foto.set(true);
                self.sesiones.borrow_mut().iter_mut().for_each(|sesion| sesion.vista = false);
            }
            Aviso::Desconectado => self.corte.set_revealed(true),
            Aviso::SinLlave => {
                self.corte.set_title(&Fallo::SinLlave.to_string());
                self.corte.set_revealed(true);
            }
            Aviso::Suceso(Suceso::Alta { terminal }) => self.alta(terminal),
            Aviso::Suceso(Suceso::Salida { id, bytes }) => {
                if let Some(sesion) = self.sesiones.borrow().iter().find(|s| s.datos.id == id) {
                    sesion.terminal.escribir(&bytes);
                }
            }
            Aviso::Suceso(Suceso::Vivo { id, vivo }) => {
                let Ok(vivo) = serde_json::from_value::<Vivo>(vivo) else { return };
                if let Some(sesion) = self.sesiones.borrow_mut().iter_mut().find(|s| s.datos.id == id) {
                    sesion.vivo = Some(vivo);
                }
                self.pintar_barra();
                self.pintar_vivo();
            }
            Aviso::Suceso(Suceso::Fin { id, codigo }) => {
                if let Some(sesion) = self.sesiones.borrow_mut().iter_mut().find(|s| s.datos.id == id) {
                    (sesion.datos.viva, sesion.datos.codigo) = (false, codigo);
                }
                self.pintar_barra();
            }
            Aviso::Suceso(Suceso::Baja { id }) => self.baja(&id),
            Aviso::Suceso(Suceso::AlDia) => {
                self.en_foto.set(false);
                let idas: Vec<String> = self.sesiones.borrow().iter().filter(|s| !s.vista).map(|s| s.datos.id.clone()).collect();
                idas.iter().for_each(|id| self.baja(id));
                self.sesiones.borrow().iter().for_each(|sesion| sesion.terminal.repintada());
                self.pintar_barra();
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
            let cola = Cola::nueva(move |texto| {
                cliente.mandar::<Value>("/api/terminal", &json!({ "id": suyo, "accion": "teclas", "datos": texto })).is_ok()
            });
            let (cliente, suyo) = (self.cliente.clone(), id.clone());
            let al_medir = move |filas, columnas| {
                cliente.recordar_tamano(filas, columnas);
                let (cliente, id) = (cliente.clone(), suyo.clone());
                gio::spawn_blocking(move || {
                    let _ = cliente.mandar::<Value>(
                        "/api/terminal",
                        &json!({ "id": id, "accion": "tamano", "filas": filas, "columnas": columnas }),
                    );
                });
            };
            let terminal = Terminal::nueva(filas, columnas, move |texto| cola.teclear(texto), al_medir);
            self.terminales.add_named(&terminal.nodo, Some(&id));
            sesiones.push(Sesion { datos: datos.clone(), vivo: None, terminal, vista: true });
            sesiones.len() - 1
        });
        let sesion = &mut sesiones[puesto];
        (sesion.datos, sesion.vista) = (datos, true);
        if en_foto {
            sesion.terminal.repintar(filas, columnas);
        }
        drop(sesiones);
        self.pintar_barra();
    }

    fn baja(self: &Rc<Self>, id: &str) {
        let puesto = self.sesiones.borrow().iter().position(|s| s.datos.id == id);
        let Some(puesto) = puesto else { return };
        let ida = self.sesiones.borrow_mut().remove(puesto);
        self.terminales.remove(&ida.terminal.nodo);
        self.ultima.borrow_mut().take_if(|ultima| *ultima == id);
        let se_veia = *self.vista.borrow() == Vista::Terminal(id.into());
        if se_veia {
            self.ver(Vista::Proyecto(ida.datos.proyecto));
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
        let cuotas = self.cuotas.borrow();
        if !self.cambia(0, format!("{vista:?}{:?}{abiertas:?}{cuotas:?}", proyectos.proyectos)) {
            return;
        }
        let activa = match &*vista {
            Vista::Terminal(id) => sesiones.iter().find(|sesion| sesion.datos.id == *id),
            _ => None,
        };
        if let Some(Sesion { datos: activa, .. }) = activa {
            self.cabecera.pintar_sesiones(abiertas.into_iter(), &activa.id, &activa.proyecto);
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
        if !self.cambia(1, format!("{datos:?}{vivo:?}")) {
            return;
        }
        vaciar(&self.titulo);
        self.titulo.append(&luz(8, if datos.viva { VERDE } else { TINTA_3 }, datos.viva));
        self.titulo.append(&recortada(&datos.titulo, &["texto", "gorda"]));
        let proyecto = luz(6, color_de_proyecto(&datos.proyecto), true);
        let proyecto = fila(6, &[proyecto.upcast_ref(), etiqueta(&datos.proyecto, &[]).upcast_ref()]);
        proyecto.add_css_class("chip");
        proyecto.set_valign(gtk::Align::Center);
        self.titulo.append(&proyecto);
        let modelo = vivo.as_ref().and_then(|v| v.modelo.clone());
        let rama = vivo.as_ref().and_then(|v| v.rama.clone()).filter(|rama| !rama.is_empty());
        let detalle: Vec<String> = modelo.into_iter().chain(rama.map(|rama| t_con("rama {rama}", &[("rama", &rama)]))).collect();
        self.titulo.append(&recortada(&detalle.join(" · "), &["texto", "apagado"]));
        self.titulo.append(&muelle());
        self.lado.poner("vivo", &vivo::columna_viva(vivo.as_ref()));
    }

    fn pintar_notas(self: &Rc<Self>) {
        let detalle = self.detalle.borrow();
        let Some(detalle) = detalle.as_ref() else { return };
        if !self.cambia(2, format!("{detalle:?}")) {
            return;
        }
        let abiertas = detalle.tareas.iter().filter(|tarea| !tarea.hecha).count();
        for caras in [&self.notas, &self.lado] {
            caras.contar(abiertas);
            caras.poner("tareas", &desplazable(&notas::tareas(detalle, &self.acciones), "notas"));
        }
        self.notas.poner("bitacora", &desplazable(&notas::bitacora(detalle), "notas"));
        self.notas.poner("ficha", &desplazable(&notas::ficha(detalle), "notas"));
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
            self.notas.poner("tareas", &desplazable(&falta, "del-proyecto"));
        }
    }

    fn pintar_proyecto(self: &Rc<Self>) {
        let detalle = self.detalle.borrow();
        let Some(detalle) = detalle.as_ref() else { return };
        let abiertas: HashSet<String> =
            self.sesiones.borrow().iter().filter(|s| s.datos.viva).filter_map(|s| s.datos.sesion.clone()).collect();
        let (servicios, costes, aviso) = (self.servicios.borrow(), self.costes.borrow(), self.proyectos.borrow().aviso_contexto);
        let contenido = Contenido {
            detalle,
            servicios: &servicios.servicios,
            coste: costes.proyectos.get(&detalle.nombre),
            aviso,
            abiertas: &abiertas,
        };
        identidad::pintar(&self.identidad, &contenido, &self.acciones);
        self.centro.pintar(&contenido);
        if let Some(escena) = &self.escena {
            escena.poner(&detalle.nombre, &detalle.sesiones, aviso, &abiertas);
        }
    }
}
