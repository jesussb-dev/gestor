//! La columna de la izquierda: qué es el proyecto, por dónde seguir, sus servicios y sus cifras.

use gtk::prelude::*;

use crate::agentes::{self, Marcha};
use crate::cabecera::nombre_de_herramienta;
use crate::datos::{Contenedor, Coste, Detalle, Herramienta, Servicio, Sesion};
use crate::idioma::{cifra, en_dolares, en_miles, t, t_con};
use crate::md;
use crate::notas::sin_etiquetas;
use crate::piezas::{
    bajado, barra, boton, boton_con, columna, columnas_de_coste, dar_el_teclado, etiqueta, fila, icono, luz, medidor, muelle,
    parrafo, reparto, rosco, sin_perder_el_teclado, trazos, vaciar, Renglones, CORAL, ENLACE, ORO, TINTA_3, VERDE, VIOLETA,
};
use crate::sesiones::{botones_de_reanudar, maximo_de, Contenido};
use crate::tiempo::cuando;
use crate::ventana::{Accion, Acciones};

/// «Abrir con»: las herramientas que ManAgents ha encontrado. Las que no se pueden usar, tachadas; al pulsarlas dicen por qué.
fn abrir_con(d: &Detalle, elegida: &Herramienta, acciones: &Acciones) -> gtk::Box {
    let grupo = fila(0, &[]);
    grupo.add_css_class("abrir-con");
    for herramienta in &d.herramientas {
        let (suyas, nombre) = (acciones.clone(), herramienta.nombre.clone());
        let rotulo = etiqueta(nombre_de_herramienta(&nombre), &[]);
        let boton = boton_con(&rotulo, &[], move || suyas(Accion::ElegirHerramienta(nombre.clone())));
        if !herramienta.disponible {
            boton.add_css_class("sin-poder");
        } else if herramienta == elegida {
            boton.add_css_class("elegida");
        }
        boton.set_tooltip_text(herramienta.motivo.as_deref());
        grupo.append(&boton);
    }
    let rotulo = etiqueta(&t("Abrir con"), &["menor"]);
    rotulo.set_hexpand(true);
    rotulo.set_xalign(0.0);
    fila(8, &[rotulo.upcast_ref(), grupo.upcast_ref()])
}

/// La columna se vuelve a pintar sola cuando cambia algo de lo que está en marcha: el teclado se queda donde estaba o, si
/// ese botón ya no está (el de arrancar, al arrancar), en el registro de lo mismo.
pub fn pintar(todo: &gtk::Box, contenido: &Contenido, acciones: &Acciones) {
    let Some(perdido) = sin_perder_el_teclado(todo, || poner(todo, contenido, acciones)) else { return };
    let de_que = ["pedir-borrar-", "no-borrar-", "borrar-", "arrancar-", "parar-", "conservar-", "adjuntar-"];
    if let Some(suyo) = de_que.iter().find_map(|que| perdido.strip_prefix(que)) {
        dar_el_teclado(todo, &format!("registro-{suyo}"));
    }
}

fn poner(todo: &gtk::Box, contenido: &Contenido, acciones: &Acciones) {
    let Contenido { detalle: d, herramienta, sin_poder, marcha, coste, aviso, abiertas } = *contenido;
    vaciar(todo);
    let hacer = |accion: Accion| {
        let acciones = acciones.clone();
        move || acciones(accion.clone())
    };
    todo.append(&parrafo(&gtk::glib::markup_escape_text(&d.nombre), &["nombre-de-proyecto"]));
    if !d.resumen.is_empty() {
        todo.append(&bajado(11, parrafo(&md::en_linea(&d.resumen), &["texto"])));
    }
    let chips = bajado(13, Renglones::nuevos(8, 8));
    if !d.estado.is_empty() {
        let estado = fila(6, &[luz(6, VERDE, true).upcast_ref(), etiqueta(&d.estado, &[]).upcast_ref()]);
        estado.add_css_class("chip");
        estado.add_css_class("activo");
        chips.append(&estado);
    }
    let casa = gtk::glib::home_dir();
    let ruta = d.ruta.strip_prefix(&*casa.to_string_lossy()).map_or(d.ruta.clone(), |resto| format!("~{resto}"));
    let carpeta = parrafo(&gtk::glib::markup_escape_text(&ruta), &["mono"]);
    let carpeta = fila(6, &[icono(trazos::CARPETA, 12).upcast_ref(), carpeta.upcast_ref()]);
    carpeta.add_css_class("chip");
    chips.append(&carpeta);
    todo.append(&chips);
    if !d.existe {
        todo.append(&bajado(11, parrafo(&t("Esta carpeta no existe: corrige «ruta» en la ficha."), &["texto", "coral"])));
    }

    let rotulo = if d.tiene_ficha { t("Nueva sesión") } else { t("Crear ficha") };
    let dentro = fila(8, &[icono(trazos::MAS, 19).upcast_ref(), etiqueta(&rotulo, &[]).upcast_ref()]);
    dentro.set_halign(gtk::Align::Center);
    todo.append(&bajado(19, boton_con(&dentro, &["principal"], hacer(Accion::Nueva))));
    if let Some(herramienta) = herramienta {
        if d.herramientas.len() > 1 {
            todo.append(&bajado(11, abrir_con(d, herramienta, acciones)));
        }
        if let Some(Herramienta { nombre, motivo, .. }) = sin_poder {
            let (nombre, motivo) = (nombre_de_herramienta(nombre), motivo.as_deref().unwrap_or_default());
            let porque = t_con("{herramienta} no se puede usar. {motivo}", &[("herramienta", &nombre), ("motivo", &motivo)]);
            todo.append(&bajado(8, parrafo(&gtk::glib::markup_escape_text(&porque), &["menor", "coral"])));
        }
        if herramienta.continuar_ultima {
            let dentro = etiqueta(&t("Continuar la última de esta carpeta"), &["enlazado"]);
            let continuar = bajado(8, boton_con(&dentro, &["suelto"], hacer(Accion::Continuar)));
            continuar.set_halign(gtk::Align::Center);
            todo.append(&continuar);
        }
    }
    let fuera = fila(6, &[icono(trazos::FUERA, 12).upcast_ref(), etiqueta(&t("Abrir en Konsole"), &["enlazado"]).upcast_ref()]);
    let fuera = bajado(8, boton_con(&fuera, &["suelto"], hacer(Accion::EnKonsole(None))));
    fuera.set_halign(gtk::Align::Center);
    todo.append(&fuera);

    if let Some(arranque) = &d.arranque {
        let que = parrafo(&t("Arranca con el resumen de la bóveda"), &["menor"]);
        que.set_hexpand(true);
        let cuanto = etiqueta(&format!("≈ {} tokens", en_miles(arranque.tokens)), &["chico", "negrita", "cifras"]);
        cuanto.set_valign(gtk::Align::Start);
        todo.append(&bajado(11, fila(8, &[que.upcast_ref(), cuanto.upcast_ref()])));
        let lleno = bajado(6, barra(arranque.caracteres as f64 / arranque.tope.max(1) as f64, 6, ORO, 60));
        lleno.set_tooltip_text(Some(&t_con(
            "{n} de {tope} caracteres",
            &[("n", &cifra(arranque.caracteres)), ("tope", &cifra(arranque.tope))],
        )));
        todo.append(&lleno);
    } else {
        let como = t("Abre una sesión de Claude Code que redacta la ficha con las plantillas de la bóveda.");
        todo.append(&bajado(11, parrafo(&como, &["menor"])));
    }

    // Lo siguiente que toca: lo que dejó apuntado la bitácora o, si no, la primera tarea abierta.
    let primera = d.tareas.iter().find(|tarea| !tarea.hecha);
    let siguiente = match (&d.seguir_por, primera) {
        (Some(seguir), _) => Some((t("Por dónde seguir"), seguir.texto.clone(), seguir.entrada.clone(), "bitacora")),
        (None, Some(tarea)) => {
            let texto = sin_etiquetas(&tarea.texto).split(" → ").next().unwrap_or_default().to_string();
            Some((t("Lo primero de la lista"), texto, t("Ver todas las tareas"), "tareas"))
        }
        (None, None) => None,
    };
    if let Some((titulo, texto, pie, cara)) = siguiente {
        let titulo = fila(8, &[icono(trazos::BRUJULA, 16).upcast_ref(), etiqueta(&titulo, &["mediano", "negrita"]).upcast_ref()]);
        titulo.add_css_class("oro");
        let pie = parrafo(&gtk::glib::markup_escape_text(&pie), &["chico", "enlace", "subrayado"]);
        pie.set_hexpand(true);
        let ir = fila(4, &[pie.upcast_ref(), icono(trazos::FLECHA, 12).upcast_ref()]);
        ir.add_css_class("enlace");
        let ir = bajado(9, boton_con(&ir, &["suelto"], hacer(Accion::VerCara(cara.into()))));
        let tarjeta = columna(
            0,
            &[titulo.upcast_ref(), bajado(8, parrafo(&md::en_linea(&texto), &["texto"])).upcast_ref(), ir.upcast_ref()],
        );
        tarjeta.add_css_class("seguir");
        todo.append(&bajado(19, tarjeta));
    }

    if d.servicios > 0 {
        let servicios = marcha.servicios.as_deref().unwrap_or_default();
        let arriba = servicios.iter().filter(|servicio| servicio.estado == "en_marcha").count();
        let resumen = t_con("{arriba} de {n} en marcha", &[("arriba", &arriba), ("n", &servicios.len())]);
        let titulo = fila(
            8,
            &[
                icono(trazos::SERVIDOR, 16).upcast_ref(),
                etiqueta(&t("Servicios"), &["mediano", "negrita"]).upcast_ref(),
                muelle().upcast_ref(),
                etiqueta(&if servicios.is_empty() { String::new() } else { resumen }, &["menor", "cifras"]).upcast_ref(),
            ],
        );
        titulo.add_css_class("secundario");
        todo.append(&bajado(19, titulo));
        if servicios.is_empty() {
            todo.append(&bajado(8, parrafo(&t("Preguntando a docker y a systemd…"), &["menor"])));
        }
        for (i, servicio) in servicios.iter().enumerate() {
            todo.append(&bajado(if i == 0 { 9 } else { 8 }, un_servicio(&d.nombre, servicio, marcha, acciones)));
        }
    }
    if let Some(suyos) = agentes::bloque(&d.nombre, marcha, acciones) {
        todo.append(&bajado(19, suyos));
    }
    if !d.informes.is_empty() {
        let cuantos = etiqueta(&d.informes.len().to_string(), &["cuenta"]);
        let dentro = fila(
            8,
            &[
                icono(trazos::DOCUMENTO, 16).upcast_ref(),
                etiqueta(&t("Informes guardados"), &["negrita"]).upcast_ref(),
                muelle().upcast_ref(),
                cuantos.upcast_ref(),
                icono(trazos::FLECHA, 13).upcast_ref(),
            ],
        );
        let abrir = boton_con(&dentro, &["tarjeta", "de-guardado"], hacer(Accion::InformesGuardados));
        abrir.set_widget_name("informes-guardados");
        let que = t("Los informes y registros de los agentes que diste por buenos, en Informes/ del proyecto");
        abrir.set_tooltip_text(Some(&que));
        todo.append(&bajado(13, abrir));
    }

    if let Some(ultima) = d.sesiones.first() {
        let maximo = maximo_de(&d.sesiones, aviso);
        let pesada = ultima.contexto.is_some_and(|n| n >= aviso);
        let fecha = fila(4, &[icono(trazos::RELOJ, 12).upcast_ref(), etiqueta(&cuando(&ultima.fecha), &[]).upcast_ref()]);
        let arriba = fila(8, &[etiqueta(&t("Última sesión"), &[]).upcast_ref(), muelle().upcast_ref(), fecha.upcast_ref()]);
        arriba.add_css_class("menor");
        let tokens = etiqueta(&ultima.contexto.map_or("—".into(), en_miles), &["texto", "gorda", "cifras"]);
        if pesada {
            tokens.add_css_class("coral");
        }
        let barra = medidor(ultima.contexto.unwrap_or(0) as f64 / maximo, aviso as f64 / maximo, pesada);
        let titulo = parrafo(&gtk::glib::markup_escape_text(&ultima.nombre()), &["texto", "negrita"]);
        let suya = columna(
            0,
            &[
                arriba.upcast_ref(),
                bajado(6, titulo).upcast_ref(),
                bajado(8, fila(9, &[barra.upcast_ref(), tokens.upcast_ref()])).upcast_ref(),
            ],
        );
        if pesada {
            suya.append(&bajado(8, parrafo(&t("Pasa del umbral: sale más barato abrir una nueva."), &["chico", "coral"])));
        }
        suya.append(&bajado(9, botones_de_reanudar(ultima, abiertas, acciones)));
        suya.add_css_class("tarjeta");
        todo.append(&bajado(9, suya));
    }
    todo.append(&bajado(15, indicadores(d, coste, aviso)));

    let obsidian =
        fila(6, &[icono(trazos::FUERA, 14).upcast_ref(), etiqueta(&t("Abrir en Obsidian"), &["enlazado"]).upcast_ref()]);
    let obsidian = bajado(15, boton_con(&obsidian, &["suelto", "texto", "enlace"], hacer(Accion::Obsidian)));
    obsidian.set_halign(gtk::Align::Start);
    if d.notas.is_some() {
        todo.append(&obsidian);
    }
    let del_pie = |trazo, texto: String, clases: &[&str], accion| {
        let dentro = fila(6, &[icono(trazo, 13).upcast_ref(), etiqueta(&texto, &[]).upcast_ref()]);
        boton_con(&dentro, clases, hacer(accion))
    };
    let pie = fila(8, &[]);
    if d.existe {
        pie.append(&del_pie(trazos::ESCUDO, t("Reglas…"), &["suelto"], Accion::Reglas));
    }
    pie.append(&muelle());
    pie.append(&del_pie(trazos::PAPELERA, t("Borrar proyecto…"), &["suelto", "peligro"], Accion::BorrarProyecto));
    pie.add_css_class("pie-de-proyecto");
    todo.append(&bajado(22, pie));
}

/// Cómo se llama y cómo se ve el estado de un servicio: su nombre, el color de la luz, si brilla y el del texto.
fn aspecto(estado: &str) -> (String, &'static str, bool, &'static str) {
    match estado {
        "en_marcha" => (t("En marcha"), VERDE, true, "verde"),
        "arrancando" => (t("Arrancando…"), ORO, true, "oro"),
        "parando" => (t("Parando…"), ORO, true, "oro"),
        "fallido" => (t("Ha fallado"), CORAL, true, "coral"),
        "incompleto" => (t("Incompleto"), CORAL, true, "coral"),
        "externo" => (t("Puerto ocupado"), ORO, false, "oro"),
        "parado" => (t("Parado"), "#444b69", false, "menor"),
        _ => (t("No se sabe"), "#444b69", false, "menor"),
    }
}

/// De un contenedor, el color de su chip y si va apagado.
fn de_contenedor(contenedor: &Contenedor) -> (&'static str, bool) {
    match (contenedor.estado.as_str(), contenedor.salud.as_str()) {
        ("restarting" | "dead", _) | (_, "unhealthy") => ("coral", false),
        ("running", "starting") => ("oro", false),
        ("running", _) => ("verde", false),
        _ => ("menor", true),
    }
}

fn un_servicio(proyecto: &str, servicio: &Servicio, marcha: &Marcha, acciones: &Acciones) -> gtk::Widget {
    let ocupado = marcha.ocupado(proyecto, "servicio", &servicio.id);
    let (mut estado, tono, encendida, mut clase) = aspecto(&servicio.estado);
    if ocupado {
        (estado, clase) = (t("Enviando la orden…"), "oro");
    }
    let nombre = Renglones::nuevos(8, 0);
    nombre.append(&etiqueta(&servicio.nombre, &["texto", "negrita"]));
    if let Some(puerto) = servicio.puerto {
        if servicio.estado == "en_marcha" {
            let suyas = acciones.clone();
            let dentro = etiqueta(&format!("localhost:{puerto}"), &["mono", "subrayado"]);
            let abrir = boton_con(&dentro, &["suelto", "enlace"], move || {
                suyas(Accion::AbrirEnlace(format!("http://localhost:{puerto}/")))
            });
            abrir.set_widget_name(&format!("abrir-{}", servicio.id));
            nombre.append(&abrir);
        } else {
            nombre.append(&etiqueta(&format!(":{puerto}"), &["mono", "menor"]));
        }
    }
    let textos = columna(2, &[nombre.upcast_ref(), etiqueta(&estado, &["chico", "negrita", clase]).upcast_ref()]);
    if !servicio.detalle.is_empty() {
        textos.append(&parrafo(&gtk::glib::markup_escape_text(&servicio.detalle), &["menor"]));
    }
    if servicio.estado != "parado" && !servicio.contenedores.is_empty() {
        let chips = bajado(6, Renglones::nuevos(5, 5));
        for contenedor in &servicio.contenedores {
            let (clase, apagado) = de_contenedor(contenedor);
            let chip = etiqueta(&contenedor.servicio, &["mono", "contenedor", clase]);
            chip.set_opacity(if apagado { 0.55 } else { 1.0 });
            let partes = [contenedor.estado.as_str(), contenedor.salud.as_str()];
            let partes: Vec<&str> = partes.into_iter().filter(|parte| !parte.is_empty()).collect();
            chip.set_tooltip_text(Some(&partes.join(" · ")));
            chips.append(&chip);
        }
        textos.append(&chips);
    }
    textos.set_hexpand(true);
    let punto = bajado(6, luz(9, tono, encendida));
    punto.set_valign(gtk::Align::Start);

    let uno = |trazo, texto: String, nombre: &str, accion: Accion| {
        let acciones = acciones.clone();
        let hecho = boton(Some(trazo), &texto, &["boton"], move || acciones(accion.clone()));
        hecho.set_widget_name(&format!("{nombre}-{}", servicio.id));
        hecho
    };
    let mandar = |trazo, texto: String, que: &'static str| {
        let hecho = uno(trazo, texto, que, Accion::MandarAlServicio { id: servicio.id.clone(), que });
        hecho.set_sensitive(!ocupado && servicio.estado != "parando");
        hecho
    };
    let mut botones: Vec<gtk::Widget> = Vec::new();
    if matches!(servicio.estado.as_str(), "parado" | "fallido" | "incompleto" | "desconocido") {
        botones.push(mandar(trazos::REPRODUCIR, t("Arrancar"), "arrancar").upcast());
    }
    if matches!(servicio.estado.as_str(), "en_marcha" | "arrancando" | "parando" | "incompleto") {
        botones.push(mandar(trazos::PARAR, t("Parar"), "parar").upcast());
    }
    let leer = uno(trazos::DOCUMENTO, t("Registro"), "registro", Accion::LeerServicio(servicio.id.clone())).upcast();
    // Los tres a la vez no caben en una fila, y ensancharían la columna.
    let botones: gtk::Widget = if botones.len() > 1 {
        let varias = Renglones::nuevos(8, 8);
        botones.iter().chain([&leer]).for_each(|boton| varias.append(boton));
        varias.upcast()
    } else {
        botones.extend([muelle().upcast(), leer]);
        fila(8, &botones.iter().collect::<Vec<_>>()).upcast()
    };
    let hecho = columna(11, &[fila(9, &[punto.upcast_ref(), textos.upcast_ref()]).upcast_ref(), &botones]);
    hecho.add_css_class("tarjeta");
    hecho.upcast()
}

/// Lo abierto de cada ámbito, en el orden en que aparecen.
fn por_ambito(d: &Detalle) -> Vec<(String, usize)> {
    let mut grupos: Vec<(String, usize)> = Vec::new();
    for tarea in d.tareas.iter().filter(|tarea| !tarea.hecha) {
        let ambito = if tarea.ambito.is_empty() { t("Sin ámbito") } else { tarea.ambito.clone() };
        match grupos.iter_mut().find(|(suyo, _)| *suyo == ambito) {
            Some((_, n)) => *n += 1,
            None => grupos.push((ambito, 1)),
        }
    }
    grupos
}

fn indicadores(d: &Detalle, libro: Option<&Coste>, aviso: u64) -> gtk::Widget {
    let tarjeta = |titulo: String| {
        let hecha = columna(0, &[etiqueta(&titulo, &["menor"]).upcast_ref()]);
        hecha.add_css_class("tarjeta");
        hecha
    };
    let numero = |texto: &str| {
        let hecho = etiqueta(texto, &["numero"]);
        hecho.set_hexpand(true);
        hecho
    };
    let en_lista = d.en_lista();
    let pesadas = en_lista.iter().filter(|s| s.contexto.is_some_and(|n| n >= aviso)).count();
    let umbral = en_miles(aviso);
    let sesiones = tarjeta(t("Sesiones"));
    let cuantas = en_lista.len();
    let cifras = fila(8, &[numero(&cuantas.to_string()).upcast_ref(), rosco(pesadas, cuantas).upcast_ref()]);
    sesiones.append(&bajado(4, cifras));
    let dicho = match (cuantas, pesadas) {
        (0, _) => t("Ninguna todavía"),
        (_, 0) => t_con("Ninguna pasa de {tokens}", &[("tokens", &umbral)]),
        (_, 1) => t_con("1 pasa de {tokens}", &[("tokens", &umbral)]),
        (_, n) => t_con("{n} pasan de {tokens}", &[("n", &n), ("tokens", &umbral)]),
    };
    sesiones.append(&bajado(6, parrafo(&dicho, &["chico", if pesadas > 0 { "coral" } else { "secundario" }])));

    let tareas = tarjeta(t("Tareas abiertas"));
    let grupos = por_ambito(d);
    tareas.append(&bajado(4, numero(&grupos.iter().map(|(_, n)| n).sum::<usize>().to_string())));
    if grupos.is_empty() {
        let dicho = if d.tiene_ficha { t("Nada pendiente") } else { t("Sin ficha") };
        tareas.append(&bajado(6, parrafo(&dicho, &["chico", "secundario"])));
    } else {
        let tono = |i: usize| [ENLACE, VIOLETA, ORO, TINTA_3][i.min(3)];
        tareas.append(&bajado(9, reparto(grupos.iter().enumerate().map(|(i, (_, n))| (*n, tono(i))).collect())));
        let claves = bajado(8, Renglones::nuevos(11, 2));
        for (i, (ambito, n)) in grupos.iter().enumerate() {
            let clave = parrafo(&gtk::glib::markup_escape_text(&format!("{ambito} {n}")), &["chico", "secundario"]);
            claves.append(&fila(6, &[luz(6, tono(i), false).upcast_ref(), clave.upcast_ref()]));
        }
        tareas.append(&claves);
    }

    let rejilla = gtk::Grid::builder().column_homogeneous(true).column_spacing(9).row_spacing(9).build();
    rejilla.attach(&sesiones, 0, 0, 1, 1);
    rejilla.attach(&tareas, 1, 0, 1, 1);
    if cuantas > 0 {
        let gastado = tarjeta(t("Coste de estas sesiones"));
        let suma: f64 = d.sesiones.iter().filter_map(|s| s.coste).sum();
        let columnas = columnas_de_coste(alturas_de_coste(&d.sesiones, aviso));
        columnas.set_tooltip_text(Some(&t("Coste de cada sesión, de la más antigua a la más reciente")));
        let cifras = fila(11, &[numero(&en_dolares(suma)).upcast_ref(), columnas.upcast_ref()]);
        cifras.set_homogeneous(true);
        cifras.first_child().unwrap().set_valign(gtk::Align::End);
        gastado.append(&bajado(4, cifras));
        rejilla.attach(&gastado, 0, 1, 2, 1);
    }
    if let Some(libro) = libro {
        let acumulado = tarjeta(t("Coste acumulado"));
        let meses = columna(0, &[]);
        for (mes, suyo) in libro.por_mes.iter().rev().take(3) {
            let uno = etiqueta(&format!("{mes} {}", en_dolares(suyo.coste)), &["chico", "secundario", "cifras"]);
            uno.set_xalign(1.0);
            meses.append(&uno);
        }
        if libro.sin_precio {
            meses.append(&etiqueta(&t("y tokens sin precio"), &["chico", "secundario"]));
        }
        let total = numero(&en_dolares(libro.coste));
        total.set_valign(gtk::Align::End);
        acumulado.append(&bajado(4, fila(11, &[total.upcast_ref(), meses.upcast_ref()])));
        acumulado.set_tooltip_text(Some(&t("Del libro de coste de ManAgents: no se pierde al borrar sesiones")));
        rejilla.attach(&acumulado, 0, 2, 2, 1);
    }
    rejilla.upcast()
}

/// Lo que mide la columna de cada sesión, por la raíz de su coste frente al mayor, y si pasa del umbral.
fn alturas_de_coste(sesiones: &[Sesion], aviso: u64) -> Vec<(f64, bool)> {
    let mut puestas: Vec<&Sesion> = sesiones.iter().collect();
    puestas.sort_by(|a, b| a.fecha.cmp(&b.fecha));
    let mayor = puestas.iter().filter_map(|s| s.coste).fold(0.01, f64::max);
    puestas.iter().map(|s| ((s.coste.unwrap_or(0.0) / mayor).sqrt(), s.contexto.is_some_and(|n| n >= aviso))).collect()
}

#[cfg(test)]
mod pruebas {
    use super::*;

    #[test]
    fn un_contenedor_que_corre_sin_salud_no_esta_bien() {
        let como = |estado: &str, salud: &str| {
            de_contenedor(&Contenedor { servicio: "db".into(), estado: estado.into(), salud: salud.into() })
        };
        assert_eq!([como("running", ""), como("running", "healthy")], [("verde", false); 2]);
        assert_eq!(como("running", "starting"), ("oro", false));
        assert_eq!([como("running", "unhealthy"), como("restarting", "")], [("coral", false); 2]);
        assert_eq!([como("exited", ""), como("created", "")], [("menor", true); 2]);
    }

    #[test]
    fn las_columnas_de_coste_van_de_la_mas_antigua_a_la_mas_reciente() {
        let una = |fecha: &str, contexto, coste| Sesion {
            id: fecha.into(),
            titulo: String::new(),
            fecha: fecha.into(),
            contexto,
            coste,
            rama: String::new(),
            herramienta: "claude-code".into(),
            hilo: fecha.into(),
            borrable: true,
            enlazadas: 1,
        };
        let sesiones =
            [una("2026-12-03", Some(10), Some(4.0)), una("2026-12-01", Some(90), Some(16.0)), una("2026-12-02", None, None)];
        assert_eq!(alturas_de_coste(&sesiones, 50), [(1.0, true), (0.0, false), (0.5, false)]);
    }
}
