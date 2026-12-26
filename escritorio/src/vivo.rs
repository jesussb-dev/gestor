//! «En vivo»: la órbita de una sesión (`orbita.rs`: aro = contexto, lunas = archivos, rombos = skills) o, sin escena, un
//! medidor de su contexto. Debajo, lo mismo en lista.

use gtk::prelude::*;
use gtk::{graphene, pango};

use crate::datos::{Archivo, Vivo};
use crate::idioma::{en_miles, t, t_con};
use crate::orbita::Orbita;
use crate::piezas::{
    bajado, color, columna, etiqueta, fila, luz, medidor, muelle, parrafo, recortada, vaciar, Lienzo, Renglones, ENLACE, ORO,
    VERDE, VIOLETA,
};
use crate::tiempo::hace;

/// Sin escena, en vez de la órbita: la cifra, la barra con su aviso y dónde acaba, que son cuatro tercios del aviso.
fn medidor_plano(vivo: Option<&Vivo>) -> gtk::Box {
    let (contexto, aviso) = vivo.map_or((None, 150_000), |vivo| (vivo.contexto, vivo.aviso.max(1)));
    let tope = aviso as f64 / 0.75;
    let cuanto = etiqueta(&contexto.map_or("—".into(), en_miles), &["cifra-de-contexto", "cifras"]);
    let que = etiqueta(&t("tokens de contexto"), &["texto", "secundario"]);
    let arriba = fila(8, &[cuanto.upcast_ref(), que.upcast_ref(), muelle().upcast_ref()]);
    cuanto.set_valign(gtk::Align::Baseline);
    que.set_valign(gtk::Align::Baseline);
    if let Some(dicho) = aumento_de(vivo) {
        arriba.append(&dicho);
    }
    let barra = medidor(contexto.map_or(0.0, |n| n as f64 / tope), 0.75, contexto.is_some_and(|n| n >= aviso));
    // En cuartos: el aviso, centrado bajo su raya, que está en el tercero.
    let escala = gtk::Grid::builder().column_homogeneous(true).build();
    let cero = etiqueta("0", &["menor", "cifras"]);
    let del_aviso = etiqueta(&t_con("aviso {tokens}", &[("tokens", &en_miles(aviso))]), &["menor", "cifras", "coral"]);
    del_aviso.set_halign(gtk::Align::Center);
    let del_tope = etiqueta(&en_miles(tope as u64), &["menor", "cifras"]);
    del_tope.set_halign(gtk::Align::End);
    escala.attach(&cero, 0, 0, 2, 1);
    escala.attach(&del_aviso, 2, 0, 2, 1);
    escala.attach(&del_tope, 3, 0, 1, 1);
    let hecho = columna(0, &[arriba.upcast_ref(), bajado(8, barra).upcast_ref(), bajado(4, escala).upcast_ref()]);
    hecho.add_css_class("medidor-plano");
    hecho
}

/// Cuánto creció el contexto en el último turno.
fn aumento_de(vivo: Option<&Vivo>) -> Option<gtk::Label> {
    let aumento = vivo.and_then(|vivo| vivo.aumento).filter(|n| *n > 0)?;
    let dicho = t_con("+{tokens} en el último turno", &[("tokens", &en_miles(aumento as u64))]);
    Some(recortada(&dicho, &["menor", "cifras"]))
}

pub(crate) fn accion_de(archivo: &Archivo) -> String {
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

/// La cara «En vivo»: arriba, lo que se queda (la órbita o, sin escena, el medidor); debajo, las listas, que se desplazan.
pub struct Columna {
    pub nodo: gtk::Box,
    orbita: Option<Orbita>,
    arriba: gtk::Box,
    listas: gtk::Viewport,
}

impl Columna {
    pub fn nueva(con_escena: bool) -> Columna {
        let (arriba, listas) = (columna(0, &[]), gtk::Viewport::default());
        let orbita = con_escena.then(Orbita::nueva);
        if let Some(orbita) = &orbita {
            arriba.append(&orbita.nodo);
        }
        let desplaza =
            gtk::ScrolledWindow::builder().child(&listas).hscrollbar_policy(gtk::PolicyType::Never).vexpand(true).build();
        Columna { nodo: columna(0, &[arriba.upcast_ref(), desplaza.upcast_ref()]), orbita, arriba, listas }
    }

    pub fn poner(&self, vivo: Option<&Vivo>, otra_sesion: bool) {
        if let Some(orbita) = &self.orbita {
            orbita.poner(vivo, otra_sesion);
        } else {
            vaciar(&self.arriba);
            self.arriba.append(&medidor_plano(vivo));
        }
        self.refrescar(vivo);
        if let Some(medida) = self.listas.vadjustment().filter(|_| otra_sesion) {
            medida.set_value(0.0);
        }
    }

    /// Solo las listas, que dicen hace cuánto; siguen por donde iban.
    pub fn refrescar(&self, vivo: Option<&Vivo>) {
        self.listas.set_child(Some(&listas(vivo, self.orbita.is_some())));
    }
}

/// `con_orbita`: con la leyenda de sus colores.
fn listas(vivo: Option<&Vivo>, con_orbita: bool) -> gtk::Box {
    let cuerpo = columna(0, &[]);
    if con_orbita {
        cuerpo.append(&leyenda(vivo));
    }
    las_skills(vivo, &cuerpo);
    los_archivos(vivo, &cuerpo);
    cuerpo.add_css_class("cuerpo-vivo");
    cuerpo
}

fn leyenda(vivo: Option<&Vivo>) -> gtk::Box {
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
    if let Some(dicho) = aumento_de(vivo) {
        leyenda.append(&dicho);
    }
    leyenda
}
