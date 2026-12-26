//! Los agentes de un proyecto: las sesiones en segundo plano que ManAgents lanza sobre una tarea `#auto`, cada una en su
//! worktree y con un tope de tiempo, y las que la persona haya dejado así en esa carpeta.

use std::cell::{Cell, RefCell};
use std::collections::HashSet;
use std::rc::Rc;
use std::time::Duration;

use gtk::prelude::*;

use crate::cabecera::nombre_de_herramienta;
use crate::datos::{Agente, Modelo, Servicio, Tarea};
use crate::idioma::{t, t_con};
use crate::piezas::{
    bajado, boton, boton_con, boton_de_icono, columna, dar_el_teclado, etiqueta, fila, icono, luz, muelle, parrafo, trazos,
    vaciar, Renglones, CORAL, ORO, VERDE, VIOLETA,
};
use crate::tiempo::cuando;
use crate::ventana::{Accion, Acciones};

/// Lo que se espera a que se confirme un borrado o se elija un modelo antes de quitar la pregunta.
pub const SIN_CONTESTAR: Duration = Duration::from_secs(30);
const A_LA_VISTA: usize = 3;

/// Lo que el proyecto tiene en marcha, tal como se supo la última vez.
#[derive(Debug, Default)]
pub struct Marcha {
    /// `None`: aún no se sabe.
    pub servicios: Option<Vec<Servicio>>,
    pub agentes: Option<Vec<Agente>>,
    pub tope: Option<u32>,
    pub modelos: Vec<Modelo>,
    /// A lo que se le ha mandado algo que aún no ha contestado («Faro/servicio/web»).
    pub ocupados: HashSet<String>,
    /// Se ven también los agentes más antiguos.
    pub anteriores: bool,
    /// El que se ha pedido borrar y espera el sí.
    pub borrando: Option<String>,
}

impl Marcha {
    /// Lo de antes era de otro proyecto. Con qué se lanza es lo mismo en todos.
    pub fn olvidar(&mut self) {
        (self.servicios, self.agentes, self.anteriores, self.borrando) = (None, None, false, None);
    }

    pub fn ocupado(&self, proyecto: &str, de: &str, id: &str) -> bool {
        self.ocupados.contains(&clave(proyecto, de, id))
    }

    /// Cambia algo de un momento a otro, y conviene preguntar más a menudo.
    pub fn con_prisa(&self) -> bool {
        let de_paso = |servicio: &Servicio| matches!(servicio.estado.as_str(), "arrancando" | "parando");
        self.servicios.iter().flatten().any(de_paso) || self.agentes.iter().flatten().any(Agente::trabaja)
    }

    /// Alguno puede haber dejado algo escrito en la bóveda desde `antes`: el que trabajaba y ya no o, la primera vez que se
    /// pregunta, el que acabó sin nadie mirando y tiene su tarea sin informe.
    pub fn hay_que_releer(&self, antes: Option<&[Agente]>, tareas: &[Tarea]) -> bool {
        let ahora = self.agentes.as_deref().unwrap_or_default();
        match antes {
            Some(antes) => antes.iter().filter(|a| a.trabaja()).any(|a| ahora.iter().any(|b| b.id == a.id && !b.trabaja())),
            None => {
                tareas.iter().any(|tarea| tarea.revisar && tarea.informe.is_none() && tarea.borrador.is_none())
                    && ahora.iter().any(|agente| agente.auto && !agente.trabaja())
            }
        }
    }
}

pub fn clave(proyecto: &str, de: &str, id: &str) -> String {
    format!("{proyecto}/{de}/{id}")
}

impl Agente {
    pub fn trabaja(&self) -> bool {
        self.estado == "trabajando"
    }
}

/// Cómo se llama y cómo se ve el estado de un agente: su nombre, el color de la luz, si brilla y el del texto.
pub fn aspecto(estado: &str) -> (String, &'static str, bool, &'static str) {
    match estado {
        "trabajando" => (t("Trabajando…"), VIOLETA, true, "violeta"),
        "esperando" => (t("Espera una respuesta"), CORAL, true, "coral"),
        "terminado" => (t("Ha terminado"), VERDE, true, "verde"),
        "parado" => (t("Parado sin acabar"), ORO, false, "oro"),
        _ => (t("No se sabe"), "#444b69", false, "menor"),
    }
}

/// Los que se ven: los más recientes y los que siguen vivos o, si se pide, todos.
fn a_la_vista(agentes: &[Agente], todos: bool) -> Vec<&Agente> {
    agentes.iter().enumerate().filter(|(i, agente)| todos || *i < A_LA_VISTA || agente.vivo).map(|(_, agente)| agente).collect()
}

/// El bloque entero, si hay alguno.
pub fn bloque(proyecto: &str, marcha: &Marcha, acciones: &Acciones) -> Option<gtk::Widget> {
    let agentes = marcha.agentes.as_deref().filter(|agentes| !agentes.is_empty())?;
    let trabajando = agentes.iter().filter(|agente| agente.trabaja()).count();
    let resumen = match (trabajando, agentes.len()) {
        (0, 1) => format!("1 {}", t("sesión")),
        (0, n) => format!("{n} {}", t("sesiones")),
        (n, _) => t_con("{n} trabajando", &[("n", &n)]),
    };
    let titulo = fila(
        8,
        &[
            icono(trazos::AGENTE, 16).upcast_ref(),
            etiqueta(&t("Agentes"), &["mediano", "negrita"]).upcast_ref(),
            muelle().upcast_ref(),
            etiqueta(&resumen, &["menor", "cifras"]).upcast_ref(),
        ],
    );
    titulo.add_css_class("secundario");
    let todo = columna(8, &[titulo.upcast_ref()]);
    for agente in a_la_vista(agentes, marcha.anteriores) {
        todo.append(&un_agente(proyecto, agente, marcha, acciones));
    }
    let de_mas = agentes.len() - a_la_vista(agentes, false).len();
    if de_mas > 0 {
        let texto = match (marcha.anteriores, de_mas) {
            (true, _) => t("Ver solo las últimas"),
            (_, 1) => t("Ver 1 anterior"),
            (_, n) => t_con("Ver {n} anteriores", &[("n", &n)]),
        };
        let suyas = acciones.clone();
        let ver = boton_con(&etiqueta(&texto, &["enlazado"]), &["suelto"], move || suyas(Accion::VerAnteriores));
        ver.set_widget_name("agentes-anteriores");
        ver.set_halign(gtk::Align::Start);
        todo.append(&ver);
    }
    Some(todo.upcast())
}

fn un_agente(proyecto: &str, agente: &Agente, marcha: &Marcha, acciones: &Acciones) -> gtk::Widget {
    let ocupado = marcha.ocupado(proyecto, "agente", &agente.id);
    let (estado, tono, encendida, clase) = aspecto(&agente.estado);
    let nombre = if agente.tarea.is_empty() { t("Sin nombre") } else { agente.tarea.clone() };
    let nombre = parrafo(&gtk::glib::markup_escape_text(&nombre), &["texto", "negrita"]);
    let datos = Renglones::nuevos(8, 0);
    datos.append(&etiqueta(&estado, &["chico", "negrita", clase]));
    if let Some(desde) = &agente.desde {
        datos.append(&etiqueta(&cuando(desde), &["menor"]));
    }
    if agente.herramienta != "claude-code" {
        let herramienta = nombre_de_herramienta(&agente.herramienta);
        let suya = etiqueta(herramienta, &["chico", "de-herramienta"]);
        suya.set_tooltip_text(Some(&t_con("Agente de {herramienta}", &[("herramienta", &herramienta)])));
        datos.append(&suya);
    }
    let textos = columna(2, &[nombre.upcast_ref(), datos.upcast_ref()]);
    textos.set_hexpand(true);
    let aclaracion = match (agente.estado.as_str(), agente.auto) {
        ("esperando", _) => Some(t("Adjunta la sesión para contestarle.")),
        ("parado", true) => Some(t("La paró el tope de tiempo o alguien a mano. Cómo acabó y lo que hizo están en su informe.")),
        ("parado", false) => Some(t("La paró el tope de tiempo o alguien a mano. Lo que dejó dicho está en el registro.")),
        _ => None,
    };
    if let Some(aclaracion) = aclaracion {
        textos.append(&parrafo(&gtk::glib::markup_escape_text(&aclaracion), &["menor"]));
    }
    if let Some(rama) = agente.rama.as_deref().filter(|rama| !rama.is_empty()) {
        let marca = bajado(3, icono(trazos::RAMA, 12));
        marca.set_valign(gtk::Align::Start);
        let rama = parrafo(&gtk::glib::markup_escape_text(rama), &["mono"]);
        rama.set_hexpand(true);
        let suya = bajado(2, fila(6, &[marca.upcast_ref(), rama.upcast_ref()]));
        suya.add_css_class("menor");
        textos.append(&suya);
    }
    let punto = bajado(6, luz(9, tono, encendida));
    punto.set_valign(gtk::Align::Start);
    let arriba = fila(9, &[punto.upcast_ref(), textos.upcast_ref()]);
    if !agente.trabaja() {
        let (suyas, id) = (acciones.clone(), agente.id.clone());
        let clases = ["boton", "de-icono", "borra", "sin-marco"];
        let pedir = boton_de_icono(trazos::PAPELERA, 14, &t("Borrar el agente"), &clases, move || {
            suyas(Accion::PreguntarPorAgente(Some(id.clone())))
        });
        pedir.set_tooltip_text(Some(&t("Borrar el agente: su sesión, su worktree y su conversación")));
        pedir.set_widget_name(&format!("pedir-borrar-{}", agente.id));
        pedir.set_valign(gtk::Align::Start);
        pedir.set_sensitive(!ocupado);
        arriba.append(&pedir);
    }

    let hecho = columna(11, &[arriba.upcast_ref(), botones(agente, ocupado, acciones).upcast_ref()]);
    if marcha.borrando.as_ref() == Some(&agente.id) {
        hecho.append(&pregunta(agente, acciones));
    }
    hecho.add_css_class("tarjeta");
    hecho.upcast()
}

/// De dos en dos: primero la sesión (adjuntarla, su registro, pararla) y después su informe (abrirlo, conservarlo). Si
/// quedan impares, el último ocupa la fila entera.
fn botones(agente: &Agente, ocupado: bool, acciones: &Acciones) -> gtk::Grid {
    let id = &agente.id;
    let uno = |trazo, texto: String, nombre: &str, accion: Accion| {
        let suyas = acciones.clone();
        let hecho = boton(Some(trazo), &texto, &["boton"], move || suyas(accion.clone()));
        hecho.set_widget_name(&format!("{nombre}-{id}"));
        hecho
    };
    let mandar = |trazo, texto: String, que: &'static str| {
        let hecho = uno(trazo, texto, que, Accion::MandarAlAgente { id: id.clone(), que });
        hecho.set_sensitive(!ocupado);
        hecho.upcast::<gtk::Widget>()
    };
    let mut puestos: Vec<gtk::Widget> = Vec::new();
    // Uno de OpenCode no se adjunta mientras trabaja: se abre su sesión cuando acaba.
    if agente.adjuntable {
        puestos.push(mandar(trazos::TERMINAL, t("Adjuntar"), "adjuntar"));
    }
    let leer = |informe| Accion::LeerAgente { id: id.clone(), informe };
    puestos.push(uno(trazos::DOCUMENTO, t("Registro"), "registro", leer(false)).upcast());
    if agente.vivo {
        puestos.push(mandar(trazos::PARAR, t("Parar"), "parar"));
    }
    if agente.auto {
        let informe = uno(trazos::HECHO, t("Informe"), "informe", leer(true));
        informe.set_tooltip_text(Some(&t(
            "Lo que mide ManAgents de su trabajo y lo que afirma el agente, con la marca de su prueba",
        )));
        puestos.push(informe.upcast());
    }
    if agente.auto && !agente.trabaja() {
        let (ultimo, dicho) = if agente.conservado {
            let dentro = fila(6, &[icono(trazos::HECHO, 13).upcast_ref(), etiqueta(&t("Conservado"), &[]).upcast_ref()]);
            dentro.set_halign(gtk::Align::Center);
            dentro.set_hexpand(true);
            let hecho = fila(0, &[dentro.upcast_ref()]);
            hecho.add_css_class("conservado");
            (hecho.upcast(), t("Su informe y su registro están en Informes/ del proyecto: se abren en «Informes guardados»"))
        } else {
            let hecho = mandar(trazos::HECHO, t("Conservar"), "conservar");
            hecho.add_css_class("abierta");
            (hecho, t("Lo das por bueno: su informe y su registro de ahora pasan a Informes/ del proyecto y ya no cambian"))
        };
        ultimo.set_tooltip_text(Some(&dicho));
        puestos.push(ultimo);
    }
    let rejilla = gtk::Grid::builder().column_homogeneous(true).column_spacing(8).row_spacing(8).build();
    let cuantos = puestos.len();
    for (i, puesto) in puestos.iter().enumerate() {
        let sola = i + 1 == cuantos && cuantos % 2 == 1;
        rejilla.attach(puesto, i as i32 % 2, i as i32 / 2, if sola { 2 } else { 1 }, 1);
    }
    rejilla
}

fn pregunta(agente: &Agente, acciones: &Acciones) -> gtk::Widget {
    let mut dicho = vec![if agente.auto {
        t("¿Borrar el agente? Se borran su sesión, su worktree y su conversación.")
    } else {
        t("¿Borrar esta sesión en segundo plano? Se borran la sesión, su worktree y su conversación.")
    }];
    if agente.auto {
        dicho.push(if agente.conservado {
            t("Su informe y su registro siguen en Informes/.")
        } else {
            t("Su informe y su registro no están conservados: se perderán.")
        });
    }
    if agente.vivo {
        dicho.push(t("Antes se para."));
    }
    dicho.push(t("Si su rama tiene commits que no están en otra rama, no se borra."));
    let texto = parrafo(&gtk::glib::markup_escape_text(&dicho.join(" ")), &["chico", "secundario"]);
    let (suyas, id) = (acciones.clone(), agente.id.clone());
    let borrar = boton(Some(trazos::PAPELERA), &t("Borrar"), &["boton", "de-peligro"], move || {
        suyas(Accion::MandarAlAgente { id: id.clone(), que: "borrar" })
    });
    borrar.set_widget_name(&format!("borrar-{}", agente.id));
    let suyas = acciones.clone();
    let cancelar =
        boton_con(&etiqueta(&t("Cancelar"), &["enlazado"]), &["suelto"], move || suyas(Accion::PreguntarPorAgente(None)));
    cancelar.set_widget_name(&format!("no-borrar-{}", agente.id));
    let hecha = columna(8, &[texto.upcast_ref(), fila(9, &[borrar.upcast_ref(), cancelar.upcast_ref()]).upcast_ref()]);
    hecha.add_css_class("recuadro");
    hecha.add_css_class("de-coral");
    hecha.upcast()
}

/// El botón de una tarea `#auto`. Lanzar un agente gasta tokens y trabaja solo: pulsarlo no lanza, abre la elección de
/// modelo, y es elegir uno lo que lo lanza.
pub fn boton_de_lanzar(proyecto: &str, tarea: &Tarea, marcha: &Rc<RefCell<Marcha>>, acciones: &Acciones) -> gtk::Widget {
    let caja = columna(6, &[]);
    caja.set_halign(gtk::Align::Start);
    let suyo = Rc::new(Lanzador {
        caja: caja.clone(),
        nombre: format!("agente-{}", tarea.linea),
        clave: clave(proyecto, "tarea", &tarea.linea.to_string()),
        linea: tarea.linea,
        texto: tarea.texto.clone(),
        marcha: marcha.clone(),
        acciones: acciones.clone(),
        veces: Cell::new(0),
    });
    suyo.reposo();
    // La caja es la dueña: se va con ella.
    let dueno = RefCell::new(Some(suyo));
    caja.connect_destroy(move |_| drop(dueno.take()));
    caja.upcast()
}

struct Lanzador {
    caja: gtk::Box,
    nombre: String,
    clave: String,
    linea: u32,
    texto: String,
    marcha: Rc<RefCell<Marcha>>,
    acciones: Acciones,
    /// Cuántas veces se ha abierto la elección: cada una caduca por su lado.
    veces: Cell<u32>,
}

impl Lanzador {
    fn reposo(self: &Rc<Self>) {
        self.veces.set(self.veces.get() + 1);
        vaciar(&self.caja);
        let enviando = self.marcha.borrow().ocupados.contains(&self.clave);
        let texto = if enviando { t("Enviando la orden…") } else { t("Lanzar agente") };
        let suyo = Rc::downgrade(self);
        let lanzar = boton(Some(trazos::AGENTE), &texto, &["boton", "lanzar"], move || {
            if let Some(suyo) = suyo.upgrade().filter(|suyo| !suyo.marcha.borrow().ocupados.contains(&suyo.clave)) {
                suyo.elegir();
            }
        });
        lanzar.set_tooltip_text(Some(&t("Abre un agente en segundo plano, en su propio worktree, para esta tarea")));
        lanzar.set_widget_name(&self.nombre);
        lanzar.set_halign(gtk::Align::Start);
        self.caja.append(&lanzar);
    }

    fn volver(self: &Rc<Self>) {
        let con_el_teclado = self.caja.root().and_then(|raiz| raiz.focus()).is_some_and(|foco| foco.is_ancestor(&self.caja));
        self.reposo();
        if con_el_teclado {
            dar_el_teclado(&self.caja, &self.nombre);
        }
    }

    fn elegir(self: &Rc<Self>) {
        vaciar(&self.caja);
        let marcha = self.marcha.borrow();
        let modelos = if marcha.modelos.is_empty() {
            let nota = String::new();
            vec![Modelo { id: None, nombre: t("Lanzar"), nota, defecto: true, herramienta: "claude-code".into() }]
        } else {
            marcha.modelos.clone()
        };
        let varias = modelos.iter().any(|modelo| modelo.herramienta != modelos[0].herramienta);
        let pregunta = if varias { t("¿Con qué herramienta y modelo?") } else { t("¿Con qué modelo?") };
        let cuanto = match marcha.tope {
            Some(tope) => t_con("Trabajará solo hasta {tope} min.", &[("tope", &tope)]),
            None => t("Trabajará solo."),
        };
        self.caja.append(&parrafo(&format!("{cuanto} {pregunta}"), &["chico", "secundario"]));
        let opciones = Renglones::nuevos(6, 6);
        for modelo in &modelos {
            let dentro = fila(6, &[]);
            // Los de otra herramienta llevan su nombre delante: «OpenCode · su modelo».
            if modelo.herramienta != "claude-code" {
                let suya = format!("{} ·", nombre_de_herramienta(&modelo.herramienta));
                dentro.append(&etiqueta(&suya, &["negrita", "violeta"]));
            }
            dentro.append(&etiqueta(&modelo.nombre, &[]));
            if modelo.defecto && modelos.len() > 1 {
                dentro.append(&etiqueta(&t("por defecto"), &["apagado"]));
            }
            let (suyo, este) = (Rc::downgrade(self), modelo.clone());
            let elegir = boton_con(&dentro, &["boton"], move || {
                let Some(suyo) = suyo.upgrade() else { return };
                suyo.volver();
                (suyo.acciones)(Accion::Lanzar { linea: suyo.linea, texto: suyo.texto.clone(), modelo: este.clone() });
            });
            if modelo.defecto {
                elegir.add_css_class("por-defecto");
                elegir.set_widget_name("por-defecto");
            }
            elegir.set_tooltip_text(Some(modelo.nota.as_str()).filter(|nota| !nota.is_empty()));
            opciones.append(&elegir);
        }
        self.caja.append(&opciones);
        let suyo = Rc::downgrade(self);
        let cancelar = boton_con(&etiqueta(&t("Cancelar"), &["enlazado"]), &["suelto"], move || {
            if let Some(suyo) = suyo.upgrade() {
                suyo.volver();
            }
        });
        cancelar.set_widget_name("sin-lanzar");
        cancelar.set_halign(gtk::Align::Start);
        self.caja.append(&cancelar);
        // Sin ninguno por defecto, el teclado no va a un modelo: un Intro de más lo lanzaría.
        if !dar_el_teclado(&self.caja, "por-defecto") {
            dar_el_teclado(&self.caja, "sin-lanzar");
        }
        // Si se deja abierto, se cierra solo: que no quede armado para un clic despistado.
        let vez = self.veces.get() + 1;
        self.veces.set(vez);
        let suyo = Rc::downgrade(self);
        gtk::glib::timeout_add_local_once(SIN_CONTESTAR, move || {
            if let Some(suyo) = suyo.upgrade().filter(|suyo| suyo.veces.get() == vez) {
                suyo.volver();
            }
        });
    }
}

#[cfg(test)]
mod pruebas {
    use super::*;

    fn uno(id: &str, estado: &str, vivo: bool) -> Agente {
        Agente {
            id: id.into(),
            tarea: "x".into(),
            auto: true,
            estado: estado.into(),
            vivo,
            desde: None,
            rama: None,
            herramienta: "claude-code".into(),
            adjuntable: true,
            conservado: false,
        }
    }

    #[test]
    fn a_la_vista_quedan_los_ultimos_y_los_que_siguen_vivos() {
        let todos: Vec<Agente> = (0..6).map(|i| uno(&i.to_string(), "terminado", i == 4)).collect();
        let vistos = |anteriores| a_la_vista(&todos, anteriores).iter().map(|a| a.id.clone()).collect::<String>();
        assert_eq!((vistos(false), vistos(true)), ("0124".into(), "012345".into()));
    }

    #[test]
    fn se_relee_la_boveda_cuando_un_agente_acaba() {
        let con = |estado| Marcha { agentes: Some(vec![uno("a", estado, true)]), ..Default::default() };
        let antes = [uno("a", "trabajando", true)];
        assert!(con("terminado").hay_que_releer(Some(&antes), &[]));
        assert!(!con("trabajando").hay_que_releer(Some(&antes), &[]));
        assert!(!con("terminado").hay_que_releer(Some(&[uno("a", "parado", false)]), &[]), "ya no trabajaba");

        // Al preguntar por primera vez: solo si hay una tarea por revisar que aún no enlaza su informe.
        let tarea = |borrador: Option<&str>| Tarea {
            linea: 1,
            ambito: String::new(),
            texto: "x".into(),
            hecha: false,
            auto: false,
            revisar: true,
            informe: None,
            borrador: borrador.map(Into::into),
        };
        assert!(con("terminado").hay_que_releer(None, &[tarea(None)]));
        assert!(!con("terminado").hay_que_releer(None, &[tarea(Some("a"))]));
        assert!(!con("trabajando").hay_que_releer(None, &[tarea(None)]));
    }
}
