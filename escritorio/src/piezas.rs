//! Piezas pequeñas que se repiten: texto, cajas, iconos de trazo y medidores.

use std::cell::{Cell, RefCell};
use std::rc::Rc;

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
    let dentro = fila(6, &[]);
    dentro.set_halign(gtk::Align::Center);
    if let Some(trazos) = trazos {
        dentro.append(&icono(trazos, 13));
    }
    dentro.append(&etiqueta(texto, &[]));
    boton_con(&dentro, clases, accion)
}

pub fn boton_con(dentro: &impl IsA<gtk::Widget>, clases: &[&str], accion: impl Fn() + 'static) -> gtk::Button {
    let hecho = gtk::Button::builder().child(dentro).css_classes(clases.to_vec()).valign(gtk::Align::Center).build();
    hecho.connect_clicked(move |_| accion());
    hecho
}

/// Un botón que solo lleva icono: su rótulo es el del lector de pantalla y el que sale al pasar por encima.
pub fn boton_de_icono(
    trazos: &'static [&'static str],
    lado: i32,
    rotulo: &str,
    clases: &[&str],
    accion: impl Fn() + 'static,
) -> gtk::Button {
    let dentro = icono(trazos, lado);
    dentro.set_halign(gtk::Align::Center);
    let hecho = boton_con(&dentro, clases, accion);
    hecho.set_tooltip_text(Some(rotulo));
    hecho.update_property(&[gtk::accessible::Property::Label(rotulo)]);
    hecho
}

/// La cuenta que acompaña a un título.
pub fn cuenta(n: impl std::fmt::Display) -> gtk::Label {
    let hecha = etiqueta(&n.to_string(), &["cuenta"]);
    hecha.set_valign(gtk::Align::Center);
    hecha
}

pub fn vaciar(caja: &impl IsA<gtk::Widget>) {
    while let Some(hijo) = caja.first_child() {
        hijo.unparent();
    }
}

/// El primero que se llame así (`set_widget_name`), él o uno de dentro.
pub fn buscar_por_nombre(donde: &gtk::Widget, nombre: &str) -> Option<gtk::Widget> {
    if donde.widget_name() == nombre {
        return Some(donde.clone());
    }
    let hijos = std::iter::successors(donde.first_child(), |hijo| hijo.next_sibling());
    hijos.into_iter().find_map(|hijo| buscar_por_nombre(&hijo, nombre))
}

/// Da el teclado a lo que se llame así, sin que la columna se mueva: recién puesto aún no tiene sitio, y se iría arriba a
/// buscarlo.
pub fn dar_el_teclado(donde: &impl IsA<gtk::Widget>, nombre: &str) -> bool {
    let Some(suyo) = buscar_por_nombre(donde.upcast_ref(), nombre) else { return false };
    let vista = suyo.ancestor(gtk::Viewport::static_type()).and_downcast::<gtk::Viewport>();
    vista.iter().for_each(|vista| vista.set_scroll_to_focus(false));
    let dado = suyo.grab_focus();
    vista.iter().for_each(|vista| vista.set_scroll_to_focus(true));
    dado
}

/// Lleva a la vista algo recién puesto, que hasta dentro de un momento no tiene sitio.
pub fn llevar_a_la_vista(que: &impl IsA<gtk::Widget>) {
    let que = que.upcast_ref::<gtk::Widget>().downgrade();
    glib::timeout_add_local_once(std::time::Duration::from_millis(60), move || {
        let Some(que) = que.upgrade() else { return };
        if let Some(vista) = que.ancestor(gtk::Viewport::static_type()).and_downcast::<gtk::Viewport>() {
            vista.scroll_to(&que, None);
        }
    });
}

/// Vuelve a pintar lo de dentro sin que se pierda el teclado: lo tiene después lo que se llame como lo que lo tenía.
pub fn sin_perder_el_teclado(nodo: &impl IsA<gtk::Widget>, pintar: impl FnOnce()) -> Option<glib::GString> {
    let foco = nodo.root().and_then(|raiz| raiz.focus()).filter(|foco| foco.is_ancestor(nodo));
    // Lo que no tiene nombre propio lleva el de su clase, que lo tienen muchos.
    let foco = foco.map(|foco| (foco.widget_name(), foco.type_().name())).filter(|(nombre, clase)| nombre != clase);
    let foco = foco.map(|(nombre, _)| nombre);
    pintar();
    foco.filter(|foco| !dar_el_teclado(nodo, foco))
}

/// Baja un widget lo que le toca respecto al de encima.
pub fn bajado<W: IsA<gtk::Widget>>(hueco: i32, widget: W) -> W {
    widget.set_margin_top(hueco);
    widget
}

/// Un texto con pastillas («auto», «por revisar») detrás de la última palabra, como si fueran una más.
pub fn con_pastillas(marcado: &str, clases: &[&str], pastillas: &[(String, &'static str)]) -> gtk::Widget {
    let mut entero = marcado.to_string();
    for (texto, tono) in pastillas {
        // Los espacios que no cortan son el margen de dentro: la pastilla no se parte.
        entero += &format!("  <span size='11.2pt' color='{tono}'>\u{a0}{}\u{a0}</span>", texto.replace(' ', "\u{a0}"));
    }
    let letra = parrafo(&entero, clases);
    if pastillas.is_empty() {
        return letra.upcast();
    }
    let (suya, pastillas) = (letra.clone(), pastillas.to_vec());
    let marcos = Lienzo::nuevo(0, 0, move |_, foto, _, _| {
        let (trazado, (dx, dy)) = (suya.layout(), suya.layout_offsets());
        let mut hasta = suya.text().len();
        for (texto, tono) in pastillas.iter().rev() {
            let desde = hasta - texto.replace(' ', "\u{a0}").len() - 4;
            let (a, b) = (trazado.index_to_pos(desde as i32), trazado.index_to_pos(hasta as i32));
            let en = |n: i32| n as f32 / pango::SCALE as f32;
            let (x, ancho) = (en(a.x()) + dx as f32 - 1.0, en(b.x() - a.x()) + 2.0);
            let marco = redondo(x, en(a.y()) + dy as f32 + (en(a.height()) - 21.0) / 2.0 + 0.5, ancho, 21.0);
            foto.append_border(&marco, &[1.0; 4], &[color(tono); 4]);
            hasta = desde - 2;
        }
    });
    let hecho = gtk::Overlay::builder().child(&letra).build();
    hecho.add_overlay(&marcos);
    hecho.upcast()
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

/// El ajuste de «reducir movimiento», que GTK tiene desde la 4.22; antes solo había el de las animaciones.
const REDUCIR: &str = "gtk-interface-reduced-motion";

/// Si la persona no ha pedido al escritorio que las cosas se estén quietas.
pub fn con_movimiento(donde: &impl IsA<gtk::Widget>) -> bool {
    let ajustes = donde.settings();
    let reducir = ajustes.find_property(REDUCIR).map(|_| ajustes.property_value(REDUCIR));
    let reducir = reducir.and_then(|valor| glib::EnumValue::from_value(&valor).map(|(_, elegido)| elegido.value() == 1));
    ajustes.is_gtk_enable_animations() && !reducir.unwrap_or(false)
}

/// Llama a `paso` en cada cuadro de la pantalla, con los segundos desde el anterior. Con «reducir movimiento» lo llama una
/// vez con `None` (todo a su sitio, y quieto) y se para; también se para, sin más, mientras `area` o su ventana no se ven.
pub fn dar_cuerda(area: &impl IsA<gtk::Widget>, paso: impl Fn(Option<f32>) + 'static) {
    let (paso, tic) = (Rc::new(paso), Rc::new(RefCell::new(None::<gtk::TickCallbackId>)));
    let decidir = Rc::new(move |area: &gtk::Widget| {
        let con_movimiento = con_movimiento(area);
        let a_la_vista = area.root().and_downcast::<gtk::Window>().is_some_and(|ventana| !ventana.is_suspended());
        if area.is_mapped() && !con_movimiento {
            paso(None);
        }
        let corre = area.is_mapped() && con_movimiento && a_la_vista;
        if !corre {
            if let Some(tic) = tic.take() {
                tic.remove();
            }
        } else if tic.borrow().is_none() {
            let (paso, antes) = (paso.clone(), Cell::new(None::<i64>));
            let suyo = area.add_tick_callback(move |_, reloj| {
                let va = reloj.frame_time();
                paso(Some(antes.replace(Some(va)).map_or(0.0, |previo| (va - previo) as f32 / 1e6)));
                glib::ControlFlow::Continue
            });
            tic.replace(Some(suyo));
        }
    });
    // Se atiende a los ajustes y a la ventana solo mientras se ve: a las dos les sobrevive.
    let atento: Rc<RefCell<Vec<(glib::Object, glib::SignalHandlerId)>>> = Rc::default();
    let (suyo, suyos) = (decidir.clone(), atento.clone());
    area.as_ref().connect_map(move |area| {
        let (cambia, este) = (suyo.clone(), area.downgrade());
        let cambia = Rc::new(move || {
            if let Some(este) = este.upgrade() {
                cambia(&este);
            }
        });
        for ajuste in ["gtk-enable-animations", REDUCIR] {
            let (otra, ajustes) = (cambia.clone(), area.settings());
            let id = ajustes.connect_notify_local(Some(ajuste), move |_, _| otra());
            suyos.borrow_mut().push((ajustes.upcast(), id));
        }
        if let Some(ventana) = area.root().and_downcast::<gtk::Window>() {
            let id = ventana.connect_suspended_notify(move |_| cambia());
            suyos.borrow_mut().push((ventana.upcast(), id));
        }
        suyo(area);
    });
    area.as_ref().connect_unmap(move |area| {
        atento.take().into_iter().for_each(|(quien, id)| quien.disconnect(id));
        decidir(area);
    });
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

fn resplandor(foto: &gtk::Snapshot, forma: &gsk::RoundedRect, tono: &gdk::RGBA, alfa: f32, radio: f32) {
    foto.append_outset_shadow(forma, &con_alfa(tono, alfa), 0.0, 0.0, 0.0, radio);
}

/// De un tono casi apagado a encendido, dentro de una forma redonda.
fn degradado(foto: &gtk::Snapshot, forma: &gsk::RoundedRect, desde: &gdk::RGBA, hasta: &gdk::RGBA, vertical: bool) {
    let caja = forma.bounds();
    let (a, b) = if vertical { (caja.top_left(), caja.bottom_left()) } else { (caja.top_left(), caja.top_right()) };
    foto.push_rounded_clip(forma);
    foto.append_linear_gradient(caja, &a, &b, &[gsk::ColorStop::new(0.0, *desde), gsk::ColorStop::new(1.0, *hasta)]);
    foto.pop();
}

/// Un punto de luz de ese lado: con resplandor si está encendido.
pub fn luz(lado: i32, tono: &str, encendida: bool) -> Lienzo {
    let tono = color(tono);
    let hecha = Lienzo::nuevo(lado, lado, move |_, foto, ancho, alto| {
        let lado = lado as f32;
        let forma = redondo((ancho - lado) / 2.0, (alto - lado) / 2.0, lado, lado);
        if encendida {
            resplandor(foto, &forma, &tono, 0.95, 9.0);
        }
        foto.push_rounded_clip(&forma);
        foto.append_color(&tono, forma.bounds());
        foto.pop();
    });
    hecha.set_valign(gtk::Align::Center);
    hecha
}

/// El rombo dorado que va delante de los títulos.
pub fn rombo(lado: f32) -> Lienzo {
    let hecho = Lienzo::nuevo(9, 9, move |_, foto, ancho, alto| {
        foto.translate(&graphene::Point::new(ancho / 2.0, alto / 2.0));
        foto.rotate(45.0);
        let caja = graphene::Rect::new(-lado / 2.0, -lado / 2.0, lado, lado);
        resplandor(foto, &gsk::RoundedRect::from_rect(caja, 0.0), &color(ORO), 0.7, 10.0);
        foto.append_color(&color(ORO), &caja);
    });
    hecho.set_valign(gtk::Align::Center);
    hecho
}

/// La línea que va del título de un grupo al borde.
pub fn raya_dorada() -> Lienzo {
    let hecha = Lienzo::nuevo(8, 1, |_, foto, ancho, alto| {
        let forma = gsk::RoundedRect::from_rect(graphene::Rect::new(0.0, 0.0, ancho, alto), 0.0);
        degradado(foto, &forma, &con_alfa(&color(ORO), 0.45), &con_alfa(&color(NIEBLA), 0.12), false);
    });
    hecha.set_hexpand(true);
    hecha.set_valign(gtk::Align::Center);
    hecha
}

/// La franja de la izquierda de una sesión: de su color arriba, apagada abajo.
pub fn franja(tono: &str, encendida: bool) -> Lienzo {
    let tono = color(tono);
    let hecha = Lienzo::nuevo(4, 34, move |_, foto, ancho, alto| {
        let forma = redondo(0.0, 0.0, ancho, alto);
        if encendida {
            resplandor(foto, &forma, &tono, 0.6, 10.0);
        }
        degradado(foto, &forma, &tono, &con_alfa(&tono, 0.2), true);
    });
    hecha.set_vexpand(true);
    hecha
}

/// Barra de contexto con la raya del umbral. `lleno` y `umbral`, de 0 a 1.
pub fn medidor(lleno: f64, umbral: f64, pesada: bool) -> Lienzo {
    let tono = color(if pesada { CORAL } else { VERDE });
    let hecho = Lienzo::nuevo(60, 16, move |_, foto, ancho, _| {
        pintar_redondo(foto, 0.0, 4.0, ancho, 8.0, &con_alfa(&color(NIEBLA), 0.15));
        if lleno > 0.0 {
            let forma = redondo(0.0, 4.0, ancho * lleno.clamp(0.015, 1.0) as f32, 8.0);
            resplandor(foto, &forma, &tono, 0.5, 12.0);
            degradado(foto, &forma, &con_alfa(&tono, 0.45), &tono, false);
        }
        let raya = redondo((ancho * umbral as f32).round() - 1.0, 0.0, 2.0, 16.0);
        resplandor(foto, &raya, &color(ORO), 0.8, 6.0);
        pintar_redondo(foto, raya.bounds().x(), 0.0, 2.0, 16.0, &color(ORO));
    });
    hecho.set_valign(gtk::Align::Center);
    hecho.set_hexpand(true);
    hecho
}

/// Una barra que se llena de dorado.
pub fn barra(lleno: f64, alto: i32, tono: &str, ancho: i32) -> Lienzo {
    let tono = color(tono);
    let hecha = Lienzo::nuevo(ancho, alto, move |_, foto, ancho, alto| {
        pintar_redondo(foto, 0.0, 0.0, ancho, alto, &con_alfa(&color(NIEBLA), 0.15));
        degradado(foto, &redondo(0.0, 0.0, ancho * lleno.clamp(0.0, 1.0) as f32, alto), &con_alfa(&tono, 0.5), &tono, false);
    });
    hecha.set_valign(gtk::Align::Center);
    hecha
}

/// Cuántas sesiones de todas pasan del umbral.
pub fn rosco(parte: usize, total: usize) -> Lienzo {
    let hecho = Lienzo::nuevo(46, 46, move |_, foto, ancho, _| {
        let c = foto.append_cairo(&graphene::Rect::new(0.0, 0.0, ancho, 46.0));
        let vuelta = std::f64::consts::TAU;
        let arco = |tono: &str, alfa: f32, hasta: f64| {
            let k = con_alfa(&color(tono), alfa);
            c.set_source_rgba(k.red() as f64, k.green() as f64, k.blue() as f64, k.alpha() as f64);
            c.set_line_width(5.75);
            c.arc(23.0, 23.0, 17.25, -vuelta / 4.0, vuelta * (hasta - 0.25));
            let _ = c.stroke();
        };
        arco(if total > 0 { VERDE } else { NIEBLA }, if total > 0 { 1.0 } else { 0.2 }, 1.0);
        if parte > 0 {
            arco(CORAL, 1.0, parte as f64 / total as f64);
        }
    });
    hecho.set_valign(gtk::Align::Center);
    hecho
}

/// Lo que ha costado cada sesión, de la más antigua a la más reciente: su altura (de 0 a 1) y si pasa del umbral.
pub fn columnas_de_coste(alturas: Vec<(f64, bool)>) -> Lienzo {
    let hechas = Lienzo::nuevo(60, 41, move |_, foto, ancho, alto| {
        let hueco = if alturas.len() > 20 { 1.0 } else { 3.75 };
        let una = ((ancho + hueco) / alturas.len().max(1) as f32 - hueco).max(1.0);
        for (i, (altura, pesada)) in alturas.iter().enumerate() {
            let (tono, mide) = (color(if *pesada { CORAL } else { VERDE }), alto * altura.max(0.05) as f32);
            let caja = graphene::Rect::new(i as f32 * (una + hueco), alto - mide, una, mide);
            let (punta, recta) = (graphene::Size::new(4.0f32.min(una / 2.0), 4.0), graphene::Size::zero());
            degradado(foto, &gsk::RoundedRect::new(caja, punta, punta, recta, recta), &tono, &con_alfa(&tono, 0.4), true);
        }
    });
    hechas.set_valign(gtk::Align::End);
    hechas
}

/// Lo usado en cada tramo, por la raíz de sus tokens frente al mayor: con una escala lineal, un pico deja los demás como puntos.
pub fn columnas_de_uso(tramos: &[u64]) -> Lienzo {
    let mayor = tramos.iter().copied().max().unwrap_or(0).max(1) as f64;
    let alturas: Vec<f32> =
        tramos.iter().map(|n| if *n == 0 { 0.0 } else { (*n as f64 / mayor).sqrt().max(0.2) as f32 }).collect();
    let hechas = Lienzo::nuevo(6 * alturas.len() as i32 - 2, 17, move |_, foto, _, alto| {
        for (i, altura) in alturas.iter().enumerate() {
            let (tono, mide) = if *altura > 0.0 { (color(ORO), alto * altura) } else { (con_alfa(&color(NIEBLA), 0.2), 2.0) };
            foto.append_color(&tono, &graphene::Rect::new(i as f32 * 6.0, alto - mide, 4.0, mide));
        }
    });
    hechas.set_valign(gtk::Align::Center);
    hechas
}

/// Una barra partida en trozos de cada color, según cuánto pese cada uno.
pub fn reparto(trozos: Vec<(usize, &'static str)>) -> Lienzo {
    Lienzo::nuevo(60, 6, move |_, foto, ancho, alto| {
        let total: usize = trozos.iter().map(|(n, _)| n).sum();
        let util = ancho - 2.0 * (trozos.len() as f32 - 1.0);
        let mut x = 0.0;
        for (n, tono) in &trozos {
            let mide = util * *n as f32 / total.max(1) as f32;
            pintar_redondo(foto, x, 0.0, mide, alto, &color(tono));
            x += mide + 2.0;
        }
    })
}

// ---------- Una fila que salta de línea ----------

mod por_renglones {
    use super::*;

    /// Un hijo, su esquina, su ancho y su alto.
    type Puesto = (gtk::Widget, i32, i32, i32, i32);

    #[derive(Default)]
    pub struct Renglones {
        pub hueco: Cell<(i32, i32)>,
    }

    #[glib::object_subclass]
    impl ObjectSubclass for Renglones {
        const NAME: &'static str = "ManAgentsRenglones";
        type Type = super::Renglones;
        type ParentType = gtk::Widget;
    }

    impl ObjectImpl for Renglones {
        fn dispose(&self) {
            vaciar(&*self.obj());
        }
    }

    impl Renglones {
        /// Dónde va cada hijo con ese ancho, y el alto de todo: (hijo, x, y, ancho, alto).
        fn repartir(&self, ancho: i32) -> (Vec<Puesto>, i32) {
            let (entre, renglon) = self.hueco.get();
            let (mut puestos, mut linea, mut x, mut y, mut alto) = (Vec::new(), 0, 0, 0, 0);
            let centrar = |puestos: &mut Vec<(gtk::Widget, i32, i32, i32, i32)>, desde: usize, alto: i32| {
                puestos[desde..].iter_mut().for_each(|puesto| puesto.2 += (alto - puesto.4) / 2);
            };
            let mut hijo = self.obj().first_child();
            while let Some(este) = hijo {
                hijo = este.next_sibling();
                if !este.should_layout() {
                    continue;
                }
                let (minimo, natural, _, _) = este.measure(gtk::Orientation::Horizontal, -1);
                let mide = natural.min(ancho).max(minimo);
                if x > 0 && x + mide > ancho {
                    centrar(&mut puestos, linea, alto);
                    (linea, x, y, alto) = (puestos.len(), 0, y + alto + renglon, 0);
                }
                let suyo = este.measure(gtk::Orientation::Vertical, mide).1;
                puestos.push((este, x, y, mide, suyo));
                x += mide + entre;
                alto = alto.max(suyo);
            }
            centrar(&mut puestos, linea, alto);
            (puestos, y + alto)
        }
    }

    impl WidgetImpl for Renglones {
        fn request_mode(&self) -> gtk::SizeRequestMode {
            gtk::SizeRequestMode::HeightForWidth
        }

        fn measure(&self, sentido: gtk::Orientation, para: i32) -> (i32, i32, i32, i32) {
            if sentido == gtk::Orientation::Vertical {
                let alto = self.repartir(if para < 0 { i32::MAX / 2 } else { para }).1;
                return (alto, alto, -1, -1);
            }
            let (mut minimo, mut natural, mut hijo) = (0, 0, self.obj().first_child());
            while let Some(este) = hijo {
                let (el_minimo, el_natural, _, _) = este.measure(sentido, -1);
                minimo = minimo.max(el_minimo);
                natural += el_natural + if natural > 0 { self.hueco.get().0 } else { 0 };
                hijo = este.next_sibling();
            }
            (minimo, natural, -1, -1)
        }

        fn size_allocate(&self, ancho: i32, _: i32, _: i32) {
            for (hijo, x, y, mide, alto) in self.repartir(ancho).0 {
                hijo.size_allocate(&gtk::Allocation::new(x, y, mide, alto), -1);
            }
        }
    }
}

glib::wrapper! {
    pub struct Renglones(ObjectSubclass<por_renglones::Renglones>) @extends gtk::Widget, @implements gtk::Accessible, gtk::Buildable, gtk::ConstraintTarget;
}

impl Renglones {
    /// `entre`: el hueco de un hijo al siguiente; `renglon`: el de una línea a la de abajo.
    pub fn nuevos(entre: i32, renglon: i32) -> Renglones {
        let hecho: Renglones = glib::Object::new();
        hecho.imp().hueco.set((entre, renglon));
        hecho
    }

    pub fn append(&self, hijo: &impl IsA<gtk::Widget>) {
        hijo.set_parent(self);
    }
}

pub const NIEBLA: &str = "#a8b8ff";
pub const TINTA: &str = "#eef1ff";
pub const TINTA_2: &str = "#b6bfe0";
pub const TINTA_3: &str = "#7f8ab2";
pub const ORO: &str = "#f2c14e";
pub const VERDE: &str = "#5cc8b8";
pub const CORAL: &str = "#ff6b4a";
pub const ENLACE: &str = "#a9c4ff";
pub const VIOLETA: &str = "#9b8cff";

/// Los mismos trazos que usa la web (`managents/web/app.js`, `sesion.js` e `index.html`).
pub mod trazos {
    pub const MAS: &[&str] = &["M12 5v14", "M5 12h14"];
    pub const FUERA: &[&str] = &["M14 5h5v5", "M19 5l-8 8", "M12 7H7a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h8a2 2 0 0 0 2-2v-5"];
    pub const REPRODUCIR: &[&str] = &["M8 5l11 7-11 7z"];
    pub const RELOJ: &[&str] = &["M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z", "M12 7v5l3 2"];
    pub const RAMA: &[&str] =
        &["M6 3v12", "M18 9a3 3 0 1 0 0-6 3 3 0 0 0 0 6z", "M6 21a3 3 0 1 0 0-6 3 3 0 0 0 0 6z", "M18 9a9 9 0 0 1-9 9"];
    pub const HECHO: &[&str] = &["M9 11l3 3 8-8", "M20 12v6a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h9"];
    pub const LIBRO: &[&str] = &[
        "M4 19.500A2.500 2.500 0 0 1 6.500 17H20",
        "M6.500 3H20v18H6.500A2.500 2.500 0 0 1 4 18.500v-13A2.500 2.500 0 0 1 6.500 3z",
    ];
    pub const DOCUMENTO: &[&str] =
        &["M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z", "M14 3v5h5", "M9 13h6", "M9 17h6"];
    pub const BRUJULA: &[&str] = &["M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z", "M15.500 8.500l-2 5-5 2 2-5z"];
    pub const CARPETA: &[&str] = &["M3 7a2 2 0 0 1 2-2h4l2 3h8a2 2 0 0 1 2 2v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"];
    pub const FLECHA: &[&str] = &["M5 12h14", "M13 6l6 6-6 6"];
    pub const PUNTO: &[&str] = &["M12 10a2 2 0 1 0 0 4 2 2 0 0 0 0-4z"];
    pub const PARAR: &[&str] = &["M7 7h10v10H7z"];
    pub const AGENTE: &[&str] = &[
        "M12 3v3",
        "M10 3h4",
        "M6 6h12a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2z",
        "M9 11v2",
        "M15 11v2",
        "M2 11v3",
        "M22 11v3",
    ];
    pub const PAPELERA: &[&str] =
        &["M4 7h16", "M10 11v6", "M14 11v6", "M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12", "M9 7V4h6v3"];
    pub const ESCUDO: &[&str] = &["M12 3l8 3v6c0 4.500-3.200 7.800-8 9-4.800-1.200-8-4.500-8-9V6z", "M9 12l2 2 4-4"];
    pub const SERVIDOR: &[&str] = &[
        "M5 4h14a1 1 0 0 1 1 1v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1z",
        "M5 13h14a1 1 0 0 1 1 1v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1v-5a1 1 0 0 1 1-1z",
        "M8 7.500h.01",
        "M8 16.500h.01",
    ];
    pub const COPIAR: &[&str] = &[
        "M10 9h9a1 1 0 0 1 1 1v9a1 1 0 0 1-1 1h-9a1 1 0 0 1-1-1v-9a1 1 0 0 1 1-1z",
        "M5 15H4a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1h9a1 1 0 0 1 1 1v1",
    ];
    pub const ATRAS: &[&str] = &["M19 12H5", "M11 6l-6 6 6 6"];
    pub const TERMINAL: &[&str] =
        &["M4 5h16a1 1 0 0 1 1 1v12a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1z", "M7 9l3 3-3 3", "M13 15h4"];
    pub const ASPA: &[&str] = &["M6 6l12 12", "M18 6L6 18"];
    pub const ENSANCHAR: &[&str] = &["M14 4h6v6", "M20 4l-7 7", "M10 20H4v-6", "M4 20l7-7"];
    pub const ESTRECHAR: &[&str] = &["M20 10h-6V4", "M14 10l6-6", "M4 14h6v6", "M10 14l-6 6"];
    pub const BUSCAR: &[&str] = &["M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14z", "M20 20l-4-4"];
    pub const ACTUALIZAR: &[&str] = &["M20 11a8 8 0 0 0-14.900-3", "M4 5v4h4", "M4 13a8 8 0 0 0 14.900 3", "M20 19v-4h-4"];
    pub const APAGAR: &[&str] = &["M12 4v8", "M7.500 7a7 7 0 1 0 9 0"];
    pub const PLANETA: &[&str] =
        &["M12 7a5 5 0 1 0 0 10 5 5 0 0 0 0-10z", "M7.300 13.700C3.900 15.900 2 18 2.600 18.900c.9 1.300 5.900-.8 11.100-4.300s8.600-7.400 7.700-8.700c-.6-.9-3.300-.2-6.700 1.500"];
    pub const SIN_PLANETA: &[&str] = &["M12 7a5 5 0 1 0 0 10 5 5 0 0 0 0-10z", "M4 4l16 16"];
    pub const MENU: &[&str] = &["M5 7h14", "M5 12h14", "M5 17h14"];
}

#[link(name = "fontconfig")]
extern "C" {
    fn FcConfigAppFontAddFile(configuracion: *mut std::ffi::c_void, fichero: *const std::ffi::c_char) -> std::ffi::c_int;
}

/// La letra va dentro del programa y fontconfig solo sabe leerla de un fichero. Si no se puede, se usa la del sistema.
pub fn cargar_letra() {
    const OUTFIT: &[u8] = include_bytes!("../recursos/outfit.ttf");
    let fichero = glib::user_cache_dir().join("managents").join("outfit.ttf");
    let igual = |fichero: &std::path::Path| std::fs::read(fichero).is_ok_and(|puesta| puesta == OUTFIT);
    if !igual(&fichero) {
        let _ = std::fs::create_dir_all(fichero.parent().unwrap());
        let _ = std::fs::write(&fichero, OUTFIT);
    }
    if let Ok(ruta) = std::ffi::CString::new(fichero.to_string_lossy().as_bytes()) {
        unsafe { FcConfigAppFontAddFile(std::ptr::null_mut(), ruta.as_ptr()) };
    }
}
