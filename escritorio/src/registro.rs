//! La ventana donde se leen el registro de un servicio o de un agente y los informes. Se vuelve a pedir lo que enseña
//! mientras está abierta (`ventana.rs` · `mirar`), sin mover lo que se está leyendo.

use std::cell::{Cell, RefCell};
use std::rc::Rc;
use std::sync::Arc;

use adw::prelude::*;
use gtk::{gdk, glib};

use crate::agentes::aspecto;
use crate::datos::{self, Guardado};
use crate::dialogo::Dialogo;
use crate::http::{con_consulta, Cliente, Fallo};
use crate::idioma::{self, t, t_con};
use crate::md::{self, Apunte, Bloque, Clase, DeInforme};
use crate::notas::{markdown, poner_bloque};
use crate::piezas::{
    bajado, boton, boton_con, columna, dar_el_teclado, etiqueta, fila, icono, parrafo, trazos, vaciar, Renglones, CORAL, TINTA_3,
    VERDE,
};
use crate::ventana::pedir;

#[derive(Debug, Clone, Copy, PartialEq)]
pub enum De {
    Servicio,
    Agente,
    Informe,
}

/// Qué se lee: de dónde sale y cómo se presenta.
#[derive(Debug, Clone)]
pub struct Lectura {
    pub de: De,
    pub titulo: String,
    pub pie: String,
    pub ruta: String,
}

impl Lectura {
    pub fn de_servicio(proyecto: &str, servicio: &datos::Servicio) -> Lectura {
        Lectura {
            de: De::Servicio,
            titulo: t_con("Registro de {servicio}", &[("servicio", &servicio.nombre)]),
            pie: if servicio.tipo == "compose" {
                t("Las últimas líneas de cada contenedor. Se actualiza solo.")
            } else {
                t("Las últimas líneas de su diario en systemd. Se actualiza solo.")
            },
            ruta: con_consulta("/api/registro", &[("nombre", proyecto), ("servicio", &servicio.id)]),
        }
    }

    pub fn de_agente(proyecto: &str, agente: &datos::Agente) -> Lectura {
        Lectura {
            de: De::Agente,
            titulo: o_en_segundo_plano(&agente.tarea),
            pie: t("Lo que se le encargó, lo que ha ido diciendo y las herramientas que ha usado. Se actualiza solo."),
            ruta: con_consulta("/api/agente", &[("nombre", proyecto), ("id", &agente.id)]),
        }
    }

    /// `cual`: el agente (`id`) o el informe guardado (`fichero`).
    pub fn informe(proyecto: &str, tarea: &str, cual: (&str, &str)) -> Lectura {
        Lectura {
            de: De::Informe,
            titulo: t_con("Informe · {titulo}", &[("titulo", &o_en_segundo_plano(tarea))]),
            pie: t(
                "Lo escribe ManAgents con la sesión, git y la bóveda; las afirmaciones del agente llevan la marca de su prueba.",
            ),
            ruta: con_consulta("/api/informe", &[("nombre", proyecto), cual]),
        }
    }

    fn registro_guardado(proyecto: &str, guardado: &Guardado) -> Lectura {
        Lectura {
            de: De::Agente,
            titulo: t_con("Registro · {tarea}", &[("tarea", &guardado.tarea)]),
            pie: t("Lo que se le encargó, lo que fue diciendo y las herramientas que usó, tal como estaba al conservarlo."),
            ruta: con_consulta("/api/informe", &[("nombre", proyecto), ("fichero", &guardado.fichero), ("registro", "1")]),
        }
    }
}

fn o_en_segundo_plano(tarea: &str) -> String {
    if tarea.is_empty() {
        t("Sesión en segundo plano")
    } else {
        tarea.into()
    }
}

pub struct Registro {
    dialogo: Dialogo,
    pie: gtk::Label,
    cliente: Arc<Cliente>,
    /// Lo que se está leyendo; con la lista de guardados, nada.
    lectura: RefCell<Option<Lectura>>,
    /// Lo último que se ha puesto; `None` mientras no llega nada.
    puesto: RefCell<Option<String>>,
    apuntes: RefCell<Vec<Apunte>>,
    /// Se está leyendo el final: lo que llegue nuevo se sigue.
    al_final: Cell<bool>,
    guardados: RefCell<(String, Vec<Guardado>)>,
}

impl Registro {
    /// La abre vacía. `al_cerrar`, cuando se va.
    pub fn nuevo(ventana: &adw::ApplicationWindow, cliente: Arc<Cliente>, al_cerrar: impl Fn() + 'static) -> Rc<Registro> {
        let dialogo = Dialogo::de_alto("", 1088, 740);
        dialogo.desplaza.set_max_content_height(620);
        let cerrar = dialogo.boton_de_cerrar(&t("Cerrar"));
        cerrar.set_widget_name("cerrar");
        let pie = parrafo("", &["menor"]);
        pie.set_hexpand(true);
        dialogo.pie.append(&fila(16, &[pie.upcast_ref(), cerrar.upcast_ref()]));
        let hecho = Rc::new(Registro {
            dialogo,
            pie,
            cliente,
            lectura: RefCell::default(),
            puesto: RefCell::default(),
            apuntes: RefCell::default(),
            al_final: Cell::new(false),
            guardados: RefCell::default(),
        });
        // Lo nuevo ocupa su sitio un momento después de ponerlo: entonces cambia lo que mide todo, y es cuando se baja.
        let suyo = Rc::downgrade(&hecho);
        hecho.dialogo.desplaza.vadjustment().connect_changed(move |medida| {
            if suyo.upgrade().is_some_and(|suyo| suyo.al_final.get()) {
                medida.set_value(medida.upper() - medida.page_size());
            }
        });
        let suyo = Rc::downgrade(&hecho);
        hecho.dialogo.desplaza.vadjustment().connect_value_changed(move |medida| {
            if let Some(suyo) = suyo.upgrade().filter(|suyo| suyo.al_final.get()) {
                suyo.al_final.set(medida.value() + medida.page_size() >= medida.upper() - 30.0);
            }
        });
        // Dentro no hay nada que coja el teclado: las teclas de moverse valen desde cualquier botón.
        let (teclas, desplaza) = (gtk::EventControllerKey::new(), hecho.dialogo.desplaza.downgrade());
        teclas.connect_key_pressed(move |_, tecla, _, _| {
            let (Some(cuanto), Some(desplaza)) = (cuanto_mueve(tecla), desplaza.upgrade()) else {
                return glib::Propagation::Proceed;
            };
            desplaza.emit_by_name::<bool>("scroll-child", &[&cuanto, &false]);
            glib::Propagation::Stop
        });
        hecho.dialogo.nodo.add_controller(teclas);
        hecho.dialogo.nodo.connect_closed(move |_| al_cerrar());
        hecho.dialogo.nodo.set_focus(Some(&cerrar));
        hecho.dialogo.nodo.present(Some(ventana));
        hecho
    }

    fn poner_titulo(&self, titulo: &str, pie: &str) {
        self.dialogo.titulo.set_text(titulo);
        self.dialogo.nodo.set_title(titulo);
        self.pie.set_text(pie);
    }

    /// Si el teclado lo tiene algo que se va a quitar pasa al botón de cerrar: si no, la ventana lo sigue dando por suyo.
    fn soltar_el_teclado(&self, de: &gtk::Box) {
        let foco = de.root().and_then(|raiz| raiz.focus());
        if foco.is_some_and(|foco| foco.is_ancestor(de)) {
            dar_el_teclado(&self.dialogo.pie, "cerrar");
        }
    }

    fn vaciar(&self) {
        self.soltar_el_teclado(&self.dialogo.cuerpo);
        vaciar(&self.dialogo.cuerpo);
        self.apuntes.borrow_mut().clear();
    }

    /// Los botones de arriba, para ir de un informe a su registro y a los demás.
    fn poner_nav(&self, nav: &[gtk::Button]) {
        self.soltar_el_teclado(&self.dialogo.nav);
        vaciar(&self.dialogo.nav);
        nav.iter().for_each(|boton| self.dialogo.nav.append(boton));
        self.dialogo.nav.set_visible(!nav.is_empty());
    }

    /// Empieza a leer otra cosa.
    pub fn leer(self: &Rc<Self>, lectura: Lectura) {
        self.empezar(lectura, &[]);
    }

    fn empezar(self: &Rc<Self>, lectura: Lectura, nav: &[gtk::Button]) {
        self.poner_titulo(&lectura.titulo, &lectura.pie);
        self.vaciar();
        self.poner_nav(nav);
        self.dialogo.cuerpo.append(&parrafo(&t("Leyendo…"), &["menor"]));
        self.puesto.replace(None);
        // De un registro interesa el final; un informe se lee desde el principio.
        self.al_final.set(lectura.de != De::Informe);
        self.dialogo.desplaza.vadjustment().set_value(0.0);
        self.lectura.replace(Some(lectura));
        let suyo = self.clone();
        glib::spawn_future_local(async move { suyo.releer().await });
    }

    /// Pide otra vez lo que se está leyendo y pone lo que haya cambiado.
    pub async fn releer(self: Rc<Self>) {
        let Some(Lectura { de, pie, ruta, .. }) = self.lectura.borrow().clone() else { return };
        let leido = if de == De::Informe {
            pedir::<datos::Informe>(&self.cliente, ruta.clone()).await.map(|informe| {
                let donde = donde_esta(&informe);
                (informe.informe, if donde.is_empty() { pie } else { format!("{pie} {donde}") })
            })
        } else {
            pedir::<datos::Registro>(&self.cliente, ruta.clone()).await.map(|leido| (leido.registro, pie))
        };
        if self.lectura.borrow().as_ref().is_none_or(|lectura| lectura.ruta != ruta) {
            return;
        }
        match leido {
            Err(fallo) => self.poner_fallo(&fallo),
            Ok((texto, pie)) => {
                self.pie.set_text(&pie);
                if self.puesto.borrow().as_ref() != Some(&texto) {
                    self.poner(de, &texto);
                    self.puesto.replace(Some(texto));
                }
            }
        }
    }

    /// Un fallo suelto no quita lo que ya se está leyendo.
    fn poner_fallo(&self, fallo: &Fallo) {
        if self.puesto.borrow().is_none() {
            self.vaciar();
            self.dialogo.cuerpo.append(&parrafo(&glib::markup_escape_text(&fallo.to_string()), &["texto", "coral"]));
        }
    }

    fn poner(&self, de: De, texto: &str) {
        let cuerpo = &self.dialogo.cuerpo;
        if de != De::Informe && texto.trim().is_empty() {
            self.vaciar();
            return cuerpo.append(&parrafo(&t("Todavía no ha escrito nada."), &["texto", "secundario"]));
        }
        match de {
            De::Servicio => {
                self.vaciar();
                let letra = parrafo(&glib::markup_escape_text(texto.trim_end_matches('\n')), &["mono", "secundario"]);
                letra.set_selectable(true);
                letra.set_focusable(false); // con el teclado puesto, la ventana se iría a buscar su principio
                cuerpo.append(&letra);
            }
            De::Informe => {
                self.vaciar();
                cuerpo.append(&informe(texto));
            }
            De::Agente => {
                // Suele crecer por el final: lo que ya estaba se queda como está.
                let nuevos = md::apuntes(texto, &idioma::actual().encargos);
                let iguales = self.apuntes.borrow().iter().zip(&nuevos).take_while(|(antes, ahora)| antes == ahora).count();
                if iguales == 0 {
                    self.vaciar();
                } else {
                    while self.apuntes.borrow().len() > iguales {
                        self.apuntes.borrow_mut().pop();
                        cuerpo.remove(&cuerpo.last_child().unwrap());
                    }
                }
                for (i, apunte) in nuevos.iter().enumerate().skip(iguales) {
                    cuerpo.append(&un_apunte(apunte, i == 0));
                }
                self.apuntes.replace(nuevos);
            }
        }
    }

    // ---------- Los guardados en `Informes/` ----------

    pub fn ver_guardados(self: &Rc<Self>, proyecto: &str, guardados: Vec<Guardado>) {
        self.guardados.replace((proyecto.into(), guardados));
        self.pintar_guardados();
    }

    fn pintar_guardados(self: &Rc<Self>) {
        self.lectura.replace(None);
        self.al_final.set(false);
        self.vaciar();
        self.poner_nav(&[]);
        self.dialogo.desplaza.vadjustment().set_value(0.0);
        let guardados = self.guardados.borrow();
        let (proyecto, lista) = &*guardados;
        let de_donde = t_con(
            "Los de {proyecto}, en Informes/ de su carpeta de la bóveda. Llegan con «Conservar», en cada agente.",
            &[("proyecto", proyecto)],
        );
        self.poner_titulo(&t("Informes guardados"), &de_donde);
        for (i, guardado) in lista.iter().enumerate() {
            let (suyo, este) = (Rc::downgrade(self), guardado.clone());
            let ver = boton_con(&un_guardado(guardado), &["tarjeta", "de-guardado"], move || {
                if let Some(suyo) = suyo.upgrade() {
                    suyo.ver_guardado(&este, false);
                }
            });
            self.dialogo.cuerpo.append(&bajado(if i == 0 { 0 } else { 8 }, ver));
        }
        if let Some(primero) = self.dialogo.cuerpo.first_child() {
            primero.grab_focus();
        }
    }

    fn ver_guardado(self: &Rc<Self>, guardado: &Guardado, registro: bool) {
        let proyecto = self.guardados.borrow().0.clone();
        let suyo = Rc::downgrade(self);
        let volver = boton(Some(trazos::ATRAS), &t("Informes guardados"), &["boton"], move || {
            if let Some(suyo) = suyo.upgrade() {
                suyo.pintar_guardados();
            }
        });
        let mut nav = vec![volver];
        if guardado.registro {
            let (trazo, texto) = if registro { (trazos::HECHO, t("Ver el informe")) } else { (trazos::DOCUMENTO, t("Registro")) };
            let (suyo, este) = (Rc::downgrade(self), guardado.clone());
            nav.push(boton(Some(trazo), &texto, &["boton"], move || {
                if let Some(suyo) = suyo.upgrade() {
                    suyo.ver_guardado(&este, !registro);
                }
            }));
        }
        let lectura = if registro {
            Lectura::registro_guardado(&proyecto, guardado)
        } else {
            Lectura::informe(&proyecto, &guardado.tarea, ("fichero", &guardado.fichero))
        };
        self.empezar(lectura, &nav);
        nav[0].grab_focus();
    }
}

fn cuanto_mueve(tecla: gdk::Key) -> Option<gtk::ScrollType> {
    Some(match tecla {
        gdk::Key::Page_Up => gtk::ScrollType::PageUp,
        gdk::Key::Page_Down => gtk::ScrollType::PageDown,
        gdk::Key::Home => gtk::ScrollType::Start,
        gdk::Key::End => gtk::ScrollType::End,
        _ => return None,
    })
}

fn un_guardado(guardado: &Guardado) -> gtk::Box {
    let datos = Renglones::nuevos(12, 4);
    datos.add_css_class("menor");
    let con_icono = |trazo, texto: &str| fila(4, &[icono(trazo, 12).upcast_ref(), etiqueta(texto, &[]).upcast_ref()]);
    if let Some(cuando) = &guardado.cuando {
        datos.append(&con_icono(trazos::RELOJ, &t_con("Lanzado el {cuando}", &[("cuando", cuando)])));
    }
    let (estado, _, _, tono) = aspecto(guardado.estado.as_deref().unwrap_or_default());
    datos.append(&etiqueta(&estado, &["negrita", tono]));
    match &guardado.conservado {
        Some(conservado) => {
            datos.append(&etiqueta(&t_con("Conservado el {conservado}", &[("conservado", conservado)]), &["verde"]))
        }
        None => datos.append(&etiqueta(&t("Guardado sin conservar"), &[])),
    }
    if guardado.registro {
        datos.append(&con_icono(trazos::DOCUMENTO, &t("con registro")));
    }
    let tarea = parrafo(&glib::markup_escape_text(&guardado.tarea), &["texto", "negrita"]);
    columna(4, &[tarea.upcast_ref(), datos.upcast_ref()])
}

fn donde_esta(informe: &datos::Informe) -> String {
    let guardado = informe.guardado.as_deref().unwrap_or_default();
    match informe.estado.as_str() {
        "conservado" => t_con("Conservado en {guardado}.", &[("guardado", &guardado)]),
        "guardado" => t_con("Guardado en {guardado}, sin conservar.", &[("guardado", &guardado)]),
        "trabajando" => t("Aún no se guarda: el agente sigue trabajando."),
        "borrador" => t("Sin conservar: llegará a Informes/ del proyecto cuando pulses «Conservar» en el agente."),
        _ => String::new(),
    }
}

/// Lo que dice el agente es el título de lo que hace después.
fn un_apunte(apunte: &Apunte, primero: bool) -> gtk::Widget {
    let hora = etiqueta(&apunte.hora, &["mono", "apagado"]);
    hora.set_size_request(74, -1);
    hora.set_valign(gtk::Align::Start);
    let escapado = glib::markup_escape_text(&apunte.texto);
    let (texto, clase): (gtk::Widget, _) = match apunte.clase {
        Clase::Texto => (markdown(&apunte.texto, false, None), "de-texto"),
        Clase::Encargo => {
            let nombre = etiqueta(&apunte.nombre, &["texto", "negrita", "oro"]);
            let texto = parrafo(&escapado, &["texto", "secundario"]);
            (columna(0, &[nombre.upcast_ref(), texto.upcast_ref()]).upcast(), "de-encargo")
        }
        Clase::Herramienta => {
            let nombre = glib::markup_escape_text(&apunte.nombre);
            let suyo = format!("<span color='#a9c4ff' weight='600'>{nombre}</span>  {escapado}");
            (parrafo(&suyo, &["mono", "apagado"]).upcast(), "de-herramienta")
        }
        Clase::Error => (parrafo(&format!("<b>✗</b> {escapado}"), &["mono", "coral"]).upcast(), "de-error"),
    };
    texto.set_hexpand(true);
    let hecho = fila(0, &[hora.upcast_ref(), &texto]);
    hecho.add_css_class("apunte");
    hecho.add_css_class(clase);
    if primero {
        hecho.add_css_class("primero");
    }
    hecho.upcast()
}

/// Lo medido va en dos columnas, su rótulo y su valor, y lo que cuelga de él, bajo el valor. Cada afirmación del agente es
/// el título de su prueba, con su marca en color.
fn informe(texto: &str) -> gtk::Widget {
    let todo = columna(10, &[]);
    for (i, bloque) in md::bloques(texto).into_iter().enumerate() {
        match bloque {
            Bloque::Titulo(1, _) if i == 0 => {}
            Bloque::Lista(false, elementos) => todo.append(&lista_de_informe(&elementos)),
            otro => poner_bloque(&todo, otro, None),
        }
    }
    todo.upcast()
}

const DE_ROTULO: i32 = 208;

fn lista_de_informe(elementos: &[(usize, String)]) -> gtk::Box {
    let lista = columna(0, &[]);
    let mut con_rotulo = false;
    for (nivel, elemento) in elementos {
        if *nivel > 0 {
            let suyo = parrafo(&md::en_linea(elemento), &["texto", "secundario"]);
            suyo.set_margin_start(if con_rotulo { DE_ROTULO + 19 * (*nivel as i32 - 1) } else { 19 * *nivel as i32 });
            suyo.set_margin_bottom(8);
            lista.append(&suyo);
            continue;
        }
        let entero = fila(0, &[]);
        let de_que = md::de_informe(elemento);
        con_rotulo = matches!(de_que, DeInforme::Medido(..));
        match de_que {
            DeInforme::Medido(rotulo, valor) => {
                let rotulo = parrafo(&glib::markup_escape_text(rotulo), &["texto", "negrita"]);
                rotulo.set_valign(gtk::Align::Start);
                let ancho = DE_ROTULO - 16;
                let rotulo = adw::Clamp::builder()
                    .child(&rotulo)
                    .maximum_size(ancho)
                    .tightening_threshold(ancho)
                    .width_request(ancho)
                    .margin_end(16)
                    .build();
                let valor = parrafo(&md::en_linea(valor), &["texto", "secundario"]);
                valor.set_hexpand(true);
                valor.set_valign(gtk::Align::Start);
                entero.append(&rotulo);
                entero.append(&valor);
                entero.add_css_class("de-informe");
            }
            DeInforme::Afirmado(numero, marca, texto) => {
                let tono = match marca {
                    '✓' => VERDE,
                    '✗' => CORAL,
                    _ => TINTA_3,
                };
                let texto = format!("<b>{numero}</b> <span color='{tono}' weight='700'>{marca}</span> {}", md::en_linea(texto));
                entero.append(&parrafo(&texto, &["texto", "media"]));
                entero.add_css_class("afirmacion");
            }
            DeInforme::Suelto(texto) => {
                entero.append(&parrafo(&md::en_linea(texto), &["texto", "secundario"]));
                entero.add_css_class("de-informe");
            }
        }
        if lista.first_child().is_none() {
            entero.add_css_class("primero");
        }
        lista.append(&entero);
    }
    lista
}
