//! La cabecera: el nombre, los proyectos (o, en el modo sesión, las sesiones abiertas), la cuota y los botones de la
//! ventana. Es también de donde se arrastra la ventana.

use std::cell::RefCell;

use gtk::glib;
use gtk::prelude::*;

use crate::datos::{Cuota, CuotaDe, Proyecto, Terminal, Uso, Ventana};
use crate::escena::color_de_proyecto;
use crate::idioma::{en_dolares, en_miles, t, t_con};
use crate::piezas::{
    barra, boton_con, boton_de_icono, buscar_por_nombre, color, columnas_de_uso, cuenta, etiqueta, fila, icono, luz, recortada,
    trazos, vaciar, Lienzo, CORAL, ORO, TINTA_3, VERDE, VIOLETA,
};
use crate::tiempo::a_la_hora;
use crate::ventana::{Accion, Acciones};

pub struct Cabecera {
    pub nodo: gtk::WindowHandle,
    /// Lo que se desplaza, entre la vuelta a la cabina y el «+», que se quedan a los lados.
    navegacion: gtk::Box,
    corrible: gtk::ScrolledWindow,
    antes: gtk::Box,
    despues: gtk::Box,
    /// La ficha que se llevó a la vista la última vez.
    a_la_vista: RefCell<String>,
    cuota: gtk::Box,
    acceso: gtk::Box,
    /// Sacan las columnas cuando la ventana es estrecha y están plegadas.
    pub sacar_proyecto: gtk::Button,
    pub sacar_notas: gtk::Button,
    /// Solo se ve si ManAgents lo arrancó la aplicación: cerrar la ventana lo deja en marcha.
    pub salir: gtk::Button,
    pub buscador: gtk::SearchEntry,
    /// Lo que se quita con la ventana estrecha, para que quepan los proyectos: el nombre y, si hace falta más, la cuota.
    pub nombre: gtk::Label,
    pub de_la_cuota: gtk::Box,
    /// No se enseña: si está visible, la cuota sale con todo; si no, solo con sus porcentajes.
    pub cuota_entera: gtk::Box,
    /// Tampoco: de qué herramienta es la cuota, que solo cabe con la ventana ancha.
    pub cuota_con_nombre: gtk::Box,
    acciones: Acciones,
}

/// La estrella de cuatro puntas del logo.
fn estrella() -> Lienzo {
    const TRAZO: &str = "M12 1.5c.9 6.2 4.3 9.6 10.5 10.5C16.300 12.900 12.900 16.300 12 22.500 11.100 16.300 7.700 12.900 1.500 12 7.700 11.100 11.100 7.700 12 1.500z";
    let trazo = gtk::gsk::Path::parse(TRAZO).expect("el logo está mal escrito");
    let hecha = Lienzo::nuevo(22, 22, move |_, foto, ancho, alto| {
        let escala = ancho.min(alto) / 24.0;
        foto.scale(escala, escala);
        let resplandor = gtk::gsk::Shadow::new(crate::piezas::con_alfa(&color(ORO), 0.75), 0.0, 0.0, 6.0);
        foto.push_shadow(&[resplandor]);
        foto.append_fill(&trazo, gtk::gsk::FillRule::Winding, &color(ORO));
        foto.pop();
    });
    hecha.set_valign(gtk::Align::Center);
    hecha
}

pub fn nombre_de_herramienta(nombre: &str) -> &str {
    match nombre {
        "claude-code" => "Claude Code",
        "opencode" => "OpenCode",
        "codex" => "Codex",
        otra => otra,
    }
}

/// El idioma de ahora y, al pulsarlo, todos, cada uno como lo llama quien lo habla.
fn elegir_idioma(acciones: &Acciones) -> gtk::MenuButton {
    let actual = crate::idioma::actual();
    let (lista, encima) = (gtk::Box::new(gtk::Orientation::Vertical, 2), gtk::Popover::new());
    for (codigo, nombre) in actual.idiomas {
        let (suyas, encima, suyo) = (acciones.clone(), encima.downgrade(), codigo.clone());
        let dentro = etiqueta(&nombre, &[]);
        dentro.set_xalign(0.0);
        let elegir = boton_con(&dentro, &["de-lista"], move || {
            if let Some(encima) = encima.upgrade() {
                encima.popdown();
            }
            suyas(Accion::Idioma(suyo.clone()));
        });
        if codigo == actual.idioma {
            elegir.add_css_class("elegido");
        }
        elegir.set_widget_name(&format!("idioma-{codigo}"));
        lista.append(&elegir);
    }
    encima.set_child(Some(&lista));
    let codigo = etiqueta(&actual.idioma.to_uppercase(), &["idioma"]);
    codigo.set_halign(gtk::Align::Center);
    let hecho = gtk::MenuButton::builder()
        .child(&codigo)
        .popover(&encima)
        .tooltip_text(t("Idioma"))
        .valign(gtk::Align::Center)
        .css_classes(["de-idioma"])
        .build();
    // Quien lo lee en voz alta da con el botón de dentro, no con este.
    if let Some(dentro) = hecho.first_child() {
        dentro.update_property(&[gtk::accessible::Property::Label(&t("Idioma"))]);
    }
    hecho
}

/// Lo que se ha usado una herramienta que no tiene cuota.
fn un_uso(uso: &Uso, sobra: impl Fn(&gtk::Widget)) -> gtk::Box {
    let (tokens, coste) = (en_miles(uso.tokens), en_dolares(uso.coste));
    let columnas = columnas_de_uso(&uso.tramos);
    sobra(columnas.upcast_ref());
    let hecho = fila(8, &[etiqueta("5 h", &["negrita", "cinco"]).upcast_ref(), columnas.upcast_ref()]);
    let resumen = if uso.tokens > 0 {
        hecho.append(&etiqueta(&format!("{tokens} tokens"), &["negrita", "cifras"]));
        hecho.append(&etiqueta(&coste, &["menor", "cifras"]));
        t_con("{n} tokens y {coste} en las últimas 5 horas.", &[("n", &tokens), ("coste", &coste)])
    } else {
        hecho.append(&etiqueta(&t("sin uso"), &["menor"]));
        t("Sin uso en las últimas 5 horas.")
    };
    let aclaracion = t("Es de todas las carpetas. No tiene cuota: cada columna es media hora.");
    hecho.set_tooltip_text(Some(&format!("{resumen} {aclaracion}")));
    hecho.set_valign(gtk::Align::Center);
    hecho.add_css_class("cuota");
    hecho.add_css_class("cinco");
    hecho
}

impl Cabecera {
    pub fn nueva(acciones: &Acciones) -> Cabecera {
        let nombre = etiqueta("ManAgents", &["marca"]);
        let marca = fila(8, &[estrella().upcast_ref(), nombre.upcast_ref()]);
        let navegacion = fila(6, &[]);
        navegacion.set_valign(gtk::Align::Center);
        let corrible = gtk::ScrolledWindow::builder()
            .child(&navegacion)
            .hscrollbar_policy(gtk::PolicyType::External)
            .vscrollbar_policy(gtk::PolicyType::Never)
            .propagate_natural_width(true)
            .build();
        let (antes, despues) = (fila(0, &[]), fila(0, &[]));
        for lado in [&antes, &despues] {
            lado.set_valign(gtk::Align::Center);
        }
        let barra_de_fichas = fila(6, &[antes.upcast_ref(), corrible.upcast_ref(), despues.upcast_ref()]);
        barra_de_fichas.set_hexpand(true);
        let (cuota, acceso) = (fila(11, &[]), fila(0, &[]));
        let buscador = gtk::SearchEntry::builder()
            .placeholder_text(t("Tareas y sesiones"))
            .width_chars(7)
            .max_width_chars(12)
            .tooltip_text(t("Pulsa / para buscar"))
            .valign(gtk::Align::Center)
            .css_classes(["buscador"])
            .build();
        buscador.update_property(&[gtk::accessible::Property::Label(&t("Buscar tareas y sesiones"))]);
        let suyas = acciones.clone();
        // `search-changed` espera a que se deje de escribir; filtrar es cosa de un momento.
        buscador.connect_changed(move |buscador| suyas(Accion::Buscar(buscador.text().into())));
        let suyas = acciones.clone();
        buscador.connect_stop_search(move |_| suyas(Accion::DejarDeBuscar));
        let idioma = elegir_idioma(acciones);
        let suyas = acciones.clone();
        let actualizar =
            boton_de_icono(trazos::ACTUALIZAR, 17, &t("Actualizar"), &["redondo"], move || suyas(Accion::Actualizar));
        let sacar_proyecto = boton_de_icono(trazos::MENU, 17, &t("Proyecto"), &["redondo"], || {});
        let sacar_notas = boton_de_icono(trazos::DOCUMENTO, 17, &t("Notas del proyecto"), &["redondo"], || {});
        let suyas = acciones.clone();
        let salir = boton_de_icono(
            trazos::APAGAR,
            17,
            &t("Salir y cerrar las sesiones (cerrar la ventana las deja abiertas)"),
            &["redondo"],
            move || suyas(Accion::Salir),
        );
        salir.set_visible(false);
        let mandos = gtk::WindowControls::builder().side(gtk::PackType::End).valign(gtk::Align::Center).build();
        let de_la_cuota = fila(0, &[cuota.upcast_ref()]);
        let derecha = fila(
            9,
            &[
                de_la_cuota.upcast_ref(),
                acceso.upcast_ref(),
                buscador.upcast_ref(),
                idioma.upcast_ref(),
                actualizar.upcast_ref(),
                sacar_notas.upcast_ref(),
                salir.upcast_ref(),
                mandos.upcast_ref(),
            ],
        );
        // Quien crece son los proyectos; lo de la derecha, a su tamaño.
        derecha.set_hexpand(false);
        let todo =
            fila(22, &[sacar_proyecto.upcast_ref(), marca.upcast_ref(), barra_de_fichas.upcast_ref(), derecha.upcast_ref()]);
        todo.add_css_class("cabecera");
        let nodo = gtk::WindowHandle::builder().child(&todo).build();
        Cabecera {
            nodo,
            navegacion,
            corrible,
            antes,
            despues,
            a_la_vista: RefCell::default(),
            cuota,
            acceso,
            sacar_proyecto,
            sacar_notas,
            salir,
            buscador,
            nombre,
            de_la_cuota,
            cuota_entera: gtk::Box::default(),
            cuota_con_nombre: gtk::Box::builder().visible(false).build(),
            acciones: acciones.clone(),
        }
    }

    fn hacer(&self, accion: Accion) -> impl Fn() + 'static {
        let acciones = self.acciones.clone();
        move || acciones(accion.clone())
    }

    /// Al volver a pintar, el foco del teclado se queda en el mismo botón, si estaba en uno.
    fn con_el_foco(&self, pintar: impl FnOnce()) {
        let tiene = |caja: &gtk::Box| caja.focus_child().is_some();
        let foco = self.nodo.root().and_then(|raiz| raiz.focus());
        let foco = foco.filter(|_| [&self.antes, &self.navegacion, &self.despues].into_iter().any(tiene));
        let nombre = foco.map(|foco| foco.widget_name());
        pintar();
        let Some(nombre) = nombre else { return };
        for caja in [&self.antes, &self.navegacion, &self.despues] {
            if let Some(mismo) = buscar_por_nombre(caja.upcast_ref(), &nombre) {
                mismo.grab_focus();
            }
        }
    }

    /// Con muchas fichas la barra se desplaza: la elegida se lleva a la vista al cambiar, no en cada pintado.
    fn llevar_a_la_vista(&self, ficha: &gtk::Widget, cual: String) {
        if self.a_la_vista.replace(cual.clone()) == cual {
            return;
        }
        let (corrible, dentro, ficha) = (self.corrible.clone(), self.navegacion.clone(), ficha.downgrade());
        // Acabada de crear aún no tiene sitio.
        glib::timeout_add_local_once(std::time::Duration::from_millis(60), move || {
            if let Some(sitio) = ficha.upgrade().and_then(|ficha| ficha.compute_bounds(&dentro)) {
                corrible.hadjustment().clamp_page(sitio.x() as f64, (sitio.x() + sitio.width()) as f64);
            }
        });
    }

    fn vaciar(&self) {
        [&self.antes, &self.navegacion, &self.despues].into_iter().for_each(vaciar);
    }

    pub fn pintar_proyectos(&self, proyectos: &[Proyecto], elegido: Option<&str>) {
        self.con_el_foco(|| self.poner_proyectos(proyectos, elegido));
    }

    fn poner_proyectos(&self, proyectos: &[Proyecto], elegido: Option<&str>) {
        self.vaciar();
        for proyecto in proyectos {
            let suya = if !proyecto.existe || !proyecto.tiene_ficha {
                etiqueta(&if proyecto.existe { t("sin ficha") } else { t("sin carpeta") }, &["sin-ficha"])
            } else {
                let hecha = cuenta(proyecto.planetas);
                let de = |n: u32, uno: String, varios: String| format!("{n} {}", if n == 1 { uno } else { varios });
                let sesiones = de(proyecto.planetas, t("sesión"), t("sesiones"));
                let tareas = de(proyecto.tareas_abiertas, t("tarea abierta"), t("tareas abiertas"));
                hecha.set_tooltip_text(Some(&[sesiones, tareas].join(" · ")));
                hecha
            };
            suya.set_valign(gtk::Align::Center);
            let astro = luz(8, color_de_proyecto(&proyecto.nombre), true);
            let dentro = fila(8, &[astro.upcast_ref(), etiqueta(&proyecto.nombre, &[]).upcast_ref(), suya.upcast_ref()]);
            let boton = boton_con(&dentro, &["ficha-de-barra"], self.hacer(Accion::VerProyecto(proyecto.nombre.clone())));
            boton.set_widget_name(&format!("proyecto-{}", proyecto.nombre));
            if elegido == Some(&proyecto.nombre) {
                boton.add_css_class("elegida");
                self.llevar_a_la_vista(boton.upcast_ref(), format!("proyecto-{}", proyecto.nombre));
            }
            let resumen =
                if proyecto.resumen.is_empty() { t("Carpeta sin ficha en la bóveda") } else { proyecto.resumen.clone() };
            boton.set_tooltip_text(Some(&resumen));
            self.navegacion.append(&boton);
        }
        self.despues.append(&boton_de_icono(
            trazos::MAS,
            14,
            &t("Proyecto nuevo"),
            &["de-puntos"],
            self.hacer(Accion::NuevoProyecto),
        ));
    }

    /// `proyecto`: el de la sesión que se ve, al que se vuelve.
    /// `confirmando`: la que se ha pedido cerrar una vez.
    pub fn pintar_sesiones<'a>(
        &self,
        sesiones: impl Iterator<Item = &'a Terminal>,
        activa: &str,
        proyecto: &str,
        confirmando: Option<&str>,
    ) {
        self.con_el_foco(|| self.poner_sesiones(sesiones, activa, proyecto, confirmando));
    }

    fn poner_sesiones<'a>(
        &self,
        sesiones: impl Iterator<Item = &'a Terminal>,
        activa: &str,
        proyecto: &str,
        confirmando: Option<&str>,
    ) {
        self.vaciar();
        let dentro = fila(6, &[icono(trazos::ATRAS, 14).upcast_ref(), etiqueta(&t("Cabina"), &[]).upcast_ref()]);
        self.antes.append(&boton_con(&dentro, &["volver"], self.hacer(Accion::VerProyecto(proyecto.into()))));
        for sesion in sesiones {
            let nombre = recortada(&sesion.titulo, &[]);
            nombre.set_max_width_chars(24);
            // Con poco sitio encogen hasta aquí, para que se vea su aspa; luego, la barra se desplaza.
            nombre.set_width_chars(sesion.titulo.chars().count().min(12) as i32);
            let dentro = fila(8, &[luz(8, color_de_proyecto(&sesion.proyecto), true).upcast_ref(), nombre.upcast_ref()]);
            let ir = boton_con(&dentro, &["elegir"], self.hacer(Accion::VerTerminal(sesion.id.clone())));
            ir.set_widget_name(&format!("elegir-{}", sesion.id));
            let (titulo, accion) =
                ([("titulo", &sesion.titulo as &dyn std::fmt::Display)], self.hacer(Accion::Cerrar(sesion.id.clone())));
            let cerrar = if confirmando == Some(&sesion.id) {
                let cerrar = boton_con(&etiqueta(&t("¿Cerrar?"), &[]), &["cierre", "seguro"], accion);
                cerrar.set_tooltip_text(Some(&t_con("Confirmar el cierre de {titulo}", &titulo)));
                cerrar
            } else {
                boton_de_icono(trazos::ASPA, 12, &t_con("Cerrar {titulo}", &titulo), &["cierre"], accion)
            };
            cerrar.set_widget_name(&format!("cerrar-{}", sesion.id));
            // Con el ratón, el teclado se queda en la terminal: un espacio a destiempo no puede confirmar el cierre.
            cerrar.set_focus_on_click(false);
            cerrar.set_valign(gtk::Align::Center);
            let entera = fila(0, &[ir.upcast_ref(), cerrar.upcast_ref()]);
            entera.add_css_class("ficha-de-barra");
            entera.add_css_class("de-sesion");
            if sesion.id == activa {
                entera.add_css_class("elegida");
                self.llevar_a_la_vista(entera.upcast_ref(), sesion.id.clone());
            }
            let mut que = format!("{} · {}", sesion.titulo, sesion.proyecto);
            if !sesion.viva {
                entera.set_opacity(0.6);
                que += &format!(" ({})", t("terminada"));
            }
            ir.set_tooltip_text(Some(&que));
            self.navegacion.append(&entera);
        }
        let otra = t("Otra sesión del proyecto elegido");
        self.despues.append(&boton_de_icono(trazos::MAS, 14, &otra, &["de-puntos"], self.hacer(Accion::Nueva)));
    }

    /// Lo gastado con la herramienta de la sesión que se ve; en la cabina, nada.
    pub fn pintar_cuota(&self, de: Option<&CuotaDe>) {
        vaciar(&self.cuota);
        self.cuota.set_visible(de.is_some());
        let Some(CuotaDe { nombre, cuota, uso_5h }) = de else { return };
        let sobra = |pieza: &gtk::Widget| {
            self.cuota_entera.bind_property("visible", pieza, "visible").sync_create().build();
        };
        let de_quien = etiqueta(nombre_de_herramienta(nombre), &["menor"]);
        self.cuota_con_nombre.bind_property("visible", &de_quien, "visible").sync_create().build();
        self.cuota.append(&de_quien);
        self.cuota.set_tooltip_text(Some(nombre_de_herramienta(nombre)));
        let ventanas =
            cuota.as_ref().map_or([None, None], |Cuota { cinco_horas, semanal, .. }| [cinco_horas.as_ref(), semanal.as_ref()]);
        if ventanas.iter().all(Option::is_none) {
            if let Some(uso) = uso_5h {
                return self.cuota.append(&un_uso(uso, sobra));
            }
            let nada = etiqueta(&t("sin datos"), &["chico"]);
            let nota = cuota.as_ref().and_then(|cuota| cuota.nota.clone()).unwrap_or_else(|| t("Sin dato de la cuota"));
            nada.set_tooltip_text(Some(&nota));
            self.cuota.append(&nada);
        }
        let cada = [("5 h".to_string(), ORO, "cinco"), (t("semana"), VIOLETA, "semana")];
        for ((nombre, tono, clase), ventana) in cada.into_iter().zip(ventanas) {
            let Some(Ventana { porcentaje, reinicia }) = ventana else { continue };
            let alta = *porcentaje >= 85.0;
            let hora = glib::DateTime::from_unix_local(*reinicia as i64).map(|fecha| a_la_hora(&fecha)).unwrap_or_default();
            let uso = porcentaje.round();
            let gastado = barra(porcentaje / 100.0, 6, if alta { CORAL } else { tono }, 34);
            let reinicio = etiqueta(&hora, &["menor", "cifras"]);
            sobra(gastado.upcast_ref());
            sobra(reinicio.upcast_ref());
            let una = fila(
                8,
                &[
                    etiqueta(&nombre, &["negrita", if alta { "coral" } else { clase }]).upcast_ref(),
                    gastado.upcast_ref(),
                    etiqueta(&t_con("{uso} %", &[("uso", &uso)]), &["negrita", "cifras"]).upcast_ref(),
                    reinicio.upcast_ref(),
                ],
            );
            una.set_tooltip_text(Some(&format!(
                "{nombre}: {}",
                t_con("{uso} % usado · reinicia {hora}", &[("uso", &uso), ("hora", &hora)])
            )));
            una.set_valign(gtk::Align::Center);
            una.add_css_class("cuota");
            una.add_css_class(if alta { "alta" } else { clase });
            self.cuota.append(&una);
        }
    }

    /// Desde la cabina, el paso a las sesiones abiertas.
    pub fn pintar_acceso(&self, cuantas: usize, alguna_viva: bool) {
        vaciar(&self.acceso);
        self.acceso.set_visible(cuantas > 0);
        let texto = format!("{cuantas} {}", if cuantas == 1 { t("abierta") } else { t("abiertas") });
        let punto = luz(8, if alguna_viva { VERDE } else { TINTA_3 }, alguna_viva);
        let dentro = fila(8, &[punto.upcast_ref(), etiqueta(&texto, &[]).upcast_ref()]);
        let ir = boton_con(&dentro, &["acceso"], self.hacer(Accion::VerSesiones));
        ir.set_tooltip_text(Some(&t("Ir a las sesiones abiertas en el panel")));
        self.acceso.append(&ir);
    }
}

#[cfg(test)]
mod pruebas {
    use super::*;

    /// Lo más estrecha que puede ser la ventana en cada corte de `ventana.rs`, con la cuota puesta y una sesión abierta.
    /// Necesita pantalla: `cargo test -- --ignored`, dentro de una sesión gráfica.
    #[test]
    #[ignore]
    fn con_una_sesion_abierta_la_cabecera_cabe_en_cada_corte() {
        crate::piezas::cargar_letra();
        adw::init().unwrap();
        let estilo = gtk::CssProvider::new();
        estilo.load_from_string(include_str!("estilo.css"));
        let pantalla = gtk::gdk::Display::default().unwrap();
        gtk::style_context_add_provider_for_display(&pantalla, &estilo, gtk::STYLE_PROVIDER_PRIORITY_APPLICATION);
        let cabecera = Cabecera::nueva(&(std::rc::Rc::new(|_| {}) as Acciones));
        let sesion = r#"{"id": "a", "proyecto": "Faro", "sesion": null, "titulo": "Faro·2026-12-26", "herramienta": null,
            "viva": true, "codigo": null, "filas": 24, "columnas": 80}"#;
        let sesion: Terminal = serde_json::from_str(sesion).unwrap();
        cabecera.pintar_sesiones([&sesion].into_iter(), "a", "Faro", None);
        cabecera.salir.set_visible(true);
        let con_cuota = r#"{"nombre": "claude-code", "uso_5h": null, "cuota": {
            "cinco_horas": {"porcentaje": 100, "reinicia": 0}, "semanal": {"porcentaje": 100, "reinicia": 0}}}"#;
        let con_uso = r#"{"nombre": "opencode", "cuota": null,
            "uso_5h": {"tramos": [1, 2, 3, 4, 5, 6, 7, 8, 9, 10], "desde": 0, "tramo": 1800, "tokens": 123456, "coste": 12.34}}"#;
        for de in [con_cuota, con_uso] {
            cabecera.pintar_cuota(Some(&serde_json::from_str(de).unwrap()));
            let cortes =
                [(1536, true, true, true), (1431, false, true, true), (1241, false, false, true), (981, false, false, false)];
            for (corte, de_quien, entera, con_nombre) in cortes {
                cabecera.cuota_con_nombre.set_visible(de_quien);
                cabecera.cuota_entera.set_visible(entera);
                cabecera.nombre.set_visible(con_nombre);
                cabecera.buscador.set_width_chars(if con_nombre { 7 } else { 3 });
                let pide = cabecera.nodo.measure(gtk::Orientation::Horizontal, -1).0;
                assert!(pide + HUECO <= corte, "a {corte} px pide {pide} y no deja {HUECO}: {de}");
            }
        }
    }

    /// Lo que ocupan los tres botones de la ventana, que sin ella no salen.
    const HUECO: i32 = 100;
}
