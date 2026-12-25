//! La columna de la derecha en un proyecto: sus tareas, su bitácora y su ficha.

use gtk::prelude::*;

use crate::datos::{Detalle, Tarea};
use crate::idioma::{self, t, t_con};
use crate::md::{self, Bloque};
use crate::piezas::{boton, columna, etiqueta, fila, icono, luz, parrafo, trazos, Lienzo, ORO, TINTA_3};
use crate::ventana::{Accion, Acciones};

/// El texto de una tarea sin las etiquetas que se enseñan aparte.
fn sin_etiquetas(texto: &str) -> String {
    let palabras = texto.split(' ').filter(|palabra| !matches!(*palabra, "#auto" | "#revisar"));
    palabras.collect::<Vec<_>>().join(" ").trim().into()
}

/// Lo que separa un grupo del siguiente.
fn titulo_de_grupo(texto: &str, cuantas: usize) -> gtk::Box {
    let hecho = fila(8, &[etiqueta(texto, &["grupo"]).upcast_ref(), etiqueta(&cuantas.to_string(), &["cuenta"]).upcast_ref()]);
    hecho.add_css_class("titulo-de-grupo");
    hecho
}

fn vacio(texto: &str) -> gtk::Widget {
    parrafo(&gtk::glib::markup_escape_text(texto), &["vacio"]).upcast()
}

fn una_tarea(tarea: &Tarea, turno: Option<usize>, acciones: &Acciones) -> gtk::Widget {
    let texto = sin_etiquetas(&tarea.texto);
    let (cuerpo, donde) = texto.split_once(" → ").map_or((texto.as_str(), None), |(cuerpo, donde)| (cuerpo, Some(donde)));
    let (titulo, detalle) = md::separar_titulo(cuerpo);
    let casilla = gtk::CheckButton::builder().active(tarea.hecha).valign(gtk::Align::Start).build();
    casilla.update_property(&[gtk::accessible::Property::Label(&titulo)]);
    let numero = etiqueta(&turno.map(|n| n.to_string()).unwrap_or_default(), &["turno"]);
    numero.set_valign(gtk::Align::Start);
    numero.set_width_chars(2);
    numero.set_xalign(1.0);

    let partes = columna(5, &[]);
    partes.set_hexpand(true);
    partes.append(&parrafo(&md::en_linea(&titulo), &[if tarea.hecha { "hecha" } else { "titulo-de-tarea" }]));
    if !detalle.is_empty() {
        partes.append(&parrafo(&md::en_linea(&detalle), &["secundario"]));
    }
    if let Some(donde) = donde {
        let carpeta = icono(trazos::CARPETA, 14);
        carpeta.set_valign(gtk::Align::Start);
        carpeta.set_margin_top(3);
        let ruta = parrafo(&md::en_linea(donde), &["menor"]);
        ruta.set_hexpand(true);
        partes.append(&fila(7, &[carpeta.upcast_ref(), ruta.upcast_ref()]));
    }
    if tarea.auto && !tarea.hecha {
        let acciones = acciones.clone();
        let lanzar = boton(Some(trazos::AGENTE), &t("Lanzar agente"), &["discreto"], move || acciones(Accion::Pendiente));
        lanzar.set_halign(gtk::Align::Start);
        partes.append(&lanzar);
    }
    if tarea.revisar {
        let marca = etiqueta(&t("por revisar"), &["marca-oro"]);
        marca.set_halign(gtk::Align::Start);
        partes.append(&marca);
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
        todo.append(&parrafo(&aclaracion, &["menor", "aclaracion"]));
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
        for tarea in suyas {
            let turno = abiertas.iter().take(5).position(|linea| *linea == tarea.linea).map(|n| n + 1);
            todo.append(&una_tarea(tarea, turno, acciones));
        }
    }
    let pie = fila(8, &[]);
    pie.add_css_class("pie");
    let boton_del_pie = |texto: &str| {
        let acciones = acciones.clone();
        boton(None, texto, &["discreto"], move || acciones(Accion::Pendiente))
    };
    if hechas == 1 {
        pie.append(&boton_del_pie(&t("Archivar la tarea hecha")));
    } else if hechas > 1 {
        pie.append(&boton_del_pie(&t_con("Archivar las {hechas} tareas hechas", &[("hechas", &hechas)])));
    }
    if detalle.archivadas > 0 {
        pie.append(&boton_del_pie(&format!("{} {}", t("Archivadas"), detalle.archivadas)));
    }
    todo.append(&pie);
    todo.upcast()
}

/// Cada campo conocido de la bitácora, con su tono. Vale en cualquiera de los idiomas de ManAgents.
fn aspecto_de_campo(nombre: &str) -> &'static str {
    let conocidos = idioma::actual().campos_de_bitacora;
    let clave = conocidos.iter().find(|(_, nombres)| {
        // «Comprobado con datos reales» cuenta como «Comprobado».
        nombres.iter().any(|uno| {
            nombre.to_lowercase() == uno.to_lowercase() || nombre.to_lowercase().starts_with(&format!("{} ", uno.to_lowercase()))
        })
    });
    match clave.map(|(campo, _)| campo.as_str()) {
        Some("Hecho" | "Comprobado") => "verde",
        Some("Pendiente") => "oro",
        Some("Seguir por") => "enlace",
        Some("Motivo" | "Pregunta") => "violeta",
        _ => "menor",
    }
}

pub fn bitacora(detalle: &Detalle) -> gtk::Widget {
    if detalle.bitacora.is_empty() {
        return vacio(&t("Todavía no hay entradas. Escribe /bitacora al cerrar una sesión y aparecerá aquí."));
    }
    let todo = columna(0, &[]);
    for (i, entrada) in detalle.bitacora.iter().enumerate() {
        let (fecha, titulo) = entrada.titulo.split_once(" · ").unwrap_or(("", &entrada.titulo));
        let cuerpo = columna(10, &[]);
        cuerpo.set_hexpand(true);
        if !fecha.is_empty() {
            cuerpo.append(&etiqueta(fecha, &["menor", "cifras"]));
        }
        cuerpo.append(&parrafo(&md::en_linea(titulo), &["titulo-de-entrada"]));
        match md::elementos_de_lista(&entrada.cuerpo) {
            Some(elementos) => elementos.iter().for_each(|elemento| {
                let campo = elemento
                    .split_once(": ")
                    .filter(|(nombre, _)| (2..=40).contains(&nombre.chars().count()) && !nombre.contains(['`', '*']));
                match campo {
                    Some((nombre, valor)) => cuerpo.append(&columna(
                        2,
                        &[
                            etiqueta(nombre, &["campo", aspecto_de_campo(nombre)]).upcast_ref(),
                            parrafo(&md::en_linea(valor), &["secundario"]).upcast_ref(),
                        ],
                    )),
                    None => cuerpo.append(&parrafo(&md::en_linea(elemento), &["secundario"])),
                }
            }),
            None => cuerpo.append(&markdown(&entrada.cuerpo, false)),
        }
        let punto = luz(if i == 0 { ORO } else { TINTA_3 }, i == 0);
        punto.set_valign(gtk::Align::Start);
        let entera = fila(10, &[punto.upcast_ref(), cuerpo.upcast_ref()]);
        entera.add_css_class("entrada");
        todo.append(&entera);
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
                todo.append(&parrafo(&md::en_linea(&titulo), &[if nivel <= 2 { "h3" } else { "h4" }]))
            }
            Bloque::Parrafo(texto) => todo.append(&parrafo(&md::en_linea(&texto), &["secundario"])),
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
                        etiqueta(&format!("{}.", n + 1), &["menor", "cifras"]).upcast()
                    } else {
                        let punto = Lienzo::nuevo(10, 28, |_, foto, _, alto| {
                            crate::piezas::pintar_redondo(foto, 2.0, alto / 2.0 - 2.5, 5.0, 5.0, &crate::piezas::color(TINTA_3))
                        });
                        punto.upcast()
                    };
                    marca.set_valign(gtk::Align::Start);
                    let contenido = parrafo(&md::en_linea(elemento), &["secundario"]);
                    contenido.set_hexpand(true);
                    let entera = fila(8, &[&marca, contenido.upcast_ref()]);
                    entera.set_margin_start(16 * *nivel as i32);
                    lista.append(&entera);
                }
                todo.append(&lista);
            }
            Bloque::Tabla { cabecera, filas } => {
                let rejilla = gtk::Grid::builder().column_spacing(16).row_spacing(8).css_classes(["tabla"]).build();
                let ancho = cabecera.len().max(1);
                for (y, celdas) in std::iter::once(&cabecera).filter(|c| !c.is_empty()).chain(&filas).enumerate() {
                    let de_cabecera = y == 0 && !cabecera.is_empty();
                    for (x, celda) in celdas.iter().enumerate() {
                        let puesta = parrafo(&md::en_linea(celda), &[if de_cabecera { "campo" } else { "secundario" }]);
                        puesta.set_valign(gtk::Align::Start);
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
