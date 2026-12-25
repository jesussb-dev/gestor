//! La columna de la derecha en un proyecto: sus tareas, su bitácora y su ficha.

use gtk::prelude::*;

use crate::datos::{Detalle, Tarea};
use crate::idioma::{self, t, t_con};
use crate::md::{self, Bloque};
use crate::piezas::{
    bajado, boton, color, columna, con_alfa, con_pastillas, cuenta, etiqueta, fila, icono, parrafo, pintar_redondo, raya_dorada,
    rombo, trazos, Lienzo, Renglones, NIEBLA, ORO, TINTA_3, VERDE,
};
use crate::ventana::{Accion, Acciones};

/// El texto de una tarea sin las etiquetas que se enseñan aparte.
pub fn sin_etiquetas(texto: &str) -> String {
    let palabras = texto.split(' ').filter(|palabra| !matches!(*palabra, "#auto" | "#revisar"));
    palabras.collect::<Vec<_>>().join(" ").trim().into()
}

/// Lo que separa un grupo del siguiente.
fn titulo_de_grupo(texto: &str, cuantas: usize) -> gtk::Box {
    let titulo = parrafo(&gtk::glib::markup_escape_text(texto), &["grupo"]);
    let hecho =
        fila(9, &[rombo(6.4).upcast_ref(), titulo.upcast_ref(), cuenta(cuantas).upcast_ref(), raya_dorada().upcast_ref()]);
    hecho.add_css_class("titulo-de-grupo");
    hecho
}

fn vacio(texto: &str) -> gtk::Widget {
    parrafo(&gtk::glib::markup_escape_text(texto), &["texto", "secundario"]).upcast()
}

fn numero(n: usize) -> gtk::Label {
    let hecho = gtk::Label::builder().label(n.to_string()).css_classes(["turno"]).build();
    hecho.set_valign(gtk::Align::Start);
    hecho
}

fn una_tarea(tarea: &Tarea, turno: Option<usize>, acciones: &Acciones) -> gtk::Widget {
    let texto = sin_etiquetas(&tarea.texto);
    let (cuerpo, donde) = texto.split_once(" → ").map_or((texto.as_str(), None), |(cuerpo, donde)| (cuerpo, Some(donde)));
    let (titulo, detalle) = md::separar_titulo(cuerpo);
    let casilla = gtk::CheckButton::builder().active(tarea.hecha).valign(gtk::Align::Start).css_classes(["casilla"]).build();
    casilla.update_property(&[gtk::accessible::Property::Label(&titulo)]);
    let numero = turno.map_or_else(|| gtk::Label::builder().width_request(21).build(), numero);

    let mut pastillas = Vec::new();
    if tarea.auto {
        pastillas.push(("auto".into(), VERDE));
    }
    if tarea.revisar {
        pastillas.push((t("por revisar"), ORO));
    }
    let partes = columna(4, &[]);
    partes.set_hexpand(true);
    let clases: &[&str] = if tarea.hecha { &["texto", "media", "hecha"] } else { &["texto", "media"] };
    partes.append(&con_pastillas(&md::en_linea(&titulo), clases, &pastillas));
    if !detalle.is_empty() {
        partes.append(&parrafo(&md::en_linea(&detalle), &["texto", "secundario"]));
    }
    if let Some(donde) = donde {
        let carpeta = bajado(2, icono(trazos::CARPETA, 13));
        carpeta.set_valign(gtk::Align::Start);
        let ruta = parrafo(&md::en_linea(donde), &[]);
        ruta.set_hexpand(true);
        let suya = bajado(2, fila(6, &[carpeta.upcast_ref(), ruta.upcast_ref()]));
        suya.add_css_class("menor");
        partes.append(&suya);
    }
    if tarea.auto && !tarea.hecha {
        let acciones = acciones.clone();
        let lanzar = boton(Some(trazos::AGENTE), &t("Lanzar agente"), &["boton", "lanzar"], move || acciones(Accion::Pendiente));
        lanzar.set_halign(gtk::Align::Start);
        lanzar.set_margin_start(4);
        partes.append(&bajado(4, lanzar));
    }
    let hecha = fila(8, &[numero.upcast_ref(), casilla.upcast_ref(), partes.upcast_ref()]);
    hecha.add_css_class("tarea");
    hecha.upcast()
}

pub fn tareas(detalle: &Detalle, acciones: &Acciones) -> gtk::Widget {
    if detalle.tareas.is_empty() {
        return vacio(&t("No hay tareas. Se apuntan en Tareas.md, una línea por tarea."));
    }
    let abiertas: Vec<u32> = detalle.tareas.iter().filter(|tarea| !tarea.hecha).map(|tarea| tarea.linea).collect();
    let hechas = detalle.tareas.len() - abiertas.len();
    let todo = columna(0, &[]);
    if !abiertas.is_empty() {
        let aclaracion = if abiertas.len() > 5 {
            t("Las numeradas entran en el resumen de arranque, en ese orden.")
        } else {
            t("Todas entran en el resumen de arranque, en este orden.")
        };
        let dicho = parrafo(&aclaracion, &["menor"]);
        dicho.set_hexpand(true);
        let uno = numero(1);
        uno.set_valign(gtk::Align::Center);
        let dicho = fila(8, &[uno.upcast_ref(), dicho.upcast_ref()]);
        dicho.add_css_class("aclaracion");
        todo.append(&dicho);
    }
    let mut ambitos: Vec<&str> = Vec::new();
    for tarea in &detalle.tareas {
        if !ambitos.contains(&tarea.ambito.as_str()) {
            ambitos.push(&tarea.ambito);
        }
    }
    for ambito in ambitos {
        let suyas: Vec<&Tarea> = detalle.tareas.iter().filter(|tarea| tarea.ambito == ambito).collect();
        if !ambito.is_empty() {
            todo.append(&titulo_de_grupo(ambito, suyas.len()));
        }
        for (i, tarea) in suyas.into_iter().enumerate() {
            let turno = abiertas.iter().take(5).position(|linea| *linea == tarea.linea).map(|n| n + 1);
            let una = una_tarea(tarea, turno, acciones);
            if i > 0 {
                una.add_css_class("con-raya");
            }
            todo.append(&una);
        }
    }
    let pie = Renglones::nuevos(8, 8);
    pie.add_css_class("pie");
    let boton_del_pie = |trazo, texto: &str| {
        let acciones = acciones.clone();
        boton(Some(trazo), texto, &["boton"], move || acciones(Accion::Pendiente))
    };
    if hechas == 1 {
        pie.append(&boton_del_pie(trazos::HECHO, &t("Archivar la tarea hecha")));
    } else if hechas > 1 {
        pie.append(&boton_del_pie(trazos::HECHO, &t_con("Archivar las {hechas} tareas hechas", &[("hechas", &hechas)])));
    }
    if detalle.archivadas > 0 {
        let ver = boton_del_pie(trazos::DOCUMENTO, &t("Archivadas"));
        ver.child().and_downcast::<gtk::Box>().unwrap().append(&cuenta(detalle.archivadas));
        pie.append(&ver);
    }
    todo.append(&pie);
    todo.upcast()
}

/// Cada campo conocido de la bitácora, con su icono y su tono. Vale en cualquiera de los idiomas de ManAgents.
fn aspecto_de_campo(nombre: &str) -> (&'static [&'static str], &'static str) {
    let conocidos = idioma::actual().campos_de_bitacora;
    let clave = conocidos.iter().find(|(_, nombres)| {
        // «Comprobado con datos reales» cuenta como «Comprobado».
        nombres.iter().any(|uno| {
            nombre.to_lowercase() == uno.to_lowercase() || nombre.to_lowercase().starts_with(&format!("{} ", uno.to_lowercase()))
        })
    });
    match clave.map(|(campo, _)| campo.as_str()) {
        Some("Hecho" | "Comprobado") => (trazos::HECHO, "verde"),
        Some("Pendiente") => (trazos::RELOJ, "oro"),
        Some("Seguir por") => (trazos::FLECHA, "enlace"),
        Some("Rama y commit") => (trazos::RAMA, "apagado"),
        Some("Motivo" | "Pregunta") => (trazos::BRUJULA, "violeta"),
        _ => (trazos::PUNTO, "apagado"),
    }
}

/// La línea del tiempo a la izquierda de una entrada: la última brilla y la primera de todas la acaba.
fn hilo(ultima: bool) -> Lienzo {
    let hecho = Lienzo::nuevo(11, 11, move |_, foto, _, alto| {
        pintar_redondo(foto, 5.0, 0.0, 1.0, alto, &con_alfa(&color(NIEBLA), 0.25));
        if ultima {
            for (radio, alfa) in [(9.0, 0.10), (7.0, 0.18)] {
                pintar_redondo(foto, 5.5 - radio, 10.5 - radio, 2.0 * radio, 2.0 * radio, &con_alfa(&color(ORO), alfa));
            }
        }
        pintar_redondo(foto, 0.75, 5.75, 9.5, 9.5, &color(if ultima { ORO } else { TINTA_3 }));
    });
    hecho.set_vexpand(true);
    hecho
}

pub fn bitacora(detalle: &Detalle) -> gtk::Widget {
    if detalle.bitacora.is_empty() {
        return vacio(&t("Todavía no hay entradas. Escribe /bitacora al cerrar una sesión y aparecerá aquí."));
    }
    let todo = columna(0, &[]);
    for (i, entrada) in detalle.bitacora.iter().enumerate() {
        let (fecha, titulo) = entrada.titulo.split_once(" · ").unwrap_or(("", &entrada.titulo));
        let cuerpo = columna(0, &[]);
        cuerpo.set_hexpand(true);
        if !fecha.is_empty() {
            cuerpo.append(&etiqueta(fecha, &["menor", "cifras"]));
        }
        cuerpo.append(&parrafo(&md::en_linea(titulo), &["texto", "negrita"]));
        match md::elementos_de_lista(&entrada.cuerpo) {
            Some(elementos) => elementos.iter().for_each(|elemento| {
                let campo = elemento
                    .split_once(": ")
                    .filter(|(nombre, _)| (2..=40).contains(&nombre.chars().count()) && !nombre.contains(['`', '*']));
                let suyo = match campo {
                    Some((nombre, valor)) => {
                        let (trazo, tono) = aspecto_de_campo(nombre);
                        let marca = bajado(2, icono(trazo, 15));
                        marca.set_valign(gtk::Align::Start);
                        marca.add_css_class(tono);
                        let textos = columna(
                            0,
                            &[
                                etiqueta(nombre, &["chico", "negrita", tono]).upcast_ref(),
                                parrafo(&md::en_linea(valor), &["mediano", "secundario"]).upcast_ref(),
                            ],
                        );
                        textos.set_hexpand(true);
                        fila(12, &[marca.upcast_ref(), textos.upcast_ref()])
                    }
                    None => {
                        let suelto = parrafo(&md::en_linea(elemento), &["mediano", "secundario"]);
                        suelto.set_margin_start(27);
                        fila(0, &[suelto.upcast_ref()])
                    }
                };
                cuerpo.append(&bajado(11, suyo));
            }),
            None => cuerpo.append(&bajado(8, markdown(&entrada.cuerpo, false))),
        }
        if i + 1 < detalle.bitacora.len() {
            cuerpo.set_margin_bottom(26);
        }
        todo.append(&fila(14, &[hilo(i == 0).upcast_ref(), cuerpo.upcast_ref()]));
    }
    todo.upcast()
}

pub fn ficha(detalle: &Detalle) -> gtk::Widget {
    if !detalle.tiene_ficha {
        return vacio(&t("Carpeta sin ficha en la bóveda"));
    }
    let todo = columna(12, &[]);
    if let Some(fecha) = &detalle.actualizada {
        todo.append(&etiqueta(&t_con("Actualizada el {actualizada}", &[("actualizada", fecha)]), &["menor"]));
    }
    todo.append(&markdown(&detalle.ficha, true));
    todo.upcast()
}

/// Un texto en Markdown. Con `sin_titulo` se salta el primero, que ya está puesto encima.
pub fn markdown(texto: &str, sin_titulo: bool) -> gtk::Widget {
    let todo = columna(10, &[]);
    for (i, bloque) in md::bloques(texto).into_iter().enumerate() {
        match bloque {
            Bloque::Titulo(1, _) if sin_titulo && i == 0 => {}
            Bloque::Titulo(nivel, titulo) => {
                let titulo = parrafo(&md::en_linea(&titulo), &[if nivel <= 2 { "h3" } else { "h4" }]);
                titulo.set_hexpand(true);
                let entero = fila(10, &[]);
                if nivel <= 2 {
                    entero.append(&rombo(7.2));
                }
                entero.append(&titulo);
                // El primero va arriba del todo; los demás se separan de lo que acaba.
                let primero = todo.first_child().is_none();
                todo.append(&bajado(
                    if primero {
                        0
                    } else if nivel <= 2 {
                        16
                    } else {
                        8
                    },
                    entero,
                ))
            }
            Bloque::Parrafo(texto) => todo.append(&parrafo(&md::en_linea(&texto), &["texto", "secundario"])),
            Bloque::Codigo(codigo) => {
                let letra = etiqueta(&codigo, &["codigo"]);
                letra.set_selectable(true);
                let desplaza = gtk::ScrolledWindow::builder()
                    .child(&letra)
                    .vscrollbar_policy(gtk::PolicyType::Never)
                    .css_classes(["bloque-de-codigo"])
                    .build();
                todo.append(&desplaza);
            }
            Bloque::Lista(numerada, elementos) => {
                let lista = columna(6, &[]);
                for (n, (nivel, elemento)) in elementos.iter().enumerate() {
                    let marca: gtk::Widget = if numerada {
                        etiqueta(&format!("{}.", n + 1), &["texto", "apagado", "cifras"]).upcast()
                    } else {
                        let punto = Lienzo::nuevo(9, 24, |_, foto, _, alto| {
                            pintar_redondo(foto, 2.0, alto / 2.0 - 2.5, 5.0, 5.0, &color(TINTA_3))
                        });
                        punto.upcast()
                    };
                    marca.set_valign(gtk::Align::Start);
                    let contenido = parrafo(&md::en_linea(elemento), &["texto", "secundario"]);
                    contenido.set_hexpand(true);
                    let entera = fila(8, &[&marca, contenido.upcast_ref()]);
                    entera.set_margin_start(16 * *nivel as i32);
                    lista.append(&entera);
                }
                todo.append(&lista);
            }
            Bloque::Tabla { cabecera, filas } => {
                let rejilla = gtk::Grid::builder().css_classes(["tabla"]).build();
                let ancho = cabecera.len().max(1);
                for (y, celdas) in std::iter::once(&cabecera).filter(|c| !c.is_empty()).chain(&filas).enumerate() {
                    let de_cabecera = y == 0 && !cabecera.is_empty();
                    for (x, celda) in celdas.iter().enumerate() {
                        let puesta =
                            parrafo(&md::en_linea(celda), &["texto", if de_cabecera { "negrita" } else { "secundario" }]);
                        puesta.set_yalign(0.0);
                        puesta.set_hexpand(x + 1 == ancho);
                        rejilla.attach(&puesta, x as i32, y as i32, 1, 1);
                    }
                }
                todo.append(&rejilla);
            }
        }
    }
    todo.upcast()
}

#[cfg(test)]
mod pruebas {
    use super::*;

    #[test]
    fn las_etiquetas_de_una_tarea_se_quitan_y_las_demas_no() {
        assert_eq!(sin_etiquetas("Probar esto #auto"), "Probar esto");
        assert_eq!(sin_etiquetas("#revisar Mirar la PR #auto-1 → `x`"), "Mirar la PR #auto-1 → `x`");
    }
}
