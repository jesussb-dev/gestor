//! La ventana: proyectos a la izquierda, un proyecto o una sesión en el centro y sus notas (o «En vivo») a la derecha.

use std::cell::{Cell, RefCell};
use std::collections::HashSet;
use std::rc::Rc;
use std::sync::Arc;

use adw::prelude::*;
use gtk::{gio, glib};
use serde_json::{json, Value};

use crate::datos::{self, Abierta, Costes, Detalle, Proyectos, Servicios, Vivo};
use crate::flujo::{self, Aviso, Suceso, REINTENTOS};
use crate::http::{con_consulta, Cliente, Fallo};
use crate::idioma::{t, t_con};
use crate::piezas::{boton_de_icono, columna, etiqueta, fila, luz, recortada, trazos, VERDE};
use crate::proyecto::{Contenido, Pagina};
use crate::terminal::{Cola, Terminal};
use crate::{lateral, notas, vivo};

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
    Nueva,
    Reanudar(String),
    Cerrar(String),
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
    izquierda: adw::OverlaySplitView,
    derecha: adw::OverlaySplitView,
    lateral: gtk::ScrolledWindow,
    centro: gtk::Stack,
    pagina: Pagina,
    titulo: gtk::Box,
    terminales: gtk::Stack,
    caras: gtk::Stack,
    acciones: Acciones,
    proyectos: RefCell<Proyectos>,
    costes: RefCell<Costes>,
    detalle: RefCell<Option<Detalle>>,
    servicios: RefCell<Servicios>,
    sesiones: RefCell<Vec<Sesion>>,
    vista: RefCell<Vista>,
    en_foto: Cell<bool>,
    /// Lo que enseña cada columna: si no cambia, no se vuelve a pintar (se perdería el clic que estuviera a medias).
    pintado: RefCell<[String; 3]>,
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

fn desplazable(clase: &str) -> gtk::ScrolledWindow {
    gtk::ScrolledWindow::builder().hscrollbar_policy(gtk::PolicyType::Never).vexpand(true).css_classes([clase]).build()
}

/// Una cabecera sin título propio: lo que lleve lo pone quien la llama.
fn cabecera() -> adw::HeaderBar {
    adw::HeaderBar::builder().title_widget(&gtk::Box::default()).build()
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

    // Izquierda.
    let lateral = desplazable("columna-lateral");
    let marca = fila(8, &[etiqueta("✦", &["oro"]).upcast_ref(), etiqueta("ManAgents", &["marca"]).upcast_ref()]);
    marca.add_css_class("con-marca");
    let arriba = cabecera();
    arriba.pack_start(&marca);
    let suyas = acciones.clone();
    arriba.pack_end(&boton_de_icono(trazos::MAS, &t("Proyecto nuevo"), move || suyas(Accion::Pendiente)));
    let de_la_izquierda = adw::ToolbarView::builder().content(&lateral).build();
    de_la_izquierda.add_top_bar(&arriba);

    // Centro: el proyecto, con su cielo por debajo de la cabecera, o la terminal.
    let pagina = Pagina::nueva(con_escena, &acciones);
    let del_proyecto = adw::ToolbarView::builder().content(&pagina.nodo).extend_content_to_top_edge(true).build();
    let (barra_del_proyecto, barra_de_la_sesion) = (cabecera(), cabecera());
    barra_del_proyecto.add_css_class("sobre-el-cielo");
    del_proyecto.add_top_bar(&barra_del_proyecto);
    let titulo = fila(12, &[]);
    barra_de_la_sesion.pack_start(&titulo);
    let terminales = gtk::Stack::builder().vexpand(true).build();
    let de_la_sesion = adw::ToolbarView::builder().content(&terminales).css_classes(["de-la-sesion"]).build();
    de_la_sesion.add_top_bar(&barra_de_la_sesion);
    let centro = gtk::Stack::builder().transition_type(gtk::StackTransitionType::Crossfade).transition_duration(120).build();
    centro.add_named(&del_proyecto, Some("proyecto"));
    centro.add_named(&de_la_sesion, Some("sesion"));
    let corte = adw::Banner::new(&Fallo::SinRespuesta.to_string());
    let con_corte = columna(0, &[corte.upcast_ref(), centro.upcast_ref()]);
    centro.set_vexpand(true);

    // Derecha.
    let caras = gtk::Stack::builder().vexpand(true).build();
    for (cual, rotulo) in [("vivo", t("En vivo")), ("tareas", t("Tareas")), ("bitacora", t("Bitácora")), ("ficha", t("Ficha"))] {
        caras.add_titled(&desplazable("columna-de-notas"), Some(cual), &rotulo);
    }
    let selector = gtk::StackSwitcher::builder().stack(&caras).css_classes(["caras"]).valign(gtk::Align::Center).build();
    let arriba = cabecera();
    arriba.pack_start(&selector);
    let de_la_derecha = adw::ToolbarView::builder().content(&caras).build();
    de_la_derecha.add_top_bar(&arriba);

    let derecha = adw::OverlaySplitView::builder()
        .sidebar(&de_la_derecha)
        .content(&con_corte)
        .sidebar_position(gtk::PackType::End)
        .min_sidebar_width(320.0)
        .max_sidebar_width(400.0)
        .sidebar_width_fraction(0.34)
        .build();
    let izquierda = adw::OverlaySplitView::builder()
        .sidebar(&de_la_izquierda)
        .content(&derecha)
        .min_sidebar_width(230.0)
        .max_sidebar_width(280.0)
        .sidebar_width_fraction(0.19)
        .build();
    for barra in [&barra_del_proyecto, &barra_de_la_sesion] {
        // Con la ventana estrecha, cada columna se saca con su botón.
        for (columna, trazo, rotulo, al_final) in
            [(&izquierda, trazos::MENU, t("Proyectos"), false), (&derecha, trazos::DOCUMENTO, t("Tareas"), true)]
        {
            let suya = columna.clone();
            let sacar = boton_de_icono(trazo, &rotulo, move || suya.set_show_sidebar(!suya.shows_sidebar()));
            columna.bind_property("collapsed", &sacar, "visible").sync_create().build();
            if al_final {
                barra.pack_end(&sacar);
            } else {
                barra.pack_start(&sacar);
            }
        }
    }
    let suyas = acciones.clone();
    barra_de_la_sesion
        .pack_end(&boton_de_icono(trazos::ENSANCHAR, &t("Ensanchar la terminal"), move || suyas(Accion::Ensanchar)));
    let suyas = acciones.clone();
    barra_de_la_sesion.pack_end(&boton_de_icono(trazos::FUERA, &t("Abrir en Konsole"), move || suyas(Accion::Pendiente)));

    let avisos = adw::ToastOverlay::new();
    avisos.set_child(Some(&izquierda));
    ventana.set_content(Some(&avisos));
    ventana.set_size_request(620, 440);
    let estrecha = |hasta: f64| {
        adw::BreakpointCondition::new_length(adw::BreakpointConditionLengthType::MaxWidth, hasta, adw::LengthUnit::Px)
    };
    let sin_notas = adw::Breakpoint::new(estrecha(1120.0));
    sin_notas.add_setter(&derecha, "collapsed", Some(&true.to_value()));
    let sin_nada = adw::Breakpoint::new(estrecha(860.0));
    sin_nada.add_setter(&derecha, "collapsed", Some(&true.to_value()));
    sin_nada.add_setter(&izquierda, "collapsed", Some(&true.to_value()));
    ventana.add_breakpoint(sin_notas);
    ventana.add_breakpoint(sin_nada);

    let panel = Rc::new(Panel {
        cliente,
        ventana: ventana.clone(),
        avisos,
        corte,
        izquierda,
        derecha,
        lateral,
        centro,
        pagina,
        titulo,
        terminales,
        caras,
        acciones: acciones.clone(),
        proyectos: RefCell::default(),
        costes: RefCell::default(),
        detalle: RefCell::default(),
        servicios: RefCell::default(),
        sesiones: RefCell::default(),
        vista: RefCell::new(Vista::Nada),
        en_foto: Cell::new(false),
        pintado: RefCell::default(),
    });
    hueco.replace(Rc::downgrade(&panel));
    let suyo = Rc::downgrade(&panel);
    ventana.connect_default_height_notify(move |ventana| {
        if let Some(panel) = suyo.upgrade() {
            panel.pagina.plegar(ventana.default_height() < ALTO_CON_CIELO);
        }
    });
    panel.pagina.plegar(ventana.default_height() < ALTO_CON_CIELO);
    panel.escuchar();
    let suyo = panel.clone();
    glib::spawn_future_local(async move { suyo.empezar().await });
    // La ventana es la dueña del panel: se va con ella.
    let dueno = RefCell::new(Some(panel));
    ventana.connect_destroy(move |_| drop(dueno.take()));
    acciones
}

/// Por debajo de este alto de ventana, las sesiones importan más que el cielo.
const ALTO_CON_CIELO: i32 = 760;

impl Panel {
    async fn empezar(self: Rc<Self>) {
        match pedir::<Proyectos>(&self.cliente, "/api/proyectos".into()).await {
            Err(fallo) => self.avisar(&fallo.to_string()),
            Ok(proyectos) => {
                let primero = proyectos.proyectos.first().map(|proyecto| proyecto.nombre.clone());
                self.proyectos.replace(proyectos);
                if let Ok(costes) = pedir(&self.cliente, "/api/coste".into()).await {
                    self.costes.replace(costes);
                }
                let en_nada = *self.vista.borrow() == Vista::Nada;
                if let Some(primero) = primero.filter(|_| en_nada) {
                    self.hacer(Accion::VerProyecto(primero));
                }
                self.pintar_lateral();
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
            Accion::Ensanchar => {
                let ensanchada = self.izquierda.shows_sidebar() || self.derecha.shows_sidebar();
                self.izquierda.set_show_sidebar(!ensanchada);
                self.derecha.set_show_sidebar(!ensanchada);
            }
            Accion::VerCara(cual) => {
                if self.caras.child_by_name(&cual).is_some_and(|cara| self.caras.page(&cara).is_visible()) {
                    self.caras.set_visible_child_name(&cual);
                }
            }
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
        if self.izquierda.is_collapsed() {
            self.izquierda.set_show_sidebar(false);
        }
        let en_sesion = matches!(vista, Vista::Terminal(_));
        for (cual, toca) in [("vivo", en_sesion), ("bitacora", !en_sesion), ("ficha", !en_sesion)] {
            self.caras.page(&self.caras.child_by_name(cual).unwrap()).set_visible(toca);
        }
        self.caras.set_visible_child_name(if en_sesion { "vivo" } else { "tareas" });
        self.centro.set_visible_child_name(if en_sesion { "sesion" } else { "proyecto" });
        if !en_sesion && !self.izquierda.is_collapsed() {
            self.izquierda.set_show_sidebar(true);
            if !self.derecha.is_collapsed() {
                self.derecha.set_show_sidebar(true);
            }
        }
        if let Vista::Terminal(id) = &vista {
            self.terminales.set_visible_child_name(id);
            if let Some(sesion) = self.sesiones.borrow().iter().find(|s| s.datos.id == *id) {
                sesion.terminal.enfocar();
            }
        }
        self.pintar_lateral();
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
                self.pintar_lateral();
                self.pintar_vivo();
            }
            Aviso::Suceso(Suceso::Fin { id, codigo }) => {
                if let Some(sesion) = self.sesiones.borrow_mut().iter_mut().find(|s| s.datos.id == id) {
                    (sesion.datos.viva, sesion.datos.codigo) = (false, codigo);
                }
                self.pintar_lateral();
            }
            Aviso::Suceso(Suceso::Baja { id }) => self.baja(&id),
            Aviso::Suceso(Suceso::AlDia) => {
                self.en_foto.set(false);
                let idas: Vec<String> = self.sesiones.borrow().iter().filter(|s| !s.vista).map(|s| s.datos.id.clone()).collect();
                idas.iter().for_each(|id| self.baja(id));
                self.sesiones.borrow().iter().for_each(|sesion| sesion.terminal.repintada());
                self.pintar_lateral();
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
        self.pintar_lateral();
    }

    fn baja(self: &Rc<Self>, id: &str) {
        let puesto = self.sesiones.borrow().iter().position(|s| s.datos.id == id);
        let Some(puesto) = puesto else { return };
        let ida = self.sesiones.borrow_mut().remove(puesto);
        self.terminales.remove(&ida.terminal.nodo);
        let se_veia = *self.vista.borrow() == Vista::Terminal(id.into());
        if se_veia {
            self.ver(Vista::Proyecto(ida.datos.proyecto));
        } else {
            self.pintar_lateral();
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

    fn pintar_lateral(self: &Rc<Self>) {
        let (sesiones, vista, proyectos) = (self.sesiones.borrow(), self.vista.borrow(), self.proyectos.borrow());
        let visto = |s: &Sesion| format!("{:?}{:?}", s.datos, s.vivo.as_ref().map(|v| (v.trabajando, v.contexto)));
        if self.cambia(0, format!("{vista:?}{}{:?}", proyectos.proyectos.len(), sesiones.iter().map(visto).collect::<Vec<_>>())) {
            let abiertas = sesiones.iter().map(|sesion| (&sesion.datos, sesion.vivo.as_ref()));
            self.lateral.set_child(Some(&lateral::lista(&proyectos.proyectos, abiertas, &vista, &self.acciones)));
        }
    }

    fn pintar_vivo(self: &Rc<Self>) {
        let Vista::Terminal(id) = &*self.vista.borrow() else { return };
        let sesiones = self.sesiones.borrow();
        let Some(sesion) = sesiones.iter().find(|s| s.datos.id == *id) else { return };
        let vivo = sesion.vivo.as_ref();
        if self.cambia(1, format!("{:?}{vivo:?}", sesion.datos)) {
            crate::proyecto::vaciar(&self.titulo);
            let trabaja = sesion.datos.viva && vivo.is_some_and(|v| v.trabajando);
            self.titulo.append(&luz(if sesion.datos.viva { VERDE } else { crate::piezas::TINTA_3 }, trabaja));
            let nombre = recortada(&sesion.datos.titulo, &["titulo-de-sesion"]);
            let lo_demas =
                [Some(sesion.datos.proyecto.clone()), vivo.and_then(|v| v.modelo.clone()), vivo.and_then(|v| v.rama.clone())];
            let datos = fila(14, &[]);
            lo_demas
                .into_iter()
                .flatten()
                .filter(|dato| !dato.is_empty())
                .for_each(|dato| datos.append(&etiqueta(&dato, &["menor"])));
            self.titulo.append(&columna(0, &[nombre.upcast_ref(), datos.upcast_ref()]));
            self.cara("vivo").set_child(Some(&vivo::columna_viva(vivo)));
        }
    }

    fn cara(&self, cual: &str) -> gtk::ScrolledWindow {
        self.caras.child_by_name(cual).and_downcast().unwrap()
    }

    fn pintar_notas(self: &Rc<Self>) {
        let detalle = self.detalle.borrow();
        let Some(detalle) = detalle.as_ref() else { return };
        if self.cambia(2, format!("{detalle:?}")) {
            self.cara("tareas").set_child(Some(&notas::tareas(detalle, &self.acciones)));
            self.cara("bitacora").set_child(Some(&notas::bitacora(detalle)));
            self.cara("ficha").set_child(Some(&notas::ficha(detalle)));
        }
    }

    fn pintar_proyecto(self: &Rc<Self>) {
        let detalle = self.detalle.borrow();
        let Some(detalle) = detalle.as_ref() else { return };
        let abiertas: HashSet<String> =
            self.sesiones.borrow().iter().filter(|s| s.datos.viva).filter_map(|s| s.datos.sesion.clone()).collect();
        self.pagina.pintar(&Contenido {
            detalle,
            servicios: &self.servicios.borrow().servicios,
            coste: self.costes.borrow().proyectos.get(&detalle.nombre),
            aviso: self.proyectos.borrow().aviso_contexto,
            abiertas: &abiertas,
        });
    }
}
