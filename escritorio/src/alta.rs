//! «Proyecto nuevo». La ventana solo manda los textos: dónde se crea y qué se ejecuta lo decide el servidor (`alta.py`).

use std::rc::Rc;
use std::sync::Arc;

use adw::prelude::*;
use gtk::glib;
use serde_json::{json, Value};

use crate::dialogo::{campo, decir, hueco_de_error, Dialogo};
use crate::http::{Cliente, Fallo};
use crate::idioma::{t, t_con};
use crate::piezas::{bajado, boton, columna, etiqueta, parrafo};
use crate::ventana::mandar;

/// `hecho` recibe el proyecto creado y si hay que definirlo con Claude, o el fallo si ya no se habla con ManAgents.
pub fn abrir(
    padre: &impl IsA<gtk::Widget>,
    cliente: Arc<Cliente>,
    carpeta: &str,
    hecho: impl Fn(Result<(String, bool), Fallo>) + 'static,
) {
    let dialogo = Dialogo::nuevo(&t("Proyecto nuevo"), 520);
    let negrita = |texto: String| etiqueta(&texto, &["texto", "negrita"]);
    let (con_nombre, nombre) = campo(&negrita(t("Nombre")), 60);
    let (con_resumen, resumen) = campo(&negrita(t("Qué es")), 200);
    resumen.set_placeholder_text(Some(&t("En una frase: para quién es y qué hace")));
    let opcional = parrafo("", &["texto"]);
    let escapado = |texto: String| glib::markup_escape_text(&texto);
    opcional.set_markup(&format!(
        "<b>{}</b><span color='#7f8ab2'>{}</span>",
        escapado(t("Primera tarea ")),
        escapado(t("(opcional)"))
    ));
    let (con_tarea, tarea) = campo(&opcional, 300);

    let ruta = parrafo("", &["mono", "apagado"]);
    let (suya, carpeta) = (ruta.clone(), carpeta.to_string());
    let decir_la_ruta = move |nombre: &str| {
        let ruta = format!("{carpeta}/{}", if nombre.trim().is_empty() { "…" } else { nombre.trim() });
        suya.set_text(&t_con("Se creará en {ruta}", &[("ruta", &ruta)]));
    };
    decir_la_ruta("");
    con_nombre.append(&ruta);

    let como = columna(
        2,
        &[
            parrafo(&t("Definirlo con Claude al crearlo"), &["texto"]).upcast_ref(),
            parrafo(&t("Abre una sesión que te pregunta y completa la ficha y las tareas."), &["menor"]).upcast_ref(),
        ],
    );
    let definir = gtk::CheckButton::builder().child(&como).active(true).css_classes(["definir"]).build();
    let error = hueco_de_error();
    for (hueco, parte) in [
        con_nombre.upcast_ref::<gtk::Widget>(),
        con_resumen.upcast_ref(),
        con_tarea.upcast_ref(),
        definir.upcast_ref(),
        error.upcast_ref(),
    ]
    .into_iter()
    .enumerate()
    {
        dialogo.cuerpo.append(&bajado(if hueco == 0 { 0 } else { 16 }, parte.clone()));
    }

    let hecho = Rc::new(hecho);
    let partes = (dialogo.nodo.downgrade(), nombre.clone(), resumen.clone(), tarea.clone(), definir.clone(), error.clone());
    let crear = boton(None, &t("Crear"), &["boton", "fuerte"], || {});
    let suyo = crear.downgrade();
    crear.connect_clicked(move |_| {
        let (Some(crear), (dialogo, nombre, resumen, tarea, definir, error)) = (suyo.upgrade(), partes.clone()) else { return };
        let (cliente, hecho, definir) = (cliente.clone(), hecho.clone(), definir.is_active());
        let cuerpo = json!({ "proyecto": *nombre.text(), "resumen": *resumen.text(), "tarea": *tarea.text() });
        crear.set_sensitive(false);
        decir(&error, None);
        glib::spawn_future_local(async move {
            let contestado = mandar::<Value>(&cliente, "/api/proyecto", cuerpo).await;
            crear.set_sensitive(true);
            let creado = match contestado {
                Err(fallo @ Fallo::DelServidor { .. }) => return decir(&error, Some(&fallo.to_string())),
                Err(fallo) => Err(fallo),
                Ok(datos) => Ok((datos["proyecto"].as_str().unwrap_or_default().to_string(), definir)),
            };
            if let Some(dialogo) = dialogo.upgrade() {
                dialogo.close();
            }
            hecho(creado);
        });
    });
    let se_puede = {
        let (nombre, resumen, crear) = (nombre.clone(), resumen.clone(), crear.clone());
        move || crear.set_sensitive(!nombre.text().trim().is_empty() && !resumen.text().trim().is_empty())
    };
    se_puede();
    let mira = se_puede.clone();
    nombre.connect_changed(move |nombre| {
        decir_la_ruta(&nombre.text());
        mira();
    });
    resumen.connect_changed(move |_| se_puede());

    dialogo.botones(&[&dialogo.boton_de_cerrar(&t("Cancelar")), &crear]);
    dialogo.nodo.set_default_widget(Some(&crear));
    dialogo.nodo.set_focus(Some(&nombre));
    dialogo.nodo.present(Some(padre));
}
