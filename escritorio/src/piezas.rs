//! Piezas pequeñas que se repiten: texto, cajas, iconos de trazo y medidores.

use std::cell::{Cell, RefCell};

use gtk::prelude::*;
use gtk::subclass::prelude::*;
use gtk::{gdk, glib, graphene, gsk, pango};

pub fn etiqueta(texto: &str, clases: &[&str]) -> gtk::Label {
    gtk::Label::builder().label(texto).css_classes(clases.to_vec()).xalign(0.0).build()
}

/// Un texto que ocupa las líneas que necesite, con marcado de Pango (`md::en_linea`).
pub fn parrafo(marcado: &str, clases: &[&str]) -> gtk::Label {
    let hecha =
        gtk::Label::builder().css_classes(clases.to_vec()).xalign(0.0).wrap(true).wrap_mode(pango::WrapMode::WordChar).build();
    hecha.set_markup(marcado);
    hecha.set_natural_wrap_mode(gtk::NaturalWrapMode::None);
    hecha
}

/// Un texto de una línea que se corta con puntos si no cabe.
pub fn recortada(texto: &str, clases: &[&str]) -> gtk::Label {
    let hecha = etiqueta(texto, clases);
    hecha.set_ellipsize(pango::EllipsizeMode::End);
    hecha.set_tooltip_text(Some(texto));
    hecha
}

pub fn fila(hueco: i32, hijos: &[&gtk::Widget]) -> gtk::Box {
    caja(gtk::Orientation::Horizontal, hueco, hijos)
}

pub fn columna(hueco: i32, hijos: &[&gtk::Widget]) -> gtk::Box {
    caja(gtk::Orientation::Vertical, hueco, hijos)
}

fn caja(sentido: gtk::Orientation, hueco: i32, hijos: &[&gtk::Widget]) -> gtk::Box {
    let hecha = gtk::Box::new(sentido, hueco);
    hijos.iter().for_each(|hijo| hecha.append(*hijo));
    hecha
}

/// Un hueco que empuja lo que sigue hacia el final de la fila.
pub fn muelle() -> gtk::Box {
    gtk::Box::builder().hexpand(true).build()
}

pub fn boton(trazos: Option<&'static [&'static str]>, texto: &str, clases: &[&str], accion: impl Fn() + 'static) -> gtk::Button {
    let dentro = fila(7, &[]);
    dentro.set_halign(gtk::Align::Center);
    if let Some(trazos) = trazos {
        dentro.append(&icono(trazos, 15));
    }
    dentro.append(&etiqueta(texto, &[]));
    let hecho = gtk::Button::builder().child(&dentro).css_classes(clases.to_vec()).valign(gtk::Align::Center).build();
    hecho.connect_clicked(move |_| accion());
    hecho
}

/// Un botón que solo lleva icono: su rótulo es el del lector de pantalla y el que sale al pasar por encima.
pub fn boton_de_icono(trazos: &'static [&'static str], rotulo: &str, accion: impl Fn() + 'static) -> gtk::Button {
    let hecho = gtk::Button::builder().child(&icono(trazos, 16)).css_classes(["flat", "solo-icono"]).tooltip_text(rotulo).build();
    hecho.set_valign(gtk::Align::Center);
    hecho.update_property(&[gtk::accessible::Property::Label(rotulo)]);
    hecho.connect_clicked(move |_| accion());
    hecho
}

// ---------- Lo que se dibuja a mano ----------

type Dibujo = Box<dyn Fn(&gtk::Widget, &gtk::Snapshot, f32, f32)>;

mod propio {
    use super::*;

    #[derive(Default)]
    pub struct Lienzo {
        pub dibujo: RefCell<Option<Dibujo>>,
        pub lado: Cell<(i32, i32)>,
    }

    #[glib::object_subclass]
    impl ObjectSubclass for Lienzo {
        const NAME: &'static str = "ManAgentsLienzo";
        type Type = super::Lienzo;
        type ParentType = gtk::Widget;
    }

    impl ObjectImpl for Lienzo {}

    impl WidgetImpl for Lienzo {
        fn measure(&self, sentido: gtk::Orientation, _: i32) -> (i32, i32, i32, i32) {
            let (ancho, alto) = self.lado.get();
            let mide = if sentido == gtk::Orientation::Horizontal { ancho } else { alto };
            (mide, mide, -1, -1)
        }

        fn snapshot(&self, foto: &gtk::Snapshot) {
            let este = self.obj();
            if let Some(dibujo) = self.dibujo.borrow().as_ref() {
                dibujo(este.upcast_ref(), foto, este.width() as f32, este.height() as f32);
            }
        }
    }
}

glib::wrapper! {
    pub struct Lienzo(ObjectSubclass<propio::Lienzo>) @extends gtk::Widget, @implements gtk::Accessible, gtk::Buildable, gtk::ConstraintTarget;
}

impl Lienzo {
    pub fn nuevo(ancho: i32, alto: i32, dibujo: impl Fn(&gtk::Widget, &gtk::Snapshot, f32, f32) + 'static) -> Lienzo {
        let hecho: Lienzo = glib::Object::new();
        hecho.imp().lado.set((ancho, alto));
        hecho.imp().dibujo.replace(Some(Box::new(dibujo)));
        hecho.set_can_target(false);
        hecho
    }
}

pub fn color(hex: &str) -> gdk::RGBA {
    gdk::RGBA::parse(hex).expect("un color mal escrito")
}

pub fn con_alfa(color: &gdk::RGBA, alfa: f32) -> gdk::RGBA {
    gdk::RGBA::new(color.red(), color.green(), color.blue(), color.alpha() * alfa)
}

fn redondo(x: f32, y: f32, ancho: f32, alto: f32) -> gsk::RoundedRect {
    gsk::RoundedRect::from_rect(graphene::Rect::new(x, y, ancho.max(0.0), alto), alto.min(ancho.max(0.0)) / 2.0)
}

pub fn pintar_redondo(foto: &gtk::Snapshot, x: f32, y: f32, ancho: f32, alto: f32, color: &gdk::RGBA) {
    foto.push_rounded_clip(&redondo(x, y, ancho, alto));
    foto.append_color(color, &graphene::Rect::new(x, y, ancho.max(0.0), alto));
    foto.pop();
}

/// Icono de trazo sobre una cuadrícula de 24, del color del texto que lo rodea.
pub fn icono(trazos: &'static [&'static str], lado: i32) -> Lienzo {
    let trazados: Vec<gsk::Path> = trazos.iter().filter_map(|d| gsk::Path::parse(d).ok()).collect();
    let pluma = gsk::Stroke::new(1.9);
    pluma.set_line_cap(gsk::LineCap::Round);
    pluma.set_line_join(gsk::LineJoin::Round);
    let hecho = Lienzo::nuevo(lado, lado, move |este, foto, ancho, alto| {
        let escala = ancho.min(alto) / 24.0;
        foto.translate(&graphene::Point::new((ancho - 24.0 * escala) / 2.0, (alto - 24.0 * escala) / 2.0));
        foto.scale(escala, escala);
        trazados.iter().for_each(|trazo| foto.append_stroke(trazo, &pluma, &este.color()));
    });
    hecho.set_valign(gtk::Align::Center);
    hecho
}

/// Una luz: con resplandor si está encendida.
pub fn luz(tono: &str, encendida: bool) -> Lienzo {
    let tono = color(tono);
    let hecha = Lienzo::nuevo(16, 16, move |_, foto, ancho, alto| {
        let (x, y) = (ancho / 2.0, alto / 2.0);
        if encendida {
            for (radio, alfa) in [(7.0, 0.10), (5.5, 0.18)] {
                pintar_redondo(foto, x - radio, y - radio, 2.0 * radio, 2.0 * radio, &con_alfa(&tono, alfa));
            }
        }
        pintar_redondo(foto, x - 4.0, y - 4.0, 8.0, 8.0, &tono);
    });
    hecha.set_valign(gtk::Align::Center);
    hecha
}

/// Barra de contexto con la raya del umbral. `lleno` y `umbral`, de 0 a 1.
pub fn medidor(lleno: f64, umbral: f64, pesada: bool) -> Lienzo {
    let tono = color(if pesada { CORAL } else { VERDE });
    let hecho = Lienzo::nuevo(90, 14, move |_, foto, ancho, alto| {
        let (y, grueso) = (alto / 2.0 - 3.0, 6.0);
        pintar_redondo(foto, 0.0, y, ancho, grueso, &con_alfa(&color(NIEBLA), 0.16));
        if lleno > 0.0 {
            pintar_redondo(foto, 0.0, y, (ancho * lleno.min(1.0) as f32).max(grueso), grueso, &tono);
        }
        pintar_redondo(foto, (ancho * umbral as f32).round() - 1.0, 0.0, 2.0, alto, &color(ORO));
    });
    hecho.set_valign(gtk::Align::Center);
    hecho
}

pub const NIEBLA: &str = "#a8b8ff";
pub const TINTA: &str = "#eef1ff";
pub const TINTA_2: &str = "#c4cdf0";
pub const TINTA_3: &str = "#98a4ce";
pub const ORO: &str = "#f2c14e";
pub const VERDE: &str = "#5cc8b8";
pub const CORAL: &str = "#ff6b4a";
pub const ENLACE: &str = "#a9c4ff";
pub const VIOLETA: &str = "#9b8cff";

/// Los mismos trazos que usa la web (`managents/web/app.js` y `sesion.js`).
pub mod trazos {
    pub const MAS: &[&str] = &["M12 5v14", "M5 12h14"];
    pub const ASPA: &[&str] = &["M6 6l12 12", "M18 6L6 18"];
    pub const FUERA: &[&str] = &["M14 4h6v6", "M20 4l-9 9", "M18 14v4a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h4"];
    pub const ENSANCHAR: &[&str] = &["M14 4h6v6", "M20 4l-7 7", "M10 20H4v-6", "M4 20l7-7"];
    pub const HECHO: &[&str] = &["M9 11l3 3 8-8", "M20 12v6a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h9"];
    pub const RAMA: &[&str] =
        &["M6 4v10", "M18 8a2 2 0 1 0 0-4 2 2 0 0 0 0 4z", "M6 20a2 2 0 1 0 0-4 2 2 0 0 0 0 4z", "M18 8c0 5-6 4-11 8"];
    pub const RELOJ: &[&str] = &["M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z", "M12 7v5l3 2"];
    pub const CARPETA: &[&str] = &["M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"];
    pub const BRUJULA: &[&str] = &["M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z", "M15.500 8.500l-2 5-5 2 2-5z"];
    pub const LIBRO: &[&str] = &["M5 4h11a3 3 0 0 1 3 3v13H8a3 3 0 0 1-3-3z", "M5 17a3 3 0 0 1 3-3h11"];
    pub const DOCUMENTO: &[&str] = &["M6 3h8l4 4v14H6z", "M14 3v4h4", "M9 12h6", "M9 16h6"];
    pub const ARRANCAR: &[&str] = &["M7 5l12 7-12 7z"];
    pub const AGENTE: &[&str] = &[
        "M7 9h10a2 2 0 0 1 2 2v6a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2v-6a2 2 0 0 1 2-2z",
        "M12 5v4",
        "M9.500 13.500v1",
        "M14.500 13.500v1",
    ];
    pub const MENU: &[&str] = &["M5 7h14", "M5 12h14", "M5 17h14"];
    pub const FLECHA: &[&str] = &["M5 12h14", "M13 6l6 6-6 6"];
}
