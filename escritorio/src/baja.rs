//! «Borrar proyecto…». Dos confirmaciones: ver qué se borra y seguir; después, escribir el nombre. El servidor lo comprueba
//! todo otra vez (`baja.py`): la ventana solo dice qué proyecto y qué nombre se ha escrito.

use std::rc::Rc;
use std::sync::Arc;

use adw::prelude::*;
use gtk::glib;
use serde_json::{json, Value};

use crate::datos::Baja;
use crate::dialogo::{campo, decir, hueco_de_error, Dialogo};
use crate::http::{Cliente, Fallo};
use crate::idioma::{t, t_con};
use crate::piezas::{bajado, boton, columna, etiqueta, fila, parrafo, trazos};
use crate::ventana::mandar;

/// Una tilde se puede guardar de dos formas y se escriben igual.
fn igual(uno: &str, otro: &str) -> bool {
    let junto = |texto: &str| glib::normalize(texto, glib::NormalizeMode::DefaultCompose).trim().to_string();
    junto(uno) == junto(otro)
}

fn con_punto(marcado: &str, clases: &[&str]) -> gtk::Box {
    let punto = etiqueta("•", &["apagado"]);
    punto.set_valign(gtk::Align::Start);
    let texto = parrafo(marcado, clases);
    texto.set_hexpand(true);
    fila(8, &[punto.upcast_ref(), texto.upcast_ref()])
}

fn lista(titulo: String, clase: &str, textos: &[String]) -> gtk::Box {
    let hecha = columna(4, &[etiqueta(&titulo, &["texto", "negrita"]).upcast_ref()]);
    textos.iter().for_each(|texto| hecha.append(&con_punto(&glib::markup_escape_text(texto), &["texto", "secundario"])));
    hecha.add_css_class("recuadro");
    hecha.add_css_class(clase);
    hecha
}

/// `hecho` recibe el nombre del que se ha borrado, o el fallo si ya no se habla con ManAgents.
pub fn abrir(padre: &impl IsA<gtk::Widget>, cliente: Arc<Cliente>, datos: Baja, hecho: impl Fn(Result<String, Fallo>) + 'static) {
    let dialogo = Dialogo::nuevo(&t_con("Borrar «{proyecto}»", &[("proyecto", &datos.proyecto)]), 560);
    let cuerpo = &dialogo.cuerpo;
    cuerpo.append(&parrafo(&t("Va a la papelera del sistema, de donde se puede restaurar:"), &["texto"]));
    for (que, ruta) in [(t("La carpeta"), &datos.carpeta), (t("Las notas"), &datos.notas)] {
        if let Some(ruta) = ruta {
            let ruta = glib::markup_escape_text(ruta);
            let marcado = format!(
                "{} <span font_family='monospace' size='10.5pt' color='#7f8ab2'>{ruta}</span>",
                glib::markup_escape_text(&que)
            );
            cuerpo.append(&bajado(6, con_punto(&marcado, &["texto"])));
        }
    }
    let impedido = !datos.impedimentos.is_empty();
    if impedido {
        cuerpo.append(&bajado(16, lista(t("Ahora no se puede borrar"), "de-coral", &datos.impedimentos)));
    }
    if !datos.avisos.is_empty() {
        cuerpo.append(&bajado(16, lista(t("Antes de seguir"), "de-oro", &datos.avisos)));
    }
    let se_quedan = t("Se quedan: su coste en el libro, sus conversaciones, sus servicios en la configuración, los contenedores y volúmenes de Docker y el repositorio remoto. Cierra también las sesiones que tengas fuera del panel.");
    cuerpo.append(&bajado(16, parrafo(&glib::markup_escape_text(&se_quedan), &["menor"])));

    let cerrar = dialogo.boton_de_cerrar(&if impedido { t("Cerrar") } else { t("Cancelar") });
    if impedido {
        dialogo.botones(&[&cerrar]);
    } else {
        let (suyo, hecho) = (dialogo.clone(), Rc::new(hecho));
        let seguir = boton(None, &t("Continuar"), &["boton", "de-peligro"], move || {
            pedir_el_nombre(&suyo, cliente.clone(), datos.proyecto.clone(), hecho.clone());
        });
        dialogo.botones(&[&cerrar, &seguir]);
    }
    dialogo.nodo.set_focus(Some(&cerrar));
    dialogo.nodo.present(Some(padre));
}

fn pedir_el_nombre(
    dialogo: &Dialogo,
    cliente: Arc<Cliente>,
    proyecto: String,
    hecho: Rc<impl Fn(Result<String, Fallo>) + 'static>,
) {
    dialogo.vaciar();
    let nombre = format!("<span font_family='monospace' color='#ff6b4a'>{}</span>", glib::markup_escape_text(&proyecto));
    let frase = glib::markup_escape_text(&t("Para borrarlo, escribe su nombre: {nombre}")).replace("{nombre}", &nombre);
    let (con_campo, campo) = campo(&parrafo(&frase, &["texto", "negrita"]), 0);
    let error = hueco_de_error();
    dialogo.cuerpo.append(&con_campo);
    dialogo.cuerpo.append(&bajado(12, error.clone()));

    let borrar = boton(Some(trazos::PAPELERA), &t("Borrar proyecto"), &["boton", "de-peligro"], || {});
    borrar.set_sensitive(false);
    let (suyo, su_nombre) = (borrar.downgrade(), proyecto.clone());
    campo.connect_changed(move |campo| {
        if let Some(borrar) = suyo.upgrade() {
            borrar.set_sensitive(igual(&campo.text(), &su_nombre));
        }
    });
    let (ventana, suyo) = (dialogo.nodo.downgrade(), campo.clone());
    borrar.connect_clicked(move |borrar| {
        let (cliente, hecho, proyecto, ventana) = (cliente.clone(), hecho.clone(), proyecto.clone(), ventana.clone());
        let (borrar, campo, error) = (borrar.clone(), suyo.clone(), error.clone());
        borrar.set_sensitive(false);
        decir(&error, None);
        glib::spawn_future_local(async move {
            let cuerpo = json!({ "proyecto": proyecto, "confirmacion": *campo.text() });
            let contestado = mandar::<Value>(&cliente, "/api/baja", cuerpo).await;
            if let Err(fallo @ Fallo::DelServidor { .. }) = &contestado {
                borrar.set_sensitive(igual(&campo.text(), &proyecto));
                return decir(&error, Some(&fallo.to_string()));
            }
            if let Some(ventana) = ventana.upgrade() {
                ventana.close();
            }
            hecho(contestado.map(|_| proyecto));
        });
    });
    dialogo.botones(&[&dialogo.boton_de_cerrar(&t("Cancelar")), &borrar]);
    dialogo.nodo.set_default_widget(Some(&borrar));
    campo.grab_focus();
}

#[cfg(test)]
mod pruebas {
    use super::igual;

    #[test]
    fn el_nombre_vale_con_la_tilde_junta_o_suelta_pero_no_a_medias() {
        assert!(igual(" Cañón ", "Can\u{303}o\u{301}n"));
        assert!(!igual("Cañon", "Cañón") && !igual("cañón", "Cañón") && !igual("", "Cañón"));
    }
}
