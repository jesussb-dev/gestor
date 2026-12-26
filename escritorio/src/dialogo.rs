//! Las ventanas que se abren encima: un título, un cuerpo que se desplaza si no cabe y un pie que queda a la vista.

use adw::prelude::*;
use gtk::glib;
use gtk::subclass::prelude::ObjectSubclassIsExt;

use crate::idioma::t;
use crate::piezas::{boton, boton_con, columna, etiqueta, fila, icono, parrafo, trazos, vaciar};
use crate::ventana::{Accion, Acciones};

#[derive(Clone)]
pub struct Dialogo {
    pub nodo: adw::Dialog,
    pub titulo: gtk::Label,
    /// Entre el título y el cuerpo, para lo que no se desplaza.
    pub nav: gtk::Box,
    pub desplaza: gtk::ScrolledWindow,
    pub cuerpo: gtk::Box,
    pub pie: gtk::Box,
}

impl Dialogo {
    pub fn nuevo(titulo: &str, ancho: i32) -> Dialogo {
        Dialogo::de_alto(titulo, ancho, 0)
    }

    /// Una que no baja de ese alto, si cabe: lo que enseña cambia, y si no iría dando saltos.
    pub fn de_alto(titulo: &str, ancho: i32, alto: i32) -> Dialogo {
        let encabeza = parrafo(&glib::markup_escape_text(titulo), &["h3", "titulo-de-dialogo"]);
        let (cuerpo, pie) = (columna(0, &[]), columna(12, &[]));
        cuerpo.add_css_class("cuerpo-de-dialogo");
        pie.add_css_class("pie-de-dialogo");
        let desplaza = gtk::ScrolledWindow::builder()
            .child(&cuerpo)
            .hscrollbar_policy(gtk::PolicyType::Never)
            .propagate_natural_height(true)
            .vexpand(true)
            .build();
        let nav = fila(8, &[]);
        nav.add_css_class("nav-de-dialogo");
        nav.set_visible(false);
        let todo = columna(0, &[encabeza.upcast_ref(), nav.upcast_ref(), desplaza.upcast_ref(), pie.upcast_ref()]);
        // Crece con lo que lleva dentro: si no, el motivo de un fallo quedaría debajo del pie, sin verse.
        let nodo = adw::Dialog::builder().title(titulo).follows_content_size(true).child(&de_ancho(&todo, ancho, alto)).build();
        Dialogo { nodo, titulo: encabeza, nav, desplaza, cuerpo, pie }
    }

    /// Quita lo que hay en el cuerpo para poner otra cosa. Antes suelta el teclado: si lo tenía un botón que se va, la
    /// ventana lo sigue teniendo por suyo y lo siguiente que lo pide no lo coge.
    pub fn vaciar(&self) {
        if let Some(raiz) = self.nodo.root() {
            raiz.set_focus(None::<&gtk::Widget>);
        }
        vaciar(&self.cuerpo);
    }

    /// Los botones del pie, a la derecha.
    pub fn botones(&self, botones: &[&gtk::Button]) {
        vaciar(&self.pie);
        let suyos = fila(8, &[]);
        suyos.set_halign(gtk::Align::End);
        botones.iter().for_each(|boton| suyos.append(*boton));
        self.pie.append(&suyos);
    }

    pub fn boton_de_cerrar(&self, texto: &str) -> gtk::Button {
        let suyo = self.nodo.downgrade();
        boton(None, texto, &["boton"], move || {
            if let Some(dialogo) = suyo.upgrade() {
                dialogo.close();
            }
        })
    }
}

/// Pide un ancho, pero se conforma con menos si la ventana es más estrecha. El alto, el que haga falta con el ancho que toque.
mod de_ancho {
    use std::cell::Cell;

    use gtk::glib;
    use gtk::prelude::*;
    use gtk::subclass::prelude::*;

    #[derive(Default)]
    pub struct DeAncho {
        pub ancho: Cell<i32>,
        pub alto: Cell<i32>,
    }

    #[glib::object_subclass]
    impl ObjectSubclass for DeAncho {
        const NAME: &'static str = "ManAgentsDeAncho";
        type Type = super::DeAncho;
        type ParentType = gtk::LayoutManager;
    }

    impl ObjectImpl for DeAncho {}

    impl LayoutManagerImpl for DeAncho {
        fn request_mode(&self, _: &gtk::Widget) -> gtk::SizeRequestMode {
            gtk::SizeRequestMode::HeightForWidth
        }

        fn measure(&self, de: &gtk::Widget, sentido: gtk::Orientation, para: i32) -> (i32, i32, i32, i32) {
            let Some(dentro) = de.first_child() else { return (0, 0, -1, -1) };
            let ancho = self.ancho.get();
            if sentido == gtk::Orientation::Horizontal {
                let minimo = dentro.measure(sentido, -1).0;
                return (minimo, minimo.max(ancho), -1, -1);
            }
            let (minimo, natural, ..) = dentro.measure(sentido, if para < 0 { ancho } else { para });
            (minimo, natural.max(self.alto.get()), -1, -1)
        }

        fn allocate(&self, de: &gtk::Widget, ancho: i32, alto: i32, base: i32) {
            if let Some(dentro) = de.first_child() {
                dentro.allocate(ancho, alto, base, None);
            }
        }
    }
}

glib::wrapper! {
    pub struct DeAncho(ObjectSubclass<de_ancho::DeAncho>) @extends gtk::LayoutManager;
}

fn de_ancho(dentro: &gtk::Box, ancho: i32, alto: i32) -> gtk::Box {
    let (hecho, reparto) = (columna(0, &[dentro.upcast_ref()]), glib::Object::new::<DeAncho>());
    reparto.imp().ancho.set(ancho);
    reparto.imp().alto.set(alto);
    hecho.set_layout_manager(Some(reparto));
    hecho
}

/// Un campo de una línea con su rótulo encima.
pub fn campo(rotulo: &gtk::Label, tope: i32) -> (gtk::Box, gtk::Entry) {
    let campo = gtk::Entry::builder().max_length(tope).activates_default(true).css_classes(["campo"]).build();
    rotulo.set_mnemonic_widget(Some(&campo));
    (columna(6, &[rotulo.upcast_ref(), campo.upcast_ref()]), campo)
}

/// Dónde se dice por qué no se ha podido.
pub fn hueco_de_error() -> gtk::Label {
    let hecho = parrafo("", &["texto", "coral"]);
    hecho.set_visible(false);
    hecho
}

pub fn decir(hueco: &gtk::Label, motivo: Option<&str>) {
    hueco.set_text(motivo.unwrap_or_default());
    hueco.set_visible(motivo.is_some());
}

/// Una orden de la terminal, para seleccionarla o copiarla entera.
pub fn orden(texto: &str, acciones: &Acciones) -> gtk::Box {
    let letra = etiqueta(texto, &["mono", "orden"]);
    letra.set_wrap(true);
    letra.set_wrap_mode(gtk::pango::WrapMode::WordChar);
    letra.set_selectable(true);
    let hecha = fila(6, &[letra.upcast_ref(), copiar(texto, acciones).upcast_ref()]);
    hecha.set_halign(gtk::Align::Start);
    hecha
}

pub fn copiar(texto: &str, acciones: &Acciones) -> gtk::Button {
    let (suyas, suyo) = (acciones.clone(), texto.to_string());
    let dentro = fila(4, &[icono(trazos::COPIAR, 12).upcast_ref(), etiqueta(&t("Copiar"), &[]).upcast_ref()]);
    boton_con(&dentro, &["boton", "de-copiar"], move || suyas(Accion::Copiar(suyo.clone())))
}
