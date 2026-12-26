//! La columna de la derecha en un proyecto: sus tareas, su bitácora y su ficha.

use std::cell::RefCell;
use std::collections::HashMap;
use std::rc::Rc;

use gtk::prelude::*;

use crate::agentes::{boton_de_lanzar, Marcha};
use crate::cabecera::nombre_de_herramienta;
use crate::datos::{Archivada, Detalle, Sesion, Tarea};
use crate::dialogo::copiar;
use crate::escena::color_de_proyecto;
use crate::idioma::{self, coincide, en_miles, plano, t, t_con};
use crate::md::{self, Bloque};
use crate::piezas::{
    bajado, boton, color, columna, con_alfa, con_pastillas, cuenta, etiqueta, fila, icono, luz, parrafo, pintar_redondo,
    raya_dorada, recortada, rombo, trazos, Lienzo, Renglones, NIEBLA, ORO, TINTA_3, VERDE,
};
use crate::sesiones::{botones_de_reanudar, texto_de};
use crate::tiempo::cuando;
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
    let hecho = parrafo(&gtk::glib::markup_escape_text(texto), &["texto", "secundario"]);
    hecho.set_valign(gtk::Align::Start);
    hecho.upcast()
}

fn numero(n: usize) -> gtk::Label {
    let hecho = gtk::Label::builder().label(n.to_string()).css_classes(["turno"]).build();
    hecho.set_valign(gtk::Align::Start);
    hecho
}

/// Una tarea: su título con sus pastillas, el detalle que lo acompaña y dónde está lo suyo en el repo. Y el título suelto.
fn partes_de_tarea(texto: &str, hecha: bool, pastillas: &[(String, &'static str)]) -> (gtk::Box, String) {
    let texto = sin_etiquetas(texto);
    let (cuerpo, donde) = texto.split_once(" → ").map_or((texto.as_str(), None), |(cuerpo, donde)| (cuerpo, Some(donde)));
    let (titulo, detalle) = md::separar_titulo(cuerpo);
    let partes = columna(4, &[]);
    partes.set_hexpand(true);
    let clases: &[&str] = if hecha { &["texto", "media", "hecha"] } else { &["texto", "media"] };
    partes.append(&con_pastillas(&md::en_linea(&titulo), clases, pastillas));
    if !detalle.is_empty() {
        partes.append(&parrafo(&md::en_linea(&detalle), &["texto", if hecha { "hecha" } else { "secundario" }]));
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
    (partes, titulo)
}

type LaMarcha = Rc<RefCell<Marcha>>;

fn una_tarea(proyecto: &str, tarea: &Tarea, turno: Option<usize>, marcha: &LaMarcha, acciones: &Acciones) -> gtk::Widget {
    let numero = turno.map_or_else(|| gtk::Label::builder().width_request(21).build(), numero);
    let mut pastillas = Vec::new();
    if tarea.auto {
        pastillas.push(("auto".into(), VERDE));
    }
    if tarea.revisar {
        pastillas.push((t("por revisar"), ORO));
    }
    let (partes, titulo) = partes_de_tarea(&tarea.texto, tarea.hecha, &pastillas);
    let casilla = gtk::CheckButton::builder().active(tarea.hecha).valign(gtk::Align::Start).css_classes(["casilla"]).build();
    casilla.update_property(&[gtk::accessible::Property::Label(&titulo)]);
    casilla.set_widget_name(&format!("tarea-{}", tarea.linea));
    let (suyas, linea, texto) = (acciones.clone(), tarea.linea, tarea.texto.clone());
    casilla.connect_toggled(move |casilla| suyas(Accion::Marcar { linea, texto: texto.clone(), hecha: casilla.is_active() }));
    // Como en la web, vale pulsar en cualquier parte del texto.
    let (pulsar, suya) = (gtk::GestureClick::new(), casilla.downgrade());
    pulsar.connect_released(move |_, _, _, _| {
        if let Some(casilla) = suya.upgrade() {
            casilla.grab_focus();
            casilla.set_active(!casilla.is_active());
        }
    });
    partes.add_controller(pulsar);
    partes.set_cursor_from_name(Some("pointer"));
    // Sus botones van fuera de lo que marca la tarea al pulsarlo.
    let todo = columna(0, &[partes.upcast_ref()]);
    todo.set_hexpand(true);
    if tarea.auto && !tarea.hecha {
        todo.append(&bajado(6, boton_de_lanzar(proyecto, tarea, marcha, acciones)));
    }
    if tarea.revisar && (tarea.informe.is_some() || tarea.borrador.is_some()) {
        let suyas = acciones.clone();
        let ver = boton(Some(trazos::HECHO), &t("Ver el informe"), &["boton"], move || suyas(Accion::LeerInformeDe(linea)));
        ver.set_tooltip_text(Some(&if tarea.informe.is_some() {
            t("El informe conservado de su agente")
        } else {
            t("El informe que dejó el agente al acabar, aún sin conservar")
        }));
        ver.set_widget_name(&format!("informe-de-{linea}"));
        ver.set_halign(gtk::Align::Start);
        todo.append(&bajado(6, ver));
    }
    let hecha = fila(8, &[numero.upcast_ref(), casilla.upcast_ref(), todo.upcast_ref()]);
    hecha.add_css_class("tarea");
    hecha.upcast()
}

/// Todas, o solo las que contienen lo que se busca.
pub fn tareas(detalle: &Detalle, busqueda: &str, marcha: &LaMarcha, acciones: &Acciones) -> gtk::Widget {
    if detalle.tareas.is_empty() {
        let nada = vacio(&t("No hay tareas. Se apuntan en Tareas.md, una línea por tarea."));
        if detalle.archivadas == 0 {
            return nada;
        }
        return columna(0, &[&nada, pie_de_tareas(0, detalle.archivadas, acciones).upcast_ref()]).upcast();
    }
    let visibles: Vec<&Tarea> =
        detalle.tareas.iter().filter(|tarea| coincide(&format!("{} {}", tarea.texto, tarea.ambito), busqueda)).collect();
    if visibles.is_empty() {
        return vacio(&t_con("Ninguna tarea contiene «{busqueda}».", &[("busqueda", &busqueda)]));
    }
    let abiertas: Vec<u32> = detalle.tareas.iter().filter(|tarea| !tarea.hecha).map(|tarea| tarea.linea).collect();
    let hechas = detalle.tareas.len() - abiertas.len();
    let todo = columna(0, &[]);
    if !abiertas.is_empty() && busqueda.is_empty() {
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
    for tarea in &visibles {
        if !ambitos.contains(&tarea.ambito.as_str()) {
            ambitos.push(&tarea.ambito);
        }
    }
    for ambito in ambitos {
        let suyas: Vec<&Tarea> = visibles.iter().copied().filter(|tarea| tarea.ambito == ambito).collect();
        if !ambito.is_empty() {
            todo.append(&titulo_de_grupo(ambito, suyas.len()));
        }
        for (i, tarea) in suyas.into_iter().enumerate() {
            let turno = abiertas.iter().take(5).position(|linea| *linea == tarea.linea).map(|n| n + 1);
            let una = una_tarea(&detalle.nombre, tarea, turno, marcha, acciones);
            if i > 0 {
                una.add_css_class("con-raya");
            }
            todo.append(&una);
        }
    }
    if hechas > 0 || detalle.archivadas > 0 {
        todo.append(&pie_de_tareas(hechas, detalle.archivadas, acciones));
    }
    todo.upcast()
}

/// Archivar las hechas y volver a ver las ya archivadas, que si no desaparecerían del panel.
fn pie_de_tareas(hechas: usize, archivadas: u32, acciones: &Acciones) -> Renglones {
    let pie = Renglones::nuevos(8, 8);
    pie.add_css_class("pie");
    let boton_del_pie = |trazo, texto: &str, nombre: &str, accion: Accion| {
        let acciones = acciones.clone();
        let hecho = boton(Some(trazo), texto, &["boton"], move || acciones(accion.clone()));
        hecho.set_widget_name(nombre);
        hecho
    };
    if hechas > 0 {
        let texto = match hechas {
            1 => t("Archivar la tarea hecha"),
            _ => t_con("Archivar las {hechas} tareas hechas", &[("hechas", &hechas)]),
        };
        pie.append(&boton_del_pie(trazos::HECHO, &texto, "archivar", Accion::Archivar));
    }
    if archivadas > 0 {
        let ver = boton_del_pie(trazos::DOCUMENTO, &t("Archivadas"), "archivadas", Accion::VerArchivadas);
        ver.set_tooltip_text(Some(&t("Las tareas hechas que ya se archivaron, con su fecha")));
        ver.child().and_downcast::<gtk::Box>().unwrap().append(&cuenta(archivadas));
        pie.append(&ver);
    }
    pie
}

/// Las de cada día juntas, en el orden en que llegan: la más reciente, primero.
fn por_fecha(archivadas: &[Archivada]) -> Vec<(&str, Vec<&Archivada>)> {
    let mut dias: Vec<(&str, Vec<&Archivada>)> = Vec::new();
    for una in archivadas {
        match dias.iter_mut().find(|(fecha, _)| *fecha == una.fecha) {
            Some((_, suyas)) => suyas.push(una),
            None => dias.push((&una.fecha, vec![una])),
        }
    }
    dias
}

pub fn archivadas(todas: &[Archivada]) -> gtk::Widget {
    if todas.is_empty() {
        return vacio(&t("Todavía no hay tareas archivadas."));
    }
    let todo = columna(0, &[]);
    for (fecha, suyas) in por_fecha(todas) {
        todo.append(&titulo_de_grupo(&if fecha.is_empty() { t("Sin fecha") } else { fecha.into() }, suyas.len()));
        for (i, una) in suyas.into_iter().enumerate() {
            let (partes, _) = partes_de_tarea(&una.texto, false, &[]);
            partes.add_css_class("tarea");
            if i > 0 {
                partes.add_css_class("con-raya");
            }
            todo.append(&partes);
        }
    }
    todo.upcast()
}

/// Las tareas al lado de una terminal. Con una búsqueda van debajo las sesiones encontradas: ahí no hay otra lista.
pub fn junto_a_la_terminal(
    detalle: &Detalle,
    busqueda: &str,
    aviso: u64,
    abiertas: &HashMap<String, String>,
    marcha: &LaMarcha,
    acciones: &Acciones,
) -> gtk::Widget {
    let dicho = if busqueda.is_empty() {
        t_con("Tareas de {proyecto}", &[("proyecto", &detalle.nombre)])
    } else {
        t_con("«{busqueda}» en {proyecto}", &[("busqueda", &busqueda), ("proyecto", &detalle.nombre)])
    };
    let astro = luz(6, color_de_proyecto(&detalle.nombre), true);
    let de_quien = fila(8, &[astro.upcast_ref(), recortada(&dicho, &["menor"]).upcast_ref()]);
    de_quien.add_css_class("aclaracion");
    let suyas = if detalle.tiene_ficha {
        tareas(detalle, busqueda, marcha, acciones)
    } else {
        vacio(&t("Esta carpeta no tiene ficha en la bóveda: sus tareas aparecerán aquí cuando la tenga."))
    };
    let todo = columna(0, &[de_quien.upcast_ref(), &bajado(12, suyas)]);
    if !busqueda.is_empty() {
        todo.append(&sesiones_encontradas(&detalle.en_lista(), busqueda, aviso, abiertas, acciones));
    }
    todo.upcast()
}

fn sesiones_encontradas(
    todas: &[Sesion],
    busqueda: &str,
    aviso: u64,
    abiertas: &HashMap<String, String>,
    acciones: &Acciones,
) -> gtk::Widget {
    let halladas: Vec<&Sesion> = todas.iter().filter(|sesion| coincide(&texto_de(sesion), busqueda)).collect();
    let cuantas = cuenta(t_con("{n} de {total}", &[("n", &halladas.len()), ("total", &todas.len())]));
    let titulo = fila(8, &[etiqueta(&t("Sesiones"), &["menor", "negrita"]).upcast_ref(), cuantas.upcast_ref()]);
    let hecha = columna(8, &[titulo.upcast_ref()]);
    hecha.add_css_class("encontradas");
    if halladas.is_empty() {
        hecha.append(&vacio(&t_con("Ninguna sesión contiene «{busqueda}».", &[("busqueda", &busqueda)])));
    }
    for sesion in halladas {
        let datos = fila(
            11,
            &[fila(4, &[icono(trazos::RELOJ, 12).upcast_ref(), etiqueta(&cuando(&sesion.fecha), &[]).upcast_ref()]).upcast_ref()],
        );
        if sesion.herramienta != "claude-code" {
            datos.append(&etiqueta(nombre_de_herramienta(&sesion.herramienta), &["de-herramienta"]));
        }
        if let Some(contexto) = sesion.contexto {
            datos.append(&etiqueta(&en_miles(contexto), if contexto >= aviso { &["cifras", "coral"] } else { &["cifras"] }));
        }
        if !sesion.rama.is_empty() {
            datos.append(&fila(4, &[icono(trazos::RAMA, 12).upcast_ref(), recortada(&sesion.rama, &["mono"]).upcast_ref()]));
        }
        datos.add_css_class("menor");
        let textos = columna(2, &[recortada(&sesion.nombre(), &["texto", "negrita"]).upcast_ref(), datos.upcast_ref()]);
        textos.set_hexpand(true);
        let botones = botones_de_reanudar(sesion, abiertas, acciones);
        botones.set_valign(gtk::Align::Center);
        hecha.append(&fila(8, &[textos.upcast_ref(), botones.upcast_ref()]));
    }
    hecha.upcast()
}

/// Cada campo conocido de la bitácora, con su icono y su tono. Vale en cualquiera de los idiomas de ManAgents.
fn aspecto_de_campo(nombre: &str) -> (&'static [&'static str], &'static str) {
    let conocidos = idioma::actual().campos_de_bitacora;
    let clave = conocidos.iter().find(|(_, nombres)| {
        // «Comprobado con datos reales» cuenta como «Comprobado».
        nombres.iter().any(|uno| plano(nombre) == plano(uno) || plano(nombre).starts_with(&format!("{} ", plano(uno))))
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
            None => cuerpo.append(&bajado(8, markdown(&entrada.cuerpo, false, None))),
        }
        if i + 1 < detalle.bitacora.len() {
            cuerpo.set_margin_bottom(26);
        }
        todo.append(&fila(14, &[hilo(i == 0).upcast_ref(), cuerpo.upcast_ref()]));
    }
    todo.upcast()
}

pub fn ficha(detalle: &Detalle, acciones: &Acciones) -> gtk::Widget {
    if !detalle.tiene_ficha {
        return vacio(&t("Carpeta sin ficha en la bóveda"));
    }
    let todo = columna(12, &[]);
    if let Some(fecha) = &detalle.actualizada {
        todo.append(&etiqueta(&t_con("Actualizada el {actualizada}", &[("actualizada", fecha)]), &["menor"]));
    }
    todo.append(&markdown(&detalle.ficha, true, Some(acciones)));
    todo.upcast()
}

/// Un texto en Markdown. Con `sin_titulo` se salta el primero, que ya está puesto encima; con `acciones`, cada bloque de
/// código lleva su «Copiar».
pub fn markdown(texto: &str, sin_titulo: bool, acciones: Option<&Acciones>) -> gtk::Widget {
    let todo = columna(10, &[]);
    for (i, bloque) in md::bloques(texto).into_iter().enumerate() {
        if !(sin_titulo && i == 0 && matches!(bloque, Bloque::Titulo(1, _))) {
            poner_bloque(&todo, bloque, acciones);
        }
    }
    todo.upcast()
}

pub fn poner_bloque(todo: &gtk::Box, bloque: Bloque, acciones: Option<&Acciones>) {
    match bloque {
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
            let marco = gtk::Overlay::builder().child(&desplaza).css_classes(["con-copiar"]).build();
            if let Some(acciones) = acciones {
                let copiar = copiar(&codigo, acciones);
                copiar.set_halign(gtk::Align::End);
                copiar.set_valign(gtk::Align::Start);
                marco.add_overlay(&copiar);
            }
            todo.append(&marco);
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
                    let puesta = parrafo(&md::en_linea(celda), &["texto", if de_cabecera { "negrita" } else { "secundario" }]);
                    puesta.set_yalign(0.0);
                    puesta.set_hexpand(x + 1 == ancho);
                    rejilla.attach(&puesta, x as i32, y as i32, 1, 1);
                }
            }
            todo.append(&rejilla);
        }
    }
}

#[cfg(test)]
mod pruebas {
    use super::*;

    #[test]
    fn las_etiquetas_de_una_tarea_se_quitan_y_las_demas_no() {
        assert_eq!(sin_etiquetas("Probar esto #auto"), "Probar esto");
        assert_eq!(sin_etiquetas("#revisar Mirar la PR #auto-1 → `x`"), "Mirar la PR #auto-1 → `x`");
    }

    #[test]
    fn las_archivadas_se_juntan_por_dia_en_el_orden_en_que_llegan() {
        let una = |fecha: &str, texto: &str| Archivada { fecha: fecha.into(), texto: texto.into() };
        let todas = [una("2026-12-02", "a"), una("2026-12-01", "b"), una("", "c"), una("2026-12-02", "d")];
        let dias =
            por_fecha(&todas).into_iter().map(|(dia, suyas)| (dia, suyas.iter().map(|una| &*una.texto).collect::<String>()));
        assert_eq!(dias.collect::<Vec<_>>(), [("2026-12-02", "ad".into()), ("2026-12-01", "b".into()), ("", "c".into())]);
    }
}
