//! La cabecera: el nombre, los proyectos (o, en el modo sesión, las sesiones abiertas), la cuota y los botones de la
//! ventana. Es también de donde se arrastra la ventana.

use gtk::glib;
use gtk::prelude::*;

use crate::datos::{Cuota, CuotaDe, Proyecto, Terminal, Ventana};
use crate::escena::color_de_proyecto;
use crate::idioma::{t, t_con};
use crate::piezas::{
    barra, boton_con, boton_de_icono, color, cuenta, etiqueta, fila, icono, luz, recortada, trazos, vaciar, Lienzo, CORAL, ORO,
    TINTA_3, VERDE, VIOLETA,
};
use crate::tiempo::a_la_hora;
use crate::ventana::{Accion, Acciones};

pub struct Cabecera {
    pub nodo: gtk::WindowHandle,
    navegacion: gtk::Box,
    cuota: gtk::Box,
    acceso: gtk::Box,
    /// Sacan las columnas cuando la ventana es estrecha y están plegadas.
    pub sacar_proyecto: gtk::Button,
    pub sacar_notas: gtk::Button,
    /// Lo que se quita con la ventana estrecha, para que quepan los proyectos.
    pub prescindibles: [gtk::Widget; 3],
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

impl Cabecera {
    pub fn nueva(acciones: &Acciones) -> Cabecera {
        let pendiente = || {
            let suyas = acciones.clone();
            move || suyas(Accion::Pendiente)
        };
        let nombre = etiqueta("ManAgents", &["marca"]);
        let marca = fila(8, &[estrella().upcast_ref(), nombre.upcast_ref()]);
        let navegacion = fila(6, &[]);
        navegacion.set_valign(gtk::Align::Center);
        let corrible = gtk::ScrolledWindow::builder()
            .child(&navegacion)
            .hscrollbar_policy(gtk::PolicyType::External)
            .vscrollbar_policy(gtk::PolicyType::Never)
            .hexpand(true)
            .build();
        let (cuota, acceso) = (fila(11, &[]), fila(0, &[]));
        let texto = recortada(&t("Tareas y sesiones"), &[]);
        let buscar = fila(8, &[icono(trazos::BUSCAR, 16).upcast_ref(), texto.upcast_ref()]);
        let buscar = boton_con(&buscar, &["buscador"], pendiente());

        buscar.set_tooltip_text(Some(&t("Buscar tareas y sesiones")));
        let codigo = crate::idioma::actual().idioma.to_uppercase();
        let idioma = boton_con(&etiqueta(&codigo, &["idioma"]), &["redondo"], pendiente());
        idioma.set_tooltip_text(Some(&t("Idioma")));
        idioma.child().unwrap().set_halign(gtk::Align::Center);
        let suyas = acciones.clone();
        let actualizar =
            boton_de_icono(trazos::ACTUALIZAR, 17, &t("Actualizar"), &["redondo"], move || suyas(Accion::Actualizar));
        let sacar_proyecto = boton_de_icono(trazos::MENU, 17, &t("Proyecto"), &["redondo"], || {});
        let sacar_notas = boton_de_icono(trazos::DOCUMENTO, 17, &t("Notas del proyecto"), &["redondo"], || {});
        let mandos = gtk::WindowControls::builder().side(gtk::PackType::End).valign(gtk::Align::Center).build();
        let de_la_cuota = fila(0, &[cuota.upcast_ref()]);
        let derecha = fila(
            9,
            &[
                de_la_cuota.upcast_ref(),
                acceso.upcast_ref(),
                buscar.upcast_ref(),
                idioma.upcast_ref(),
                actualizar.upcast_ref(),
                sacar_notas.upcast_ref(),
                mandos.upcast_ref(),
            ],
        );
        // Quien crece son los proyectos; lo de la derecha, a su tamaño.
        derecha.set_hexpand(false);
        let todo = fila(22, &[sacar_proyecto.upcast_ref(), marca.upcast_ref(), corrible.upcast_ref(), derecha.upcast_ref()]);
        todo.add_css_class("cabecera");
        let nodo = gtk::WindowHandle::builder().child(&todo).build();
        Cabecera {
            nodo,
            navegacion,
            cuota,
            acceso,
            sacar_proyecto,
            sacar_notas,
            prescindibles: [nombre.upcast(), texto.upcast(), de_la_cuota.upcast()],
            acciones: acciones.clone(),
        }
    }

    fn hacer(&self, accion: Accion) -> impl Fn() + 'static {
        let acciones = self.acciones.clone();
        move || acciones(accion.clone())
    }

    pub fn pintar_proyectos(&self, proyectos: &[Proyecto], elegido: Option<&str>) {
        vaciar(&self.navegacion);
        for proyecto in proyectos {
            let suya = if !proyecto.existe || !proyecto.tiene_ficha {
                etiqueta(&if proyecto.existe { t("sin ficha") } else { t("sin carpeta") }, &["sin-ficha"])
            } else {
                cuenta(proyecto.tareas_abiertas)
            };
            suya.set_valign(gtk::Align::Center);
            let astro = luz(8, color_de_proyecto(&proyecto.nombre), true);
            let dentro = fila(8, &[astro.upcast_ref(), etiqueta(&proyecto.nombre, &[]).upcast_ref(), suya.upcast_ref()]);
            let boton = boton_con(&dentro, &["ficha-de-barra"], self.hacer(Accion::VerProyecto(proyecto.nombre.clone())));
            if elegido == Some(&proyecto.nombre) {
                boton.add_css_class("elegida");
            }
            let resumen =
                if proyecto.resumen.is_empty() { t("Carpeta sin ficha en la bóveda") } else { proyecto.resumen.clone() };
            boton.set_tooltip_text(Some(&resumen));
            self.navegacion.append(&boton);
        }
        self.navegacion.append(&boton_de_icono(
            trazos::MAS,
            14,
            &t("Proyecto nuevo"),
            &["de-puntos"],
            self.hacer(Accion::Pendiente),
        ));
    }

    /// `proyecto`: el de la sesión que se ve, al que se vuelve.
    pub fn pintar_sesiones<'a>(&self, sesiones: impl Iterator<Item = &'a Terminal>, activa: &str, proyecto: &str) {
        vaciar(&self.navegacion);
        let dentro = fila(6, &[icono(trazos::ATRAS, 14).upcast_ref(), etiqueta(&t("Cabina"), &[]).upcast_ref()]);
        self.navegacion.append(&boton_con(&dentro, &["volver"], self.hacer(Accion::VerProyecto(proyecto.into()))));
        for sesion in sesiones {
            let nombre = recortada(&sesion.titulo, &[]);
            nombre.set_max_width_chars(24);
            nombre.set_width_chars(sesion.titulo.chars().count().min(12) as i32);
            let dentro = fila(8, &[luz(8, color_de_proyecto(&sesion.proyecto), true).upcast_ref(), nombre.upcast_ref()]);
            let ir = boton_con(&dentro, &["elegir"], self.hacer(Accion::VerTerminal(sesion.id.clone())));
            let rotulo = t_con("Cerrar {titulo}", &[("titulo", &sesion.titulo)]);
            let cerrar = boton_de_icono(trazos::ASPA, 12, &rotulo, &["cierre"], self.hacer(Accion::Cerrar(sesion.id.clone())));
            let entera = fila(0, &[ir.upcast_ref(), cerrar.upcast_ref()]);
            entera.add_css_class("ficha-de-barra");
            entera.add_css_class("de-sesion");
            if sesion.id == activa {
                entera.add_css_class("elegida");
            }
            if !sesion.viva {
                entera.set_opacity(0.6);
            }
            self.navegacion.append(&entera);
        }
        let otra = t("Otra sesión del proyecto elegido");
        self.navegacion.append(&boton_de_icono(trazos::MAS, 14, &otra, &["de-puntos"], self.hacer(Accion::Nueva)));
    }

    /// Lo gastado con la herramienta de la sesión que se ve; en la cabina, nada.
    pub fn pintar_cuota(&self, de: Option<&CuotaDe>) {
        vaciar(&self.cuota);
        self.cuota.set_visible(de.is_some());
        let Some(CuotaDe { nombre, cuota }) = de else { return };
        self.cuota.append(&etiqueta(nombre_de_herramienta(nombre), &["menor"]));
        let ventanas =
            cuota.as_ref().map_or([None, None], |Cuota { cinco_horas, semanal }| [cinco_horas.as_ref(), semanal.as_ref()]);
        if ventanas.iter().all(Option::is_none) {
            self.cuota.append(&etiqueta(&t("sin datos"), &["chico"]));
        }
        let cada = [("5 h".to_string(), ORO, "cinco"), (t("semana"), VIOLETA, "semana")];
        for ((nombre, tono, clase), ventana) in cada.into_iter().zip(ventanas) {
            let Some(Ventana { porcentaje, reinicia }) = ventana else { continue };
            let alta = *porcentaje >= 85.0;
            let hora = glib::DateTime::from_unix_local(*reinicia as i64).map(|fecha| a_la_hora(&fecha)).unwrap_or_default();
            let uso = porcentaje.round();
            let una = fila(
                8,
                &[
                    etiqueta(&nombre, &["negrita", if alta { "coral" } else { clase }]).upcast_ref(),
                    barra(porcentaje / 100.0, 6, if alta { CORAL } else { tono }, 34).upcast_ref(),
                    etiqueta(&t_con("{uso} %", &[("uso", &uso)]), &["negrita", "cifras"]).upcast_ref(),
                    etiqueta(&hora, &["menor", "cifras"]).upcast_ref(),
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
