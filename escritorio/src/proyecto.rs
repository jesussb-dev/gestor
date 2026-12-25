//! El centro de la ventana cuando se mira un proyecto: su cielo con lo que importa encima, sus sesiones y, siempre a la
//! vista abajo, sus servicios y sus agentes.

use std::cell::{Cell, RefCell};
use std::collections::HashSet;
use std::rc::Rc;

use gtk::prelude::*;

use crate::datos::{Coste, Detalle, Servicio, Sesion};
use crate::escena::Escena;
use crate::idioma::{cifra, en_dolares, en_miles, t, t_con};
use crate::md;
use crate::piezas::{
    boton, boton_de_icono, columna, etiqueta, fila, icono, luz, medidor, muelle, parrafo, recortada, trazos, CORAL, ORO, TINTA_3,
    VERDE,
};
use crate::tiempo::cuando;
use crate::ventana::{Accion, Acciones};

const ALTO_DEL_CIELO: i32 = 340;
/// Lo que va sobre el cielo no pasa de aquí: a su derecha gira el sistema.
const LETRAS_POR_LINEA: i32 = 44;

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

/// Todo lo que hace falta para pintar un proyecto.
pub struct Contenido<'a> {
    pub detalle: &'a Detalle,
    pub servicios: &'a [Servicio],
    pub coste: Option<&'a Coste>,
    pub aviso: u64,
    pub abiertas: &'a HashSet<String>,
}

pub struct Pagina {
    pub nodo: gtk::Box,
    escena: Option<Escena>,
    identidad: gtk::Box,
    sesiones: gtk::Box,
    pie: gtk::Box,
    orden: Rc<Cell<Orden>>,
    /// Vuelve a pintar la lista con lo último que se pintó, al cambiar el orden.
    lista: Rc<RefCell<Option<Lista>>>,
    acciones: Acciones,
}

struct Lista {
    sesiones: Vec<Sesion>,
    aviso: u64,
    abiertas: HashSet<String>,
    acumulado: Option<Coste>,
}

impl Pagina {
    pub fn nueva(con_escena: bool, acciones: &Acciones) -> Pagina {
        let identidad = columna(0, &[]);
        identidad.add_css_class("identidad");
        identidad.set_valign(gtk::Align::Center);
        identidad.set_halign(gtk::Align::Start);
        let escena = con_escena.then(Escena::nueva);
        let cielo = gtk::Overlay::builder().css_classes(["cielo"]).build();
        if let Some(escena) = &escena {
            cielo.set_child(Some(&escena.nodo));
        }
        cielo.add_overlay(&identidad);
        cielo.set_measure_overlay(&identidad, true);
        cielo.set_height_request(if con_escena { ALTO_DEL_CIELO } else { -1 });
        cielo.set_vexpand(false);
        cielo.set_overflow(gtk::Overflow::Hidden);

        let sesiones = columna(0, &[]);
        let desplaza = gtk::ScrolledWindow::builder()
            .child(&sesiones)
            .hscrollbar_policy(gtk::PolicyType::Never)
            .vexpand(true)
            .min_content_height(150)
            .build();
        let orden = Rc::new(Cell::new(Orden::Recientes));
        let lista: Rc<RefCell<Option<Lista>>> = Rc::default();

        let selector = fila(0, &[]);
        selector.add_css_class("selector");
        selector.set_valign(gtk::Align::Center);
        let mut primero: Option<gtk::ToggleButton> = None;
        for (cual, rotulo) in [(Orden::Recientes, t("Recientes")), (Orden::Contexto, t("Contexto")), (Orden::Coste, t("Coste"))] {
            let uno = gtk::ToggleButton::builder().label(rotulo).active(primero.is_none()).css_classes(["flat"]).build();
            uno.set_group(primero.as_ref());
            let (orden, lista, sesiones, acciones) = (orden.clone(), lista.clone(), sesiones.clone(), acciones.clone());
            uno.connect_toggled(move |uno| {
                if uno.is_active() {
                    orden.set(cual);
                    if let Some(lista) = lista.borrow().as_ref() {
                        pintar_sesiones(&sesiones, lista, cual, &acciones);
                    }
                }
            });
            selector.append(&uno);
            primero.get_or_insert(uno);
        }
        let cabecera = fila(12, &[etiqueta(&t("Sesiones"), &["h2"]).upcast_ref(), muelle().upcast_ref(), selector.upcast_ref()]);
        cabecera.add_css_class("cabecera-de-sesiones");

        let pie = fila(0, &[]);
        pie.set_homogeneous(true);
        pie.add_css_class("muelle-de-abajo");
        let nodo = columna(0, &[cielo.upcast_ref(), cabecera.upcast_ref(), desplaza.upcast_ref(), pie.upcast_ref()]);
        Pagina { nodo, escena, identidad, sesiones, pie, orden, lista, acciones: acciones.clone() }
    }

    /// Con poco alto, el cielo se pliega y queda solo lo que lleva encima.
    pub fn plegar(&self, plegada: bool) {
        if let Some(escena) = &self.escena {
            escena.nodo.set_visible(!plegada);
        }
        if let Some(cielo) = self.identidad.parent() {
            cielo.set_height_request(if plegada || self.escena.is_none() { -1 } else { ALTO_DEL_CIELO });
        }
    }

    pub fn pintar(&self, contenido: &Contenido) {
        let Contenido { detalle, servicios, coste, aviso, abiertas } = *contenido;
        if let Some(escena) = &self.escena {
            escena.poner(&detalle.nombre, &detalle.sesiones, aviso, abiertas);
        }
        vaciar(&self.identidad);
        self.pintar_identidad(detalle);
        let lista = Lista { sesiones: detalle.sesiones.clone(), aviso, abiertas: abiertas.clone(), acumulado: coste.cloned() };
        pintar_sesiones(&self.sesiones, &lista, self.orden.get(), &self.acciones);
        self.lista.replace(Some(lista));
        vaciar(&self.pie);
        self.pie.append(&self.bloque_de_servicios(servicios));
        self.pie.append(&self.bloque_de_agentes(detalle));
    }

    fn pintar_identidad(&self, detalle: &Detalle) {
        let todo = &self.identidad;
        todo.append(&parrafo(&gtk::glib::markup_escape_text(&detalle.nombre), &["nombre-de-proyecto"]));
        if !detalle.resumen.is_empty() {
            let resumen = parrafo(&md::en_linea(&detalle.resumen), &["resumen"]);
            resumen.set_max_width_chars(LETRAS_POR_LINEA);
            todo.append(&resumen);
        } else if !detalle.tiene_ficha {
            todo.append(&parrafo(&t("Carpeta sin ficha en la bóveda"), &["resumen"]));
        }
        let acciones = self.acciones.clone();
        let rotulo = if detalle.tiene_ficha { t("Nueva sesión") } else { t("Crear ficha") };
        let nueva = boton(Some(trazos::MAS), &rotulo, &["principal"], move || acciones(Accion::Nueva));
        let botones = fila(12, &[nueva.upcast_ref()]);
        botones.add_css_class("botones");
        if let Some(arranque) = &detalle.arranque {
            let cuanto = etiqueta(&format!("≈ {} tokens", en_miles(arranque.tokens)), &["menor", "cifras"]);
            cuanto.set_tooltip_text(Some(&t_con(
                "{n} de {tope} caracteres",
                &[("n", &cifra(arranque.caracteres)), ("tope", &cifra(arranque.tope))],
            )));
            botones.append(&cuanto);
        }
        todo.append(&botones);
        if let Some(seguir) = &detalle.seguir_por {
            let texto = parrafo(&md::en_linea(&seguir.texto), &["seguir-por"]);
            texto.set_max_width_chars(LETRAS_POR_LINEA);
            texto.set_lines(3);
            texto.set_ellipsize(gtk::pango::EllipsizeMode::End);
            texto.set_tooltip_text(Some(&seguir.entrada));
            todo.append(&etiqueta(&t("Por dónde seguir"), &["campo", "oro"]));
            todo.append(&texto);
        }
    }

    fn bloque_de_servicios(&self, servicios: &[Servicio]) -> gtk::Widget {
        let todo = columna(6, &[etiqueta(&t("Servicios"), &["h2"]).upcast_ref()]);
        if servicios.is_empty() {
            todo.append(&parrafo(&t("Este proyecto no tiene servicios definidos."), &["menor"]));
        }
        for servicio in servicios {
            let (nombre, tono, encendida) = aspecto(&servicio.estado);
            let puesto = servicio.puerto.map_or(nombre.clone(), |puerto| format!("{nombre}, {puerto}"));
            let textos = columna(
                0,
                &[recortada(&servicio.nombre, &["archivo"]).upcast_ref(), etiqueta(&puesto, &["menor", "cifras"]).upcast_ref()],
            );
            textos.set_hexpand(true);
            let acciones = self.acciones.clone();
            let marcha = !matches!(servicio.estado.as_str(), "en_marcha" | "arrancando" | "externo");
            let (trazo, rotulo) = if marcha { (trazos::ARRANCAR, t("Arrancar")) } else { (trazos::ASPA, t("Parar")) };
            let mandar = boton(Some(trazo), &rotulo, &["discreto"], move || acciones(Accion::Pendiente));
            todo.append(&fila(8, &[luz(tono, encendida).upcast_ref(), textos.upcast_ref(), mandar.upcast_ref()]));
        }
        todo.upcast()
    }

    fn bloque_de_agentes(&self, detalle: &Detalle) -> gtk::Widget {
        let para_el = detalle.tareas.iter().filter(|tarea| tarea.auto && !tarea.hecha).count();
        let todo = columna(6, &[etiqueta(&t("Agentes"), &["h2"]).upcast_ref()]);
        todo.append(&parrafo(&t("Ninguno en marcha."), &["menor"]));
        if para_el > 0 {
            todo.append(&parrafo(&t_con("Tareas que puede tomar: {n}", &[("n", &para_el)]), &["menor"]));
        }
        todo.upcast()
    }
}

/// Cómo se llama y cómo se ve el estado de un servicio.
fn aspecto(estado: &str) -> (String, &'static str, bool) {
    match estado {
        "en_marcha" => (t("En marcha"), VERDE, true),
        "arrancando" => (t("Arrancando…"), ORO, true),
        "parando" => (t("Parando…"), ORO, true),
        "fallido" => (t("Ha fallado"), CORAL, true),
        "incompleto" => (t("Incompleto"), CORAL, true),
        "externo" => (t("Puerto ocupado"), ORO, false),
        _ => (t("Parado"), TINTA_3, false),
    }
}

pub fn vaciar(caja: &gtk::Box) {
    while let Some(hijo) = caja.first_child() {
        caja.remove(&hijo);
    }
}

fn pintar_sesiones(caja: &gtk::Box, lista: &Lista, orden: Orden, acciones: &Acciones) {
    vaciar(caja);
    if lista.sesiones.is_empty() {
        caja.append(&parrafo(&t("Aún no hay sesiones en esta carpeta. La primera la abre el botón «Nueva sesión»."), &["vacio"]));
        return;
    }
    let maximo = lista.sesiones.iter().filter_map(|s| s.contexto).fold(2 * lista.aviso, u64::max) as f64;
    for sesion in ordenar(&lista.sesiones, orden) {
        caja.append(&una_sesion(&sesion, lista, maximo, acciones));
    }
    let suma: f64 = lista.sesiones.iter().filter_map(|sesion| sesion.coste).sum();
    let par = |nombre: &str, coste: f64| {
        fila(8, &[etiqueta(nombre, &["menor"]).upcast_ref(), etiqueta(&en_dolares(coste), &["cifras", "suma"]).upcast_ref()])
    };
    let total = fila(24, &[muelle().upcast_ref(), par(&t("Coste de estas sesiones"), suma).upcast_ref()]);
    if let Some(acumulado) = &lista.acumulado {
        let suyo = par(&t("Coste acumulado"), acumulado.coste);
        suyo.set_tooltip_text(Some(&t("Del libro de coste de ManAgents: no se pierde al borrar sesiones")));
        total.append(&suyo);
    }
    total.add_css_class("total");
    caja.append(&total);
}

fn una_sesion(sesion: &Sesion, lista: &Lista, maximo: f64, acciones: &Acciones) -> gtk::Widget {
    let abierta = lista.abiertas.contains(&sesion.id);
    let pesada = sesion.contexto.is_some_and(|n| n >= lista.aviso);
    let datos = fila(14, &[]);
    if !sesion.rama.is_empty() {
        let rama = recortada(&sesion.rama, &["menor"]);
        rama.set_max_width_chars(22);
        datos.append(&fila(5, &[icono(trazos::RAMA, 13).upcast_ref(), rama.upcast_ref()]));
    }
    datos.append(&etiqueta(&cuando(&sesion.fecha), &["menor", "cifras"]));
    let textos = columna(1, &[recortada(&sesion.titulo, &["titulo-de-sesion"]).upcast_ref(), datos.upcast_ref()]);
    textos.set_hexpand(true);

    let tokens =
        etiqueta(&sesion.contexto.map_or("—".into(), en_miles), &["cifras", if pesada { "coral" } else { "secundario" }]);
    tokens.set_width_chars(5);
    tokens.set_xalign(1.0);
    let barra = medidor(sesion.contexto.unwrap_or(0) as f64 / maximo, lista.aviso as f64 / maximo, pesada);
    let contexto = fila(8, &[barra.upcast_ref(), tokens.upcast_ref()]);
    let tokens = sesion.contexto.unwrap_or(0);
    contexto.set_tooltip_text(Some(&if pesada {
        t("Pasa del umbral: sale más barato abrir una nueva.")
    } else {
        t_con("{n} tokens de contexto", &[("n", &cifra(tokens))])
    }));
    let coste = etiqueta(&sesion.coste.map_or("—".into(), en_dolares), &["cifras", "secundario"]);
    coste.set_width_chars(8);
    coste.set_xalign(1.0);

    let (suyas, id) = (acciones.clone(), sesion.id.clone());
    let ir = move || suyas(Accion::Reanudar(id.clone()));
    let volver = if abierta {
        boton(None, &t("Volver"), &["discreto", "de-fila", "abierta"], ir)
    } else {
        boton(None, &t("Reanudar"), &["discreto", "de-fila"], ir)
    };
    let suyas = acciones.clone();
    let fuera = boton_de_icono(trazos::FUERA, &t("Reanudar en Konsole"), move || suyas(Accion::Pendiente));
    let hecha = fila(
        14,
        &[
            textos.upcast_ref(),
            contexto.upcast_ref(),
            coste.upcast_ref(),
            fila(2, &[volver.upcast_ref(), fuera.upcast_ref()]).upcast_ref(),
        ],
    );
    hecha.add_css_class("sesion");
    hecha.upcast()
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
        };
        let sesiones = [
            una("a", "2026-12-01", None, Some(0.0)),
            una("b", "2026-12-03", Some(10), None),
            una("c", "2026-12-02", Some(90), Some(5.0)),
        ];
        let en = |orden| ordenar(&sesiones, orden).into_iter().map(|s| s.id).collect::<String>();
        assert_eq!([en(Orden::Recientes), en(Orden::Contexto), en(Orden::Coste)], ["bca", "cba", "cab"]);
    }
}
