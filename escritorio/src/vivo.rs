//! «En vivo»: la órbita de una sesión (aro = contexto, lunas = archivos, rombos = skills) y, debajo, lo mismo en lista.

use gtk::prelude::*;
use gtk::{cairo, graphene, pango};

use crate::datos::{Archivo, Skill, Vivo};
use crate::idioma::{en_miles, t, t_con};
use crate::piezas::{
    color, columna, etiqueta, fila, luz, muelle, recortada, Lienzo, CORAL, ENLACE, NIEBLA, ORO, TINTA, TINTA_2, VIOLETA,
};
use crate::tiempo::hace;

const LUNAS: usize = 12;
const ROMBOS: usize = 6;
/// Sitios de cada órbita, en grados: 0 a la derecha, 90 hacia quien mira. Los editados van delante y los leídos detrás.
const DELANTE: [f64; 12] = [40.0, 100.0, 150.0, 70.0, 125.0, 15.0, 55.0, 85.0, 112.0, 138.0, 165.0, 27.0];
const DETRAS: [f64; 12] = [260.0, 215.0, 310.0, 237.0, 285.0, 335.0, 200.0, 248.0, 272.0, 298.0, 322.0, 226.0];
const DE_SKILLS: [f64; 6] = [20.0, 175.0, 340.0, 200.0, 0.0, 155.0];

fn nombre_de(ruta: &str) -> &str {
    ruta.rsplit('/').next().unwrap_or(ruta)
}

fn orbita(vivo: Option<&Vivo>) -> Lienzo {
    let vivo = vivo.cloned();
    let hecha = Lienzo::nuevo(320, 214, move |este, foto, ancho, alto| {
        let (ancho, alto) = (ancho as f64, alto as f64);
        let u = (ancho / 360.0).min(alto / 226.0); // las medidas son las de la maqueta de la web: 360 × 226
        let (cx, cy) = (ancho / 2.0, alto * 0.48);
        let c = foto.append_cairo(&graphene::Rect::new(0.0, 0.0, ancho as f32, alto as f32));
        let tinta = |hex: &str, alfa: f64| {
            let k = color(hex);
            c.set_source_rgba(k.red() as f64, k.green() as f64, k.blue() as f64, alfa);
        };
        let ladeo = 10f64.to_radians();
        let en_orbita = |grados: f64, a: f64, b: f64| {
            let (s, k) = grados.to_radians().sin_cos();
            let (x, y) = (k * a * u, s * b * u);
            (cx + x * ladeo.cos() + y * ladeo.sin(), cy - x * ladeo.sin() + y * ladeo.cos())
        };
        for (a, b, alfa) in [(132.0, 64.0, 0.34), (152.0, 80.0, 0.2)] {
            (0..180).step_by(2).for_each(|n| {
                let (x, y) = en_orbita(n as f64 * 2.0, a, b);
                tinta(NIEBLA, alfa);
                c.arc(x, y, 0.9, 0.0, std::f64::consts::TAU);
                let _ = c.fill();
            });
        }
        let escribir = |texto: &str, x: f64, y: f64, tono: &str, tamano: f64, peso: pango::Weight| {
            let letra = este.create_pango_layout(Some(texto));
            let mut fuente = este.pango_context().font_description().unwrap_or_default();
            fuente.set_absolute_size(tamano * pango::SCALE as f64);
            fuente.set_weight(peso);
            letra.set_font_description(Some(&fuente));
            let (w, h) = letra.pixel_size();
            let x = (x - w as f64 / 2.0).clamp(4.0, (ancho - w as f64 - 4.0).max(4.0));
            foto.save();
            foto.translate(&graphene::Point::new(x.round() as f32, (y - h as f64 / 2.0).round() as f32));
            foto.append_layout(&letra, &color(tono));
            foto.restore();
        };

        // El planeta, con su halo y el aro del contexto: lleno, son cuatro tercios del umbral.
        let (contexto, aviso) = vivo.as_ref().map_or((None, 150_000), |v| (v.contexto, v.aviso));
        let pesada = contexto.is_some_and(|n| n >= aviso);
        let radio = 34.0 * u;
        let halo = cairo::RadialGradient::new(cx, cy, radio * 0.9, cx, cy, radio * 2.1);
        halo.add_color_stop_rgba(0.0, 0.36, 0.78, 0.72, 0.30);
        halo.add_color_stop_rgba(1.0, 0.36, 0.78, 0.72, 0.0);
        let _ = c.set_source(&halo);
        c.arc(cx, cy, radio * 2.1, 0.0, std::f64::consts::TAU);
        let _ = c.fill();
        let cuerpo = cairo::RadialGradient::new(cx - radio * 0.4, cy - radio * 0.5, radio * 0.1, cx, cy, radio);
        let tonos: [(f64, &str); 3] = if pesada {
            [(0.0, "#ffb28f"), (0.45, "#d9532f"), (1.0, "#4a1208")]
        } else {
            [(0.0, "#9ff0e2"), (0.45, "#2f9f92"), (1.0, "#0b3a47")]
        };
        for (donde, hex) in tonos {
            let k = color(hex);
            cuerpo.add_color_stop_rgb(donde, k.red() as f64, k.green() as f64, k.blue() as f64);
        }
        let _ = c.set_source(&cuerpo);
        c.arc(cx, cy, radio, 0.0, std::f64::consts::TAU);
        let _ = c.fill();
        let arriba = -std::f64::consts::FRAC_PI_2;
        c.set_line_width(3.2 * u);
        tinta(NIEBLA, 0.16);
        c.arc(cx, cy, radio * 1.36, 0.0, std::f64::consts::TAU);
        let _ = c.stroke();
        let parte = contexto.map_or(0.0, |n| (n as f64 / aviso as f64 * 0.75).min(1.0));
        c.set_line_cap(cairo::LineCap::Round);
        for (desde, hasta, tono) in [(0.0, parte.min(0.75), ORO), (0.75, parte, CORAL)] {
            if hasta > desde {
                tinta(tono, 1.0);
                c.arc(cx, cy, radio * 1.36, arriba + desde * std::f64::consts::TAU, arriba + hasta * std::f64::consts::TAU);
                let _ = c.stroke();
            }
        }
        tinta(CORAL, 1.0);
        c.set_line_width(2.0);
        c.move_to(cx - radio * 1.22, cy);
        c.line_to(cx - radio * 1.52, cy);
        let _ = c.stroke();

        let archivos: &[Archivo] = vivo.as_ref().map_or(&[], |v| &v.archivos.lista);
        let (mut delante, mut detras) = (0, 0);
        let mut rotulos = Vec::new();
        for archivo in archivos.iter().take(LUNAS) {
            let leido = archivo.estado == "leido";
            let (sitios, n) = if leido { (&DETRAS, &mut detras) } else { (&DELANTE, &mut delante) };
            let (x, y) = en_orbita(sitios[*n], 132.0, 64.0);
            *n += 1;
            let tono = if leido { ENLACE } else { ORO };
            let r = u * if archivo.ahora {
                7.0
            } else if leido {
                3.8
            } else {
                4.8
            };
            if archivo.ahora {
                tinta(tono, 0.22);
                c.arc(x, y, r * 1.9, 0.0, std::f64::consts::TAU);
                let _ = c.fill();
            }
            tinta(tono, 1.0);
            c.arc(x, y, r, 0.0, std::f64::consts::TAU);
            let _ = c.fill();
            if rotulos.len() < 5 {
                rotulos.push((nombre_de(&archivo.ruta).to_string(), x, if leido { y - 14.0 } else { y + 16.0 }, archivo.ahora));
            }
        }
        let usadas: &[Skill] = vivo.as_ref().and_then(|v| v.skills.as_ref()).map_or(&[], |s| &s.usadas);
        for (i, _) in usadas.iter().take(ROMBOS).enumerate() {
            let (x, y) = en_orbita(DE_SKILLS[i], 152.0, 80.0);
            let r = 5.5 * u;
            tinta(VIOLETA, 1.0);
            c.move_to(x, y - r);
            c.line_to(x + r, y);
            c.line_to(x, y + r);
            c.line_to(x - r, y);
            let _ = c.fill();
        }
        drop(c);

        escribir(&contexto.map_or("—".into(), en_miles), cx, cy - 6.0 * u, TINTA, 21.0, pango::Weight::Semibold);
        escribir(&t("contexto"), cx, cy + 13.0 * u, TINTA_2, 13.0, pango::Weight::Medium);
        escribir(&en_miles(aviso), cx - radio * 1.52 - 20.0, cy, CORAL, 13.0, pango::Weight::Semibold);
        // Un rótulo que pisaría a otro no se pone: el archivo está también en la lista de abajo.
        let mut puestos: Vec<(f64, f64, f64)> = Vec::new();
        for (texto, x, y, ahora) in rotulos {
            let mide = texto.chars().count() as f64 * 7.0;
            let libre = puestos.iter().all(|(px, py, pm)| (px - x).abs() > (pm + mide) / 2.0 + 6.0 || (py - y).abs() > 16.0);
            if libre && (8.0..alto - 8.0).contains(&y) {
                escribir(&texto, x, y, if ahora { ORO } else { TINTA_2 }, 13.0, pango::Weight::Medium);
                puestos.push((x, y, mide));
            }
        }
    });
    hecha.set_hexpand(true);
    hecha
}

fn cabecera(titulo: &str, cuenta: &str) -> gtk::Box {
    let hecha =
        fila(8, &[etiqueta(titulo, &["grupo"]).upcast_ref(), muelle().upcast_ref(), etiqueta(cuenta, &["menor"]).upcast_ref()]);
    hecha.add_css_class("titulo-de-grupo");
    hecha
}

fn cuantos(n: usize, uno: String, varios: String) -> String {
    format!("{n} {}", if n == 1 { uno } else { varios })
}

fn estado_de(archivo: &Archivo) -> String {
    if archivo.ahora {
        let accion = match archivo.accion.as_deref() {
            Some("leyendo") => t("leyendo"),
            Some("editando") => t("editando"),
            Some("escribiendo") => t("escribiendo"),
            _ => t("tocando"),
        };
        return format!("{accion}…");
    }
    let (estado, veces) = match archivo.estado.as_str() {
        "editado" => (t("editado"), archivo.veces > 1),
        "creado" => (t("creado"), archivo.veces > 1),
        _ => (t("leído"), archivo.veces > 1),
    };
    let veces = if veces { format!(" ×{}", archivo.veces) } else { String::new() };
    format!("{estado}{veces}, {}", hace(archivo.ultimo))
}

pub fn columna_viva(vivo: Option<&Vivo>) -> gtk::Widget {
    let todo = columna(0, &[orbita(vivo).upcast_ref()]);
    let clave = |tono: &str, texto: String| fila(2, &[luz(tono, false).upcast_ref(), etiqueta(&texto, &["menor"]).upcast_ref()]);
    let leyenda = fila(
        12,
        &[
            clave(ORO, t("editado")).upcast_ref(),
            clave(ENLACE, t("leído")).upcast_ref(),
            clave(VIOLETA, "skill".into()).upcast_ref(),
            muelle().upcast_ref(),
        ],
    );
    if let Some(aumento) = vivo.and_then(|v| v.aumento).filter(|n| *n > 0) {
        leyenda.append(&etiqueta(
            &t_con("+{tokens} en el último turno", &[("tokens", &en_miles(aumento as u64))]),
            &["menor", "cifras"],
        ));
    }
    todo.append(&leyenda);

    let skills = vivo.and_then(|v| v.skills.as_ref());
    let resumen = skills.filter(|s| s.cargadas > 0 || !s.usadas.is_empty()).map_or(String::new(), |s| {
        format!("{}, {}", cuantos(s.usadas.len(), t("usada"), t("usadas")), cuantos(s.cargadas, t("cargada"), t("cargadas")))
    });
    todo.append(&cabecera("Skills", &resumen));
    match (vivo, skills) {
        (Some(_), None) => todo.append(&crate::piezas::parrafo(&t("Esta herramienta no avisa de sus skills."), &["menor"])),
        (_, Some(s)) if !s.usadas.is_empty() || !s.otras.is_empty() => {
            // Las usadas, en filas; las que solo están cargadas, seguidas en un renglón.
            for skill in &s.usadas {
                let cuando = if skill.ahora { t("ahora") } else { t_con("hace {tiempo}", &[("tiempo", &hace(skill.ultimo))]) };
                let nombre = recortada(&skill.nombre, &["archivo"]);
                nombre.set_hexpand(true);
                let una = fila(
                    8,
                    &[
                        luz(VIOLETA, skill.ahora).upcast_ref(),
                        nombre.upcast_ref(),
                        etiqueta(&cuando, &["menor", "cifras"]).upcast_ref(),
                    ],
                );
                una.add_css_class("linea");
                todo.append(&una);
            }
            if !s.otras.is_empty() {
                todo.append(&crate::piezas::parrafo(&gtk::glib::markup_escape_text(&s.otras.join(", ")), &["menor", "otras"]));
            }
        }
        _ => todo.append(&crate::piezas::parrafo(&t("Las skills aparecen con el primer turno de la sesión."), &["menor"])),
    }

    let archivos = vivo.map(|v| &v.archivos).filter(|a| !a.lista.is_empty());
    let resumen = archivos.map_or(String::new(), |a| {
        format!("{}, {}", cuantos(a.editados, t("editado"), t("editados")), cuantos(a.leidos, t("leído"), t("leídos")))
    });
    todo.append(&cabecera(&t("Archivos"), &resumen));
    match archivos {
        None => todo.append(&crate::piezas::parrafo(
            &t("Aún no ha tocado ningún archivo. Aparecen aquí cuando la sesión los lee o los edita (cuenta desde que se abrió en el panel)."),
            &["menor"],
        )),
        Some(archivos) => {
            for archivo in &archivos.lista {
                let nombre = recortada(&archivo.ruta, &["archivo"]);
                nombre.set_ellipsize(pango::EllipsizeMode::Start); // de una ruta larga, lo que la distingue es el final
                nombre.set_hexpand(true);
                let tono = if archivo.estado == "leido" { ENLACE } else { ORO };
                let estado = etiqueta(&estado_de(archivo), &[if archivo.ahora { "oro" } else { "menor" }, "cifras"]);
                let una = fila(8, &[luz(tono, archivo.ahora).upcast_ref(), nombre.upcast_ref(), estado.upcast_ref()]);
                una.add_css_class("linea");
                if archivo.ahora {
                    una.add_css_class("ahora");
                }
                todo.append(&una);
            }
        }
    }
    todo.upcast()
}
