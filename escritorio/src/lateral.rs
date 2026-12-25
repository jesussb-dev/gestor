//! La lista de la izquierda: los proyectos y, colgando de cada uno, sus sesiones abiertas.

use gtk::prelude::*;

use crate::datos::{Proyecto, Terminal, Vivo};
use crate::escena::color_de_proyecto;
use crate::idioma::{en_miles, t, t_con};
use crate::piezas::{
    boton_de_icono, color, con_alfa, etiqueta, fila, luz, pintar_redondo, recortada, trazos, Lienzo, CORAL, NIEBLA, ORO, VERDE,
};
use crate::ventana::{Accion, Acciones, Vista};

/// Cuánto contexto lleva una sesión, como una columna que se llena; la raya es el umbral.
fn deposito(vivo: Option<&Vivo>, viva: bool) -> Lienzo {
    let (contexto, aviso) = vivo.map_or((0, 150_000), |v| (v.contexto.unwrap_or(0), v.aviso));
    let lleno = contexto as f32 / (aviso as f32 / 0.75);
    let tono = color(if contexto >= aviso { CORAL } else { VERDE });
    let hecho = Lienzo::nuevo(6, 26, move |_, foto, ancho, alto| {
        pintar_redondo(foto, 0.0, 0.0, ancho, alto, &con_alfa(&color(NIEBLA), 0.18));
        let mide = (alto * lleno.min(1.0)).max(if viva { ancho } else { 0.0 });
        pintar_redondo(foto, 0.0, alto - mide, ancho, mide, &con_alfa(&tono, if viva { 1.0 } else { 0.4 }));
        pintar_redondo(foto, 0.0, alto * 0.25 - 1.0, ancho, 2.0, &color(ORO));
    });
    hecho.set_valign(gtk::Align::Center);
    hecho
}

fn de_proyecto(proyecto: &Proyecto, elegido: bool, acciones: &Acciones) -> gtk::Widget {
    let nombre = recortada(&proyecto.nombre, &["nombre"]);
    nombre.set_hexpand(true);
    nombre.set_tooltip_text(Some(if proyecto.resumen.is_empty() { &proyecto.nombre } else { &proyecto.resumen }));
    let cuenta = match proyecto {
        p if !p.existe => etiqueta(&t("sin carpeta"), &["menor", "coral"]),
        p if !p.tiene_ficha => etiqueta(&t("sin ficha"), &["menor"]),
        p => etiqueta(&p.tareas_abiertas.to_string(), &["cuenta"]),
    };
    let dentro =
        fila(8, &[luz(color_de_proyecto(&proyecto.nombre), elegido).upcast_ref(), nombre.upcast_ref(), cuenta.upcast_ref()]);
    let hecho = gtk::Button::builder().child(&dentro).css_classes(["flat", "proyecto"]).build();
    if elegido {
        hecho.add_css_class("elegido");
    }
    let (acciones, nombre) = (acciones.clone(), proyecto.nombre.clone());
    hecho.connect_clicked(move |_| acciones(Accion::VerProyecto(nombre.clone())));
    hecho.upcast()
}

fn de_sesion(terminal: &Terminal, vivo: Option<&Vivo>, elegida: bool, acciones: &Acciones) -> gtk::Widget {
    let que_hace = match vivo {
        _ if !terminal.viva => t("terminada"),
        Some(v) if v.trabajando => t("trabajando"),
        _ => t("esperándote"),
    };
    let tokens = vivo.and_then(|v| v.contexto).map(en_miles);
    let pie = tokens.map_or(que_hace.clone(), |tokens| format!("{que_hace}, {tokens}"));
    let trabaja = terminal.viva && vivo.is_some_and(|v| v.trabajando);
    let textos = crate::piezas::columna(
        0,
        &[
            recortada(&terminal.titulo, &["titulo-de-sesion"]).upcast_ref(),
            recortada(&pie, &["menor", if trabaja { "verde" } else { "" }]).upcast_ref(),
        ],
    );
    textos.set_hexpand(true);
    let dentro = fila(10, &[deposito(vivo, terminal.viva).upcast_ref(), textos.upcast_ref()]);
    let ir = gtk::Button::builder().child(&dentro).css_classes(["flat", "sesion-abierta"]).hexpand(true).build();
    let (suyas, id) = (acciones.clone(), terminal.id.clone());
    ir.connect_clicked(move |_| suyas(Accion::VerTerminal(id.clone())));

    let (suyas, id) = (acciones.clone(), terminal.id.clone());
    let cerrar = boton_de_icono(trazos::ASPA, &t_con("Cerrar {titulo}", &[("titulo", &terminal.titulo)]), move || {
        suyas(Accion::Cerrar(id.clone()))
    });
    let hecha = fila(0, &[ir.upcast_ref(), cerrar.upcast_ref()]);
    hecha.add_css_class("fila-de-sesion");
    if elegida {
        hecha.add_css_class("elegido");
    }
    hecha.upcast()
}

pub fn lista<'a>(
    proyectos: &[Proyecto],
    terminales: impl Iterator<Item = (&'a Terminal, Option<&'a Vivo>)>,
    vista: &Vista,
    acciones: &Acciones,
) -> gtk::Widget {
    let abiertas: Vec<_> = terminales.collect();
    let todo = crate::piezas::columna(2, &[]);
    todo.add_css_class("lateral");
    for proyecto in proyectos {
        todo.append(&de_proyecto(proyecto, *vista == Vista::Proyecto(proyecto.nombre.clone()), acciones));
        for (terminal, vivo) in abiertas.iter().filter(|(terminal, _)| terminal.proyecto == proyecto.nombre) {
            todo.append(&de_sesion(terminal, *vivo, *vista == Vista::Terminal(terminal.id.clone()), acciones));
        }
    }
    todo.upcast()
}
