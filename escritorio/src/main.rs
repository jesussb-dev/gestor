use std::path::Path;
use std::process::ExitCode;
use std::sync::atomic::Ordering;
use std::sync::Arc;

use adw::prelude::*;
use escritorio::encuentro::{conectar_o_arrancar, Opciones, Servidor, LANZADO};
use escritorio::idioma::t;
use escritorio::piezas::{boton, columna, etiqueta, parrafo};
use escritorio::recuerdo::{self, Recuerdo};
use escritorio::ventana::{montar, Accion, Acciones};
use gtk::{gdk, gio, glib};

const NOMBRE: &str = "io.github.jesussb_dev.ManAgents";

#[link(name = "fontconfig")]
extern "C" {
    fn FcConfigAppFontAddFile(configuracion: *mut std::ffi::c_void, fichero: *const std::ffi::c_char) -> std::ffi::c_int;
}

/// La letra va dentro del programa y fontconfig solo sabe leerla de un fichero. Si no se puede, se usa la del sistema.
fn cargar_letra() {
    const OUTFIT: &[u8] = include_bytes!("../recursos/outfit.ttf");
    let fichero = glib::user_cache_dir().join("managents").join("outfit.ttf");
    let igual = |fichero: &Path| std::fs::read(fichero).is_ok_and(|puesta| puesta == OUTFIT);
    if !igual(&fichero) {
        let _ = std::fs::create_dir_all(fichero.parent().unwrap());
        let _ = std::fs::write(&fichero, OUTFIT);
    }
    if let Ok(ruta) = std::ffi::CString::new(fichero.to_string_lossy().as_bytes()) {
        unsafe { FcConfigAppFontAddFile(std::ptr::null_mut(), ruta.as_ptr()) };
    }
}

/// En Wayland, GTK 4 deja las teclas muertas (´, `, ¨) al método de entrada del escritorio. KDE sin IBus ni Fcitx no tiene
/// ninguno, y «´a» llegaría como «a»: ahí las compone GTK. GNOME lleva el suyo.
fn falta_quien_componga(entorno: impl Fn(&str) -> Option<String>) -> bool {
    let puesto = |variable: &str| entorno(variable).is_some_and(|valor| !valor.is_empty());
    let en_gnome = entorno("XDG_CURRENT_DESKTOP").is_some_and(|escritorio| escritorio.contains("GNOME"));
    !en_gnome && !["GTK_IM_MODULE", "XMODIFIERS", "QT_IM_MODULE", "QT_IM_MODULES"].into_iter().any(puesto)
}

fn main() -> ExitCode {
    let argumentos: Vec<String> = std::env::args().skip(1).collect();
    let (demo, sin_escena) = (argumentos.iter().any(|a| a == "--demo"), argumentos.iter().any(|a| a == "--sin-escena"));
    if let Some(otro) = argumentos.iter().find(|a| !["--demo", "--sin-escena"].contains(&a.as_str())) {
        eprintln!("managents-escritorio: {otro}\nmanagents-escritorio [--demo] [--sin-escena]");
        return ExitCode::from(2);
    }
    // La que apagó la persona sigue apagada; con `--sin-escena`, solo esta vez.
    let sin_escena = sin_escena || Recuerdo::leer(&recuerdo::fichero(demo)).sin_escena;
    // Quién pinta la ventana se decide al arrancar. Con escena, OpenGL; sin ella, el procesador, que gasta la mitad de memoria.
    if std::env::var_os("GSK_RENDERER").is_none() {
        std::env::set_var("GSK_RENDERER", if sin_escena { "cairo" } else { "gl" });
    }
    if falta_quien_componga(|variable| std::env::var(variable).ok()) {
        std::env::set_var("GTK_IM_MODULE", "gtk-im-context-simple");
    }
    cargar_letra();
    let nombre = if demo { format!("{NOMBRE}.Demo") } else { NOMBRE.into() };
    let aplicacion = adw::Application::builder().application_id(nombre).build();
    aplicacion.connect_activate(move |aplicacion| {
        if let Some(ventana) = aplicacion.active_window() {
            return ventana.present();
        }
        abrir(aplicacion, Opciones { demo }, !sin_escena);
    });
    // Al parar el proceso o cerrar la sesión del equipo, se sale por el mismo sitio que con el aspa.
    let suya = aplicacion.clone();
    glib_unix::unix_signal_add_local(15, move || {
        suya.quit();
        glib::ControlFlow::Break
    });
    aplicacion.run_with_args(&["managents-escritorio"]);
    // La demostración es de esta ventana: se para con ella y borra su carpeta.
    let pid = LANZADO.load(Ordering::Relaxed);
    if demo && pid != 0 {
        let _ = std::process::Command::new("kill").arg(pid.to_string()).status();
    }
    ExitCode::SUCCESS
}

fn abrir(aplicacion: &adw::Application, opciones: Opciones, con_escena: bool) {
    adw::StyleManager::default().set_color_scheme(adw::ColorScheme::ForceDark);
    let estilo = gtk::CssProvider::new();
    estilo.connect_parsing_error(|_, donde, error| eprintln!("estilo.css: {}: {error}", donde.start_location().lines() + 1));
    estilo.load_from_string(include_str!("estilo.css"));
    if let Some(pantalla) = gdk::Display::default() {
        gtk::style_context_add_provider_for_display(&pantalla, &estilo, gtk::STYLE_PROVIDER_PRIORITY_APPLICATION);
    }
    let ventana = adw::ApplicationWindow::builder()
        .application(aplicacion)
        .title("ManAgents")
        .default_width(1440)
        .default_height(900)
        .build();
    ventana.present();
    empezar(ventana, opciones, con_escena);
}

/// Da con ManAgents y pone el contenido de la ventana; si no hay manera, dice por qué y deja volver a intentarlo.
fn empezar(ventana: adw::ApplicationWindow, opciones: Opciones, con_escena: bool) {
    let espera = columna(12, &[gtk::Spinner::builder().spinning(true).width_request(28).height_request(28).build().upcast_ref()]);
    espera.set_valign(gtk::Align::Center);
    ventana.set_content(Some(&con_cabecera(&espera)));
    let suyas = opciones.clone();
    glib::spawn_future_local(async move {
        let hecho = gio::spawn_blocking(move || conectar_o_arrancar(&suyas)).await;
        match hecho.unwrap_or_else(|_| Err(t("no ha dicho por qué"))) {
            Ok(Servidor { cliente, .. }) => {
                let acciones = montar(&ventana, Arc::new(cliente), opciones, con_escena);
                poner_ordenes(&ventana, &acciones);
            }
            Err(motivo) => {
                let texto = parrafo(&glib::markup_escape_text(&motivo), &["secundario"]);
                let suya = ventana.clone();
                let otra_vez = move || empezar(suya.clone(), opciones.clone(), con_escena);
                let otra_vez = boton(None, &t("Volver a intentarlo"), &["boton"], otra_vez);
                otra_vez.set_halign(gtk::Align::Start);
                let partes = [etiqueta("ManAgents", &["h3"]).upcast(), texto.upcast(), otra_vez.upcast::<gtk::Widget>()];
                let dicho = columna(12, &partes.each_ref());
                dicho.add_css_class("inicio");
                dicho.set_valign(gtk::Align::Center);
                dicho.set_halign(gtk::Align::Center);
                ventana.set_content(Some(&con_cabecera(&dicho)));
            }
        }
    });
}

fn con_cabecera(contenido: &gtk::Box) -> adw::ToolbarView {
    let vista = adw::ToolbarView::builder().content(contenido).build();
    vista.add_top_bar(&adw::HeaderBar::builder().title_widget(&gtk::Box::default()).build());
    vista
}

/// Lo que se le puede pedir desde fuera, con `gapplication action`: así se maneja en las pruebas y desde el lanzador.
fn poner_ordenes(ventana: &adw::ApplicationWindow, acciones: &Acciones) {
    let Some(aplicacion) = ventana.application() else { return };
    let con_texto = [
        ("ver-proyecto", Accion::VerProyecto as fn(String) -> Accion),
        ("reanudar", Accion::Reanudar),
        ("ver-cara", Accion::VerCara),
        ("ver-terminal", Accion::VerTerminal),
        ("cerrar", Accion::Cerrar),
        ("elegir-herramienta", Accion::ElegirHerramienta),
        ("buscar", Accion::Buscar),
        ("idioma", Accion::Idioma),
        ("escena", |cual| Accion::Escena(cual != "no")),
        ("arrancar-servicio", |id| Accion::MandarAlServicio { id, que: "arrancar" }),
        ("parar-servicio", |id| Accion::MandarAlServicio { id, que: "parar" }),
        ("leer-servicio", Accion::LeerServicio),
        ("leer-agente", |id| Accion::LeerAgente { id, informe: false }),
        ("leer-informe", |id| Accion::LeerAgente { id, informe: true }),
        ("parar-agente", |id| Accion::MandarAlAgente { id, que: "parar" }),
        ("conservar-agente", |id| Accion::MandarAlAgente { id, que: "conservar" }),
    ];
    for (nombre, hacer) in con_texto {
        let orden = gio::SimpleAction::new(nombre, Some(glib::VariantTy::STRING));
        let acciones = acciones.clone();
        orden.connect_activate(move |_, valor| {
            if let Some(texto) = valor.and_then(|valor| valor.get::<String>()) {
                acciones(hacer(texto));
            }
        });
        aplicacion.add_action(&orden);
    }
    let sin_texto = [
        ("nueva-sesion", Accion::Nueva),
        ("continuar", Accion::Continuar),
        ("en-konsole", Accion::EnKonsole(None)),
        ("cancelar-carga", Accion::CancelarCarga),
        ("ver-sesiones", Accion::VerSesiones),
        ("cerrar-la-vista", Accion::CerrarLaVista),
        ("ensanchar", Accion::Ensanchar),
        ("arrancar", Accion::Arrancar),
        ("archivar", Accion::Archivar),
        ("ver-archivadas", Accion::VerArchivadas),
        ("nuevo-proyecto", Accion::NuevoProyecto),
        ("borrar-proyecto", Accion::BorrarProyecto),
        ("reglas", Accion::Reglas),
        ("informes-guardados", Accion::InformesGuardados),
        ("salir", Accion::Salir),
    ];
    for (nombre, accion) in sin_texto {
        let orden = gio::SimpleAction::new(nombre, None);
        let acciones = acciones.clone();
        orden.connect_activate(move |_, _| acciones(accion.clone()));
        aplicacion.add_action(&orden);
    }
}

#[cfg(test)]
mod pruebas {
    use super::falta_quien_componga;

    #[test]
    fn las_tildes_las_compone_gtk_solo_si_no_hay_metodo_de_entrada() {
        let con = |suyas: &'static [(&str, &str)]| {
            falta_quien_componga(|variable| suyas.iter().find(|(una, _)| *una == variable).map(|(_, valor)| valor.to_string()))
        };
        assert!(con(&[("XDG_CURRENT_DESKTOP", "KDE")]));
        assert!(con(&[("XDG_CURRENT_DESKTOP", "KDE"), ("XMODIFIERS", "")]));
        assert!(!con(&[("XDG_CURRENT_DESKTOP", "KDE"), ("XMODIFIERS", "@im=fcitx")]));
        assert!(!con(&[("XDG_CURRENT_DESKTOP", "ubuntu:GNOME")]));
        assert!(!con(&[("GTK_IM_MODULE", "ibus")]));
    }
}
