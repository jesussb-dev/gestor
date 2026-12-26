//! «Reglas…»: qué controles están puestos de verdad, mirándolo al abrir, y qué reglas hacen cumplir. Desde aquí solo se
//! aprieta: activar los controles y encender una regla. Lo que afloja va por la terminal de la persona, y aquí se da la
//! orden para copiarla (`servidor.py` · `activar_reglas`).

use std::cell::RefCell;
use std::collections::HashSet;
use std::rc::Rc;
use std::sync::Arc;

use adw::prelude::*;
use gtk::glib;
use serde_json::{json, Value};

use crate::datos::{Control, Regla, Reglas};
use crate::dialogo::{decir, hueco_de_error, orden, Dialogo};
use crate::http::{con_consulta, Cliente, Fallo};
use crate::idioma::{t, t_con};
use crate::piezas::{bajado, boton, buscar_por_nombre, columna, etiqueta, fila, parrafo, trazos, Renglones};
use crate::ventana::{mandar, pedir, Acciones};

struct Ventana {
    dialogo: Dialogo,
    cliente: Arc<Cliente>,
    acciones: Acciones,
    /// Las que enseñan su detalle.
    abiertas: RefCell<HashSet<String>>,
    /// Ya no se habla con ManAgents.
    al_perder: Box<dyn Fn(Fallo)>,
    ancha: bool,
}

pub fn abrir(
    padre: &impl IsA<gtk::Widget>,
    cliente: Arc<Cliente>,
    datos: Reglas,
    acciones: &Acciones,
    al_perder: impl Fn(Fallo) + 'static,
) {
    let dialogo = Dialogo::nuevo(&t_con("Reglas de «{proyecto}»", &[("proyecto", &datos.proyecto)]), 980);
    let suya = Rc::new(Ventana {
        dialogo,
        cliente,
        acciones: acciones.clone(),
        abiertas: RefCell::default(),
        al_perder: Box::new(al_perder),
        ancha: padre.width() > 800,
    });
    suya.pintar(&datos, None);
    // Los botones no la guardan: es de su ventana, y se va con ella.
    let duena = RefCell::new(Some(suya.clone()));
    suya.dialogo.nodo.connect_closed(move |_| drop(duena.take()));
    suya.dialogo.nodo.present(Some(padre));
    suya.enfocar("cerrar-reglas");
}

fn claro(texto: &str, clases: &[&str]) -> gtk::Label {
    parrafo(&glib::markup_escape_text(texto), clases)
}

fn un_control(control: &Control) -> gtk::Box {
    let (marca, tono, dicho) = match control.puesto {
        Some(true) => ("✓", "verde", t("Puesto")),
        Some(false) => ("✗", "coral", t("Sin poner")),
        None => ("–", "apagado", t("No se exige")),
    };
    let marca = etiqueta(marca, &["texto", "gorda", tono]);
    marca.set_valign(gtk::Align::Start);
    marca.set_width_request(16);
    marca.set_tooltip_text(Some(&dicho));
    marca.update_property(&[gtk::accessible::Property::Label(&dicho)]);
    let textos = columna(0, &[claro(&control.nombre, &["texto", "negrita"]).upcast_ref()]);
    if !control.detalle.is_empty() {
        textos.append(&claro(&control.detalle, &["chico", "secundario"]));
    }
    textos.set_hexpand(true);
    fila(6, &[marca.upcast_ref(), textos.upcast_ref()])
}

impl Ventana {
    fn enfocar(&self, nombre: &str) {
        if let Some(suyo) = buscar_por_nombre(self.dialogo.nodo.upcast_ref(), nombre) {
            suyo.grab_focus();
        }
    }

    fn pintar(self: &Rc<Self>, datos: &Reglas, motivo: Option<&str>) {
        let cuerpo = &self.dialogo.cuerpo;
        self.dialogo.vaciar();
        let explica = t("Hacen cumplir las reglas de tus skills: rechazan la orden, el fichero o el commit que las incumple.");
        cuerpo.append(&claro(&explica, &["texto", "secundario"]));
        cuerpo.append(&bajado(20, etiqueta(&t("Controles"), &["h4"])));
        let columnas = if self.ancha { 2 } else { 1 };
        let controles = gtk::Grid::builder().column_homogeneous(true).column_spacing(24).row_spacing(10).build();
        for (i, control) in datos.controles.iter().enumerate() {
            controles.attach(&un_control(control), i as i32 % columnas, i as i32 / columnas, 1, 1);
        }
        cuerpo.append(&bajado(8, controles));

        let titulo = fila(12, &[etiqueta(&t("Reglas"), &["h4"]).upcast_ref()]);
        if datos.rota.is_empty() {
            let puestas = datos.reglas.iter().filter(|regla| regla.puesta).count();
            let cuantas = t_con("{puestas} de {total} encendidas", &[("puestas", &puestas), ("total", &datos.reglas.len())]);
            titulo.append(&etiqueta(&cuantas, &["menor", "cifras"]));
        }
        cuerpo.append(&bajado(24, titulo));
        if !datos.rota.is_empty() {
            let porque = t_con(
                "Hay una regla mal escrita, y hasta que se arregle los controles lo rechazan todo: {error}",
                &[("error", &datos.rota)],
            );
            cuerpo.append(&bajado(8, claro(&porque, &["texto", "coral"])));
        } else if !datos.activas {
            cuerpo.append(&bajado(4, claro(&t("No se aplican hasta que actives los controles."), &["chico", "oro"])));
        }
        for regla in &datos.reglas {
            cuerpo.append(&bajado(9, self.una_regla(regla, &datos.proyecto)));
        }
        let siempre = t("Además, siempre: el agente no puede saltarse los ganchos de git, ni activar, apagar o permitir reglas, y para cambiar los ficheros de estos controles hace falta tu permiso.");
        cuerpo.append(&bajado(16, claro(&siempre, &["menor"])));
        // La orden va aparte, en su línea, para poder copiarla.
        let quitar = t("Quitar los controles, apagar una regla, dar una excepción o decir qué pruebas valen se hace solo desde tu terminal, para que un agente no pueda pedirlo aquí. Para quitar los controles: {orden}");
        cuerpo.append(&bajado(8, claro(quitar.replace("{orden}", "").trim_end(), &["menor"])));
        cuerpo.append(&bajado(4, orden(&datos.desactivar, &self.acciones)));

        let cerrar = self.dialogo.boton_de_cerrar(&t("Cerrar"));
        cerrar.set_widget_name("cerrar-reglas");
        if datos.falta {
            let (suya, proyecto) = (Rc::downgrade(self), datos.proyecto.clone());
            let rotulo = if datos.activas { t("Poner lo que falta") } else { t("Activar") };
            let activar = boton(Some(trazos::ESCUDO), &rotulo, &["boton"], || {});
            activar.connect_clicked(move |activar| {
                if let Some(suya) = suya.upgrade() {
                    activar.set_sensitive(false);
                    suya.mandar("/api/reglas", json!({ "proyecto": proyecto }), &proyecto, "cerrar-reglas".into());
                }
            });
            self.dialogo.botones(&[&cerrar, &activar]);
        } else {
            self.dialogo.botones(&[&cerrar]);
        }
        let error = hueco_de_error();
        decir(&error, motivo);
        self.dialogo.pie.prepend(&error);
        if !datos.hecho.is_empty() {
            let hecho = columna(4, &[]);
            datos.hecho.iter().for_each(|frase| hecho.append(&claro(frase, &["texto"])));
            hecho.add_css_class("recuadro");
            hecho.add_css_class("de-verde");
            self.dialogo.pie.prepend(&hecho);
        }
    }

    fn una_regla(self: &Rc<Self>, regla: &Regla, proyecto: &str) -> gtk::Box {
        let tipo = match regla.tipo.as_str() {
            "lectura" => t("Lectura"),
            "orden" => t("Orden"),
            _ => t("Contenido"),
        };
        let titulo = Renglones::nuevos(8, 4);
        titulo.append(&etiqueta(&regla.id, if regla.puesta { &["texto", "negrita"] } else { &["texto", "negrita", "apagado"] }));
        titulo.append(&etiqueta(&tipo, &["chip"]));
        let (dicho, tono) = if regla.puesta { (t("Encendida"), "verde") } else { (t("Apagada"), "apagado") };
        titulo.append(&etiqueta(&dicho, &["chico", "negrita", tono]));
        let resumen = columna(2, &[titulo.upcast_ref(), claro(&regla.motivo, &["chico", "secundario"]).upcast_ref()]);
        resumen.set_hexpand(true);

        let detalle = columna(8, &[]);
        detalle.add_css_class("detalle-de-regla");
        let dato = |nombre: String, valor: &gtk::Widget| {
            let nombre = etiqueta(&nombre, &["chico", "apagado"]);
            nombre.set_valign(gtk::Align::Start);
            nombre.set_width_request(150);
            valor.set_hexpand(true);
            detalle.append(&fila(12, &[nombre.upcast_ref(), valor]));
        };
        let codigos = |textos: &[String]| {
            let hechos = columna(4, &[]);
            for texto in textos {
                let uno = claro(texto, &["mono", "orden"]);
                uno.set_halign(gtk::Align::Start);
                uno.set_selectable(true);
                hechos.append(&uno);
            }
            hechos.upcast::<gtk::Widget>()
        };
        let dicho = |texto: &str| claro(texto, &["chico", "secundario"]).upcast::<gtk::Widget>();
        dato(t("Cuándo salta"), &dicho(&regla.cuando));
        dato(t("Quién lo mira"), &dicho(&regla.quien));
        if !regla.ficheros.is_empty() {
            dato(t("Ficheros"), &codigos(&[regla.ficheros.join("  ")]));
        }
        if !regla.patron.is_empty() {
            dato(t("Patrón"), &codigos(std::slice::from_ref(&regla.patron)));
        }
        if !regla.salta.is_empty() {
            dato(t("Ejemplos que casan"), &codigos(&regla.salta));
        }
        if !regla.no_salta.is_empty() {
            dato(t("Ejemplos que no"), &codigos(&regla.no_salta));
        }
        dato(t("Skill"), &dicho(&regla.skill));
        if regla.puesta {
            let como = dicho(&t("Solo en este proyecto y desde tu terminal:"));
            dato(t("Para apagarla"), columna(4, &[&como, orden(&regla.apagar, &self.acciones).upcast_ref()]).upcast_ref());
        }

        let desplegable = gtk::Expander::builder().label_widget(&resumen).child(&detalle).hexpand(true).build();
        desplegable.set_expanded(self.abiertas.borrow().contains(&regla.id));
        desplegable.set_widget_name(&format!("regla-{}", regla.id));
        desplegable.update_property(&[gtk::accessible::Property::Label(&regla.id)]);
        let (suya, id) = (Rc::downgrade(self), regla.id.clone());
        desplegable.connect_expanded_notify(move |desplegable| {
            let Some(suya) = suya.upgrade() else { return };
            if desplegable.is_expanded() {
                suya.abiertas.borrow_mut().insert(id.clone());
            } else {
                suya.abiertas.borrow_mut().remove(&id);
            }
        });
        let hecha = fila(12, &[desplegable.upcast_ref()]);
        if !regla.puesta {
            let (suya, proyecto, id) = (Rc::downgrade(self), proyecto.to_string(), regla.id.clone());
            let encender = boton(None, &t("Encender"), &["boton"], || {});
            encender.set_valign(gtk::Align::Start);
            encender.update_property(&[gtk::accessible::Property::Label(&t_con("Encender {regla}", &[("regla", &regla.id)]))]);
            encender.connect_clicked(move |encender| {
                if let Some(suya) = suya.upgrade() {
                    encender.set_sensitive(false);
                    // El botón pulsado ya no estará: el teclado pasa a su regla.
                    suya.mandar("/api/regla", json!({ "proyecto": proyecto, "regla": id }), &proyecto, format!("regla-{id}"));
                }
            });
            hecha.append(&encender);
        }
        hecha.add_css_class("tarjeta");
        hecha
    }

    /// Aprieta y enseña cómo ha quedado. Si no se puede, dice por qué y vuelve a mirarlo: al fallar se deshace.
    fn mandar(self: &Rc<Self>, ruta: &'static str, cuerpo: Value, proyecto: &str, despues: String) {
        let (suya, proyecto) = (self.clone(), proyecto.to_string());
        glib::spawn_future_local(async move {
            let (contestado, motivo) = match mandar::<Reglas>(&suya.cliente, ruta, cuerpo).await {
                Err(fallo @ Fallo::DelServidor { .. }) => {
                    (pedir(&suya.cliente, con_consulta("/api/reglas", &[("nombre", &proyecto)])).await, Some(fallo.to_string()))
                }
                otra => (otra, None),
            };
            match contestado {
                Ok(datos) => {
                    suya.pintar(&datos, motivo.as_deref());
                    suya.enfocar(&despues);
                }
                Err(fallo) => {
                    suya.dialogo.nodo.close();
                    (suya.al_perder)(fallo);
                }
            }
        });
    }
}
