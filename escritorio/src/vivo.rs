//! «En vivo»: la órbita de una sesión (aro = contexto, lunas = archivos, rombos = skills) y, debajo, lo mismo en lista.

use gtk::prelude::*;
use gtk::{cairo, graphene, pango};

use crate::datos::{Archivo, Skill, Vivo};
use crate::idioma::{en_miles, en_miles_con_decimal, t, t_con};
use crate::piezas::{
    bajado, color, columna, etiqueta, fila, luz, muelle, parrafo, recortada, vaciar, Lienzo, Renglones, CORAL, ENLACE, NIEBLA,
    ORO, TINTA_2, VERDE, VIOLETA,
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

/// Un rótulo de la órbita: sus líneas (con su color), dónde está lo que nombra, cuánto abulta y si va debajo.
struct Rotulo {
    lineas: Vec<(String, &'static str)>,
    x: f64,
    y: f64,
    radio: f64,
    debajo: bool,
}

fn orbita(vivo: Option<&Vivo>) -> Lienzo {
    let vivo = vivo.cloned();
    let hecha = Lienzo::nuevo(320, 232, move |este, foto, ancho, alto| {
        let (ancho, alto) = (ancho as f64, alto as f64);
        let u = (ancho / 360.0).min(alto / 226.0); // las medidas son las de la maqueta de la web: 360 × 226
        let (cx, cy) = (ancho / 2.0, alto / 2.0 - 6.0 * u);
        let c = foto.append_cairo(&graphene::Rect::new(0.0, 0.0, ancho as f32, alto as f32));
        let vuelta = std::f64::consts::TAU;
        let tinta = |hex: &str, alfa: f64| {
            let k = color(hex);
            c.set_source_rgba(k.red() as f64, k.green() as f64, k.blue() as f64, alfa);
        };
        let tono = |hex: &str| {
            let k = color(hex);
            (k.red() as f64, k.green() as f64, k.blue() as f64)
        };

        // El fondo, con su luz en medio.
        tinta("#090e23", 1.0);
        let _ = c.paint();
        let _ = c.save();
        c.translate(ancho / 2.0, alto / 2.0);
        c.scale(ancho * 0.45, alto * 0.525);
        let luz = cairo::RadialGradient::new(0.0, 0.0, 0.0, 0.0, 0.0, 1.0);
        let (r, g, b) = tono("#1b2360");
        luz.add_color_stop_rgba(0.0, r, g, b, 0.55);
        luz.add_color_stop_rgba(1.0, r, g, b, 0.0);
        let _ = c.set_source(&luz);
        let _ = c.paint();
        let _ = c.restore();

        let ladeo = 10f64.to_radians();
        let en_orbita = |grados: f64, a: f64, b: f64| {
            let (s, k) = grados.to_radians().sin_cos();
            // Por la perspectiva, lo de delante cae algo más lejos del centro que lo de detrás.
            let cerca = 1.0 + 0.07 * s;
            let (x, y) = (k * a * u * cerca, s * b * u * cerca);
            (cx + x * ladeo.cos() + y * ladeo.sin(), cy - x * ladeo.sin() + y * ladeo.cos(), cerca)
        };
        for (a, b, hex, alfa) in [(132.0, 64.0, NIEBLA, 0.25), (152.0, 80.0, VIOLETA, 0.34)] {
            for n in 0..=180 {
                let (x, y, _) = en_orbita(n as f64 * 2.0, a, b);
                c.line_to(x, y);
            }
            tinta(hex, alfa);
            c.set_line_width(1.0);
            c.set_dash(&[2.0, 4.0], 0.0);
            let _ = c.stroke();
        }
        c.set_dash(&[], 0.0);

        // El planeta, con su halo y el aro del contexto: lleno, son cuatro tercios del umbral.
        let (contexto, aviso) = vivo.as_ref().map_or((None, 150_000), |v| (v.contexto, v.aviso));
        let radio = 33.0 * u;
        let halo = cairo::RadialGradient::new(cx, cy, radio, cx, cy, radio * 62.0 / 33.0);
        let (r, g, b) = tono(VERDE);
        halo.add_color_stop_rgba(0.0, r, g, b, 0.35);
        halo.add_color_stop_rgba(1.0, r, g, b, 0.0);
        let _ = c.set_source(&halo);
        c.arc(cx, cy, radio * 62.0 / 33.0, 0.0, vuelta);
        let _ = c.fill();
        let (lx, ly) = (cx - 0.32 * radio, cy - 0.40 * radio);
        let cuerpo = cairo::RadialGradient::new(lx, ly, 0.0, lx, ly, 1.6 * radio);
        for (donde, hex) in [(0.0, "#c9fff4"), (0.45, "#3aa79b"), (1.0, "#06202a")] {
            let (r, g, b) = tono(hex);
            cuerpo.add_color_stop_rgb(donde, r, g, b);
        }
        let _ = c.set_source(&cuerpo);
        c.arc(cx, cy, radio, 0.0, vuelta);
        let _ = c.fill();
        let del_aro = 45.0 * u;
        c.set_line_width(3.0 * u);
        tinta(NIEBLA, 0.2);
        c.arc(cx, cy, del_aro, 0.0, vuelta);
        let _ = c.stroke();
        let parte = contexto.map_or(0.0, |n| (n as f64 / aviso as f64 * 0.75).min(1.0));
        c.set_line_cap(cairo::LineCap::Round);
        for (desde, hasta, tono) in [(0.0, parte.min(0.75), ORO), (0.75, parte, CORAL)] {
            if hasta > desde {
                for (grueso, alfa) in [(7.0, 0.14), (5.0, 0.2), (3.0, 1.0)] {
                    tinta(tono, alfa);
                    c.set_line_width(grueso * u);
                    c.arc(cx, cy, del_aro, vuelta * (desde - 0.25), vuelta * (hasta - 0.25));
                    let _ = c.stroke();
                }
            }
        }
        c.set_line_cap(cairo::LineCap::Butt);
        tinta(CORAL, 1.0);
        c.set_line_width(1.6 * u);
        c.move_to(cx - 40.0 * u, cy);
        c.line_to(cx - 51.0 * u, cy);
        let _ = c.stroke();

        let mut rotulos = Vec::new();
        let archivos: &[Archivo] = vivo.as_ref().map_or(&[], |v| &v.archivos.lista);
        let (mut delante, mut detras) = (0, 0);
        for (i, archivo) in archivos.iter().take(LUNAS).enumerate() {
            let leido = archivo.estado == "leido";
            let (sitios, n) = if leido { (&DETRAS, &mut detras) } else { (&DELANTE, &mut delante) };
            let (x, y, cerca) = en_orbita(sitios[*n], 132.0, 64.0);
            *n += 1;
            let r = radio * cerca * if leido { 0.118 } else { 0.128 } * if archivo.ahora { 1.31 } else { 1.0 };
            tinta(if leido { ENLACE } else { ORO }, if leido { 0.8 } else { 1.0 });
            c.arc(x, y, r, 0.0, vuelta);
            let _ = c.fill();
            if archivo.ahora {
                tinta(ORO, 0.55);
                c.set_line_width(r / 5.0);
                c.arc(x, y, r * 1.8, 0.0, vuelta);
                let _ = c.stroke();
            }
            if archivo.ahora || i < 6 {
                let mut lineas = vec![(nombre_de(&archivo.ruta).to_string(), if archivo.ahora { ORO } else { TINTA_2 })];
                if archivo.ahora {
                    lineas.push((accion_de(archivo), TINTA_2));
                }
                rotulos.push(Rotulo { lineas, x, y, radio: r, debajo: y >= cy });
            }
        }
        let usadas: &[Skill] = vivo.as_ref().and_then(|v| v.skills.as_ref()).map_or(&[], |s| &s.usadas);
        for (i, _) in usadas.iter().take(ROMBOS).enumerate() {
            let (x, y, _) = en_orbita(DE_SKILLS[i], 152.0, 80.0);
            let r = radio * 0.148 * if i == 0 { 1.1 } else { 1.0 };
            tinta(VIOLETA, if i == 0 { 1.0 } else { 0.7 });
            for (dx, dy) in [(0.0, -r), (r, 0.0), (0.0, r), (-r, 0.0)] {
                c.line_to(x + dx, y + dy);
            }
            let _ = c.fill();
        }
        drop(c);

        let letra = |texto: &str, tamano: f64, peso: pango::Weight| {
            let hecha = este.create_pango_layout(Some(texto));
            let mut fuente = este.pango_context().font_description().unwrap_or_default();
            fuente.set_absolute_size(tamano * pango::SCALE as f64);
            fuente.set_weight(peso);
            hecha.set_font_description(Some(&fuente));
            hecha
        };
        let poner = |letra: &pango::Layout, x: f64, y: f64, tono: &str| {
            foto.save();
            foto.translate(&graphene::Point::new(x.round() as f32, y.round() as f32));
            foto.append_layout(letra, &color(tono));
            foto.restore();
        };
        let del_rotulo = (ancho * 0.032).clamp(12.0, 14.0) * 1.08;
        let dentro = contexto.map_or("—".into(), en_miles_con_decimal);
        let que = if contexto.is_some() { t("contexto") } else { t("sin turnos") };
        for (texto, tamano, peso, tono, dy) in [
            (dentro, (ancho * 0.042).clamp(15.0, 22.0) * 1.08, pango::Weight::Semibold, "#ffffff", -8.0 * u),
            (que, del_rotulo, pango::Weight::Medium, "#d9fff8", 9.0 * u),
        ] {
            let suya = letra(&texto, tamano, peso);
            let (w, h) = suya.pixel_size();
            poner(&suya, cx - w as f64 / 2.0, cy + dy - h as f64 / 2.0, tono);
        }
        let umbral = letra(&en_miles(aviso), del_rotulo, pango::Weight::Medium);
        let (w, h) = umbral.pixel_size();
        poner(&umbral, cx - 54.0 * u - w as f64, cy - h as f64 / 2.0, CORAL);

        // Un rótulo que pisaría a otro, al planeta o al borde no se pone: el archivo está también en la lista de abajo.
        let mut ocupadas = vec![(cx - 48.0 * u, cy - 48.0 * u, 96.0 * u, 96.0 * u)];
        for rotulo in rotulos {
            let lineas: Vec<_> = rotulo.lineas.iter().map(|(texto, _)| letra(texto, del_rotulo, pango::Weight::Medium)).collect();
            let mide = lineas.iter().map(|linea| linea.pixel_size().0).max().unwrap_or(0) as f64;
            let renglon = del_rotulo * 1.12;
            let entero = renglon * lineas.len() as f64;
            let x = (rotulo.x - mide / 2.0).clamp(3.0, (ancho - mide - 3.0).max(3.0));
            let (abajo, arriba) = (rotulo.y + rotulo.radio + 2.0, rotulo.y - rotulo.radio - 5.0 - entero);
            let libre = |y: &f64| {
                *y > 2.0
                    && y + entero < alto - 2.0
                    && ocupadas.iter().all(|(ox, oy, ow, oh)| x + mide < *ox || ox + ow < x || y + entero < *oy || oy + oh < *y)
            };
            let Some(y) = (if rotulo.debajo { [abajo, arriba] } else { [arriba, abajo] }).into_iter().find(libre) else {
                continue;
            };
            for (i, (linea, (_, tono))) in lineas.iter().zip(&rotulo.lineas).enumerate() {
                let suya = linea.pixel_size().0 as f64;
                poner(linea, x + (mide - suya) / 2.0, y + i as f64 * renglon, tono);
            }
            ocupadas.push((x, y, mide, entero));
        }
    });
    hecha.set_hexpand(true);
    hecha
}

fn accion_de(archivo: &Archivo) -> String {
    let accion = match archivo.accion.as_deref() {
        Some("leyendo") => t("leyendo"),
        Some("editando") => t("editando"),
        Some("escribiendo") => t("escribiendo"),
        _ => t("tocando"),
    };
    format!("{accion}…")
}

/// El título de una sección, en versalitas, y su cuenta.
fn cabecera(titulo: &str, resumen: &str) -> gtk::Box {
    let titulo = etiqueta(&titulo.to_uppercase(), &["rotulo"]);
    fila(11, &[titulo.upcast_ref(), muelle().upcast_ref(), etiqueta(resumen, &["menor", "cifras"]).upcast_ref()])
}

fn cuantos(n: usize, uno: String, varios: String) -> String {
    format!("{n} {}", if n == 1 { uno } else { varios })
}

fn estado_de(archivo: &Archivo) -> String {
    if archivo.ahora {
        return accion_de(archivo);
    }
    // «editado ×1», pero no «leído ×1»: así lo dice la web.
    let (estado, desde) = match archivo.estado.as_str() {
        "editado" => (t("editado"), 1),
        "creado" => (t("creado"), 2),
        _ => (t("leído"), 2),
    };
    let veces = if archivo.veces >= desde { format!(" ×{}", archivo.veces) } else { String::new() };
    format!("{estado}{veces} · {}", hace(archivo.ultimo))
}

fn chip(clase: &str, partes: &[&gtk::Widget]) -> gtk::Box {
    let hecho = fila(6, partes);
    hecho.add_css_class("chip");
    hecho.add_css_class(clase);
    hecho
}

fn las_skills(vivo: Option<&Vivo>, todo: &gtk::Box) {
    let skills = vivo.and_then(|v| v.skills.as_ref());
    let resumen = skills.filter(|s| s.cargadas > 0 || !s.usadas.is_empty()).map_or(String::new(), |s| {
        format!("{} · {}", cuantos(s.usadas.len(), t("usada"), t("usadas")), cuantos(s.cargadas, t("cargada"), t("cargadas")))
    });
    todo.append(&bajado(15, cabecera("Skills", &resumen)));
    match (vivo, skills) {
        (Some(_), None) => {
            todo.append(&bajado(8, parrafo(&t("Esta herramienta no avisa de sus skills."), &["mediano", "apagado"])))
        }
        (_, Some(s)) if !s.usadas.is_empty() || !s.otras.is_empty() => {
            let chips = bajado(8, Renglones::nuevos(6, 6));
            for skill in &s.usadas {
                let cuando = if skill.ahora { t("ahora") } else { t_con("hace {tiempo}", &[("tiempo", &hace(skill.ultimo))]) };
                let uno = chip(if skill.ahora { "ahora" } else { "usada" }, &[]);
                if skill.ahora {
                    uno.append(&luz(6, VERDE, true));
                }
                uno.append(&recortada(&skill.nombre, &[]));
                if skill.veces > 1 {
                    uno.append(&etiqueta(&format!("×{}", skill.veces), &["secundario"]));
                }
                uno.append(&etiqueta(&cuando, &["apagado", "cifras"]));
                chips.append(&uno);
            }
            for nombre in &s.otras {
                chips.append(&chip("sin-usar", &[recortada(nombre, &[]).upcast_ref()]));
            }
            let resto = s.cargadas.saturating_sub(s.otras.len() + s.usadas.len());
            if resto > 0 {
                let mas = chip("sin-usar", &[etiqueta(&format!("+{resto}"), &[]).upcast_ref()]);
                mas.set_tooltip_text(Some(&t_con("{resto} skills más, cargadas y sin usar", &[("resto", &resto)])));
                chips.append(&mas);
            }
            todo.append(&chips);
        }
        _ => {
            let texto = t("Las skills aparecen con el primer turno de la sesión.");
            todo.append(&bajado(8, parrafo(&texto, &["mediano", "apagado"])));
        }
    }
}

fn los_archivos(vivo: Option<&Vivo>, todo: &gtk::Box) {
    let archivos = vivo.map(|v| &v.archivos).filter(|a| !a.lista.is_empty());
    let resumen = archivos.map_or(String::new(), |a| {
        format!("{} · {}", cuantos(a.editados, t("editado"), t("editados")), cuantos(a.leidos, t("leído"), t("leídos")))
    });
    todo.append(&bajado(15, cabecera(&t("Archivos"), &resumen)));
    let Some(archivos) = archivos else {
        let texto = t("Aún no ha tocado ningún archivo. Aparecen aquí cuando la sesión los lee o los edita (cuenta desde que se abrió en el panel).");
        return todo.append(&bajado(6, parrafo(&texto, &["mediano", "apagado"])));
    };
    let lista = bajado(6, columna(2, &[]));
    for archivo in &archivos.lista {
        let nombre = recortada(&archivo.ruta, &["mono"]);
        nombre.set_ellipsize(pango::EllipsizeMode::Start); // de una ruta larga, lo que la distingue es el final
        nombre.set_hexpand(true);
        let tono = if archivo.estado == "leido" { ENLACE } else { ORO };
        let estado = etiqueta(&estado_de(archivo), &["chico", if archivo.ahora { "oro" } else { "apagado" }, "cifras"]);
        let una = fila(9, &[luz(8, tono, archivo.ahora).upcast_ref(), nombre.upcast_ref(), estado.upcast_ref()]);
        una.add_css_class("linea");
        if archivo.ahora {
            una.add_css_class("ahora");
        }
        lista.append(&una);
    }
    todo.append(&lista);
}

/// Lo de arriba (la órbita) se queda; lo de abajo, que puede ser largo, se desplaza.
/// La cara «En vivo»: la órbita y, debajo, las listas, que se desplazan.
pub struct Columna {
    pub nodo: gtk::Box,
    orbita: gtk::Box,
    listas: gtk::Viewport,
}

impl Columna {
    pub fn nueva() -> Columna {
        let (orbita, listas) = (columna(0, &[]), gtk::Viewport::default());
        let desplaza =
            gtk::ScrolledWindow::builder().child(&listas).hscrollbar_policy(gtk::PolicyType::Never).vexpand(true).build();
        Columna { nodo: columna(0, &[orbita.upcast_ref(), desplaza.upcast_ref()]), orbita, listas }
    }

    pub fn poner(&self, vivo: Option<&Vivo>, desde_arriba: bool) {
        vaciar(&self.orbita);
        self.orbita.append(&orbita(vivo));
        self.refrescar(vivo);
        if let Some(medida) = self.listas.vadjustment().filter(|_| desde_arriba) {
            medida.set_value(0.0);
        }
    }

    /// Solo las listas, que dicen hace cuánto; siguen por donde iban.
    pub fn refrescar(&self, vivo: Option<&Vivo>) {
        self.listas.set_child(Some(&listas(vivo)));
    }
}

fn listas(vivo: Option<&Vivo>) -> gtk::Box {
    let clave = |marca: gtk::Widget, texto: String| fila(6, &[&marca, etiqueta(&texto, &["menor"]).upcast_ref()]);
    let rombo = Lienzo::nuevo(11, 11, |_, foto, ancho, alto| {
        foto.translate(&graphene::Point::new(ancho / 2.0, alto / 2.0));
        foto.rotate(45.0);
        foto.append_color(&color(VIOLETA), &graphene::Rect::new(-3.75, -3.75, 7.5, 7.5));
    });
    rombo.set_valign(gtk::Align::Center);
    let leyenda = fila(
        15,
        &[
            clave(luz(8, ORO, false).upcast(), t("editado")).upcast_ref(),
            clave(luz(8, ENLACE, false).upcast(), t("leído")).upcast_ref(),
            clave(rombo.upcast(), "skill".into()).upcast_ref(),
            muelle().upcast_ref(),
        ],
    );
    if let Some(aumento) = vivo.and_then(|v| v.aumento).filter(|n| *n > 0) {
        let dicho = t_con("+{tokens} en el último turno", &[("tokens", &en_miles(aumento as u64))]);
        leyenda.append(&recortada(&dicho, &["menor", "cifras"]));
    }
    let cuerpo = columna(0, &[leyenda.upcast_ref()]);
    las_skills(vivo, &cuerpo);
    los_archivos(vivo, &cuerpo);
    cuerpo.add_css_class("cuerpo-vivo");
    cuerpo
}
