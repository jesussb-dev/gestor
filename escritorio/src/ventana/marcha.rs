//! El trabajo en marcha del proyecto que se mira: preguntar por sus servicios y sus agentes, mandarles algo, sus registros
//! e informes, lo que en la ventana envejece solo y el idioma.

use super::*;
use crate::agentes::{clave, SIN_CONTESTAR};
use crate::cabecera::nombre_de_herramienta;
use crate::datos::{Agente, Agentes, Cambio, DelAgente, Modelo, Servicios};
use crate::idioma::{self, Textos};
use crate::piezas::{buscar_por_nombre, llevar_a_la_vista};
use crate::registro::{Lectura, Registro};

/// Cada cuánto se pregunta, y cada cuánto si algo está cambiando.
const TRANQUILO: Duration = Duration::from_millis(6000);
const DEPRISA: Duration = Duration::from_millis(2500);
/// Sin ninguno vivo, por los agentes se pregunta una de cada tantas veces: es la consulta más cara.
const VUELTAS_SIN_AGENTES: u32 = 4;
/// Para que «hace 20 s» no se quede viejo, y para la cuota.
const REFRESCO: Duration = Duration::from_secs(5);
const CADA_CUOTA: u32 = 12;

impl Panel {
    /// Minimizada, en otro escritorio o tapada del todo no se ve, y no se pregunta nada.
    fn a_la_vista(&self) -> bool {
        self.ventana.is_mapped() && !self.ventana.is_suspended()
    }

    pub(super) fn atender_a_si_se_ve(self: &Rc<Self>) {
        let panel = Rc::downgrade(self);
        self.ventana.connect_suspended_notify(move |_| {
            if let Some(panel) = panel.upgrade().filter(|panel| panel.a_la_vista()) {
                panel.cargar();
                glib::spawn_future_local(panel.cargar_cuota());
            }
        });
        let (panel, mut veces) = (Rc::downgrade(self), 0);
        glib::timeout_add_local(REFRESCO, move || {
            let Some(panel) = panel.upgrade() else { return glib::ControlFlow::Break };
            veces += 1;
            if panel.a_la_vista() && panel.en_sesion() {
                panel.refrescar_lo_vivo();
                if veces % CADA_CUOTA == 0 {
                    glib::spawn_future_local(panel.cargar_cuota());
                }
            }
            glib::ControlFlow::Continue
        });
    }

    fn refrescar_lo_vivo(&self) {
        let Vista::Terminal(id) = &*self.vista.borrow() else { return };
        let sesiones = self.sesiones.borrow();
        let vivo = sesiones.iter().find(|sesion| sesion.datos.id == *id).and_then(|sesion| sesion.vivo.as_ref());
        if vivo.is_some() && self.con_lado.shows_sidebar() && self.lado.se_ve("vivo") {
            self.columna_viva.refrescar(vivo);
        }
    }

    // ---------- Vigilar ----------

    /// Pregunta ahora y sigue preguntando. Cada llamada deja sin efecto la espera de la anterior.
    pub(super) fn vigilar(self: &Rc<Self>) {
        let vuelta = self.vuelta.get() + 1;
        self.vuelta.set(vuelta);
        let suyo = Rc::downgrade(self);
        glib::spawn_future_local(async move {
            loop {
                let Some(panel) = suyo.upgrade().filter(|panel| panel.vuelta.get() == vuelta) else { return };
                if panel.a_la_vista() {
                    panel.preguntar(vuelta).await;
                }
                let deprisa = panel.registro.borrow().is_some() || panel.marcha.borrow().con_prisa();
                drop(panel);
                glib::timeout_future(if deprisa { DEPRISA } else { TRANQUILO }).await;
            }
        });
    }

    /// Un fallo suelto no se dice ni borra lo que se sabía: se vuelve a preguntar enseguida.
    async fn preguntar(self: &Rc<Self>, vuelta: u64) {
        let Some(nombre) = self.proyecto_que_se_ve() else { return };
        let (con_servicios, existe) =
            self.detalle.borrow().as_ref().map_or((false, false), |detalle| (detalle.servicios > 0, detalle.existe));
        let ruta = |que: &str| con_consulta(que, &[("nombre", &nombre)]);
        // Lo que llega tarde (se ha mandado algo, se mira otro) ya no vale.
        let sigue = || self.vuelta.get() == vuelta && self.proyecto_que_se_ve().as_ref() == Some(&nombre);
        if con_servicios {
            let contestado = pedir::<Servicios>(&self.cliente, ruta("/api/servicios")).await;
            if !sigue() {
                return;
            }
            if let Ok(Servicios { servicios, .. }) = contestado {
                self.poner_servicios(servicios);
            }
        }
        let toca = {
            let marcha = self.marcha.borrow();
            let vivo = marcha.agentes.as_ref().is_none_or(|agentes| agentes.iter().any(|agente| agente.vivo));
            vivo || self.registro.borrow().is_some() || self.sin_agentes.get() >= VUELTAS_SIN_AGENTES
        };
        self.sin_agentes.set(if toca { 0 } else { self.sin_agentes.get() + 1 });
        if existe && toca {
            let contestado = pedir::<Agentes>(&self.cliente, ruta("/api/agentes")).await;
            if !sigue() {
                return;
            }
            if let Ok(Agentes { agentes, tope, modelos }) = contestado {
                {
                    let mut marcha = self.marcha.borrow_mut();
                    (marcha.tope, marcha.modelos) = (Some(tope), modelos);
                }
                self.poner_agentes(agentes);
            }
        }
        let abierto = self.registro.borrow().clone();
        if let Some(abierto) = abierto {
            abierto.releer().await;
        }
    }

    fn poner_servicios(self: &Rc<Self>, servicios: Vec<datos::Servicio>) {
        let cambia = self.marcha.borrow().servicios.as_ref() != Some(&servicios);
        if cambia {
            self.marcha.borrow_mut().servicios = Some(servicios);
            self.pintar_proyecto();
        }
    }

    fn poner_agentes(self: &Rc<Self>, agentes: Vec<Agente>) {
        if self.marcha.borrow().agentes.as_ref() == Some(&agentes) {
            return;
        }
        let antes = self.marcha.borrow_mut().agentes.replace(agentes);
        self.pintar_proyecto();
        let releer = {
            let detalle = self.detalle.borrow();
            let tareas = detalle.as_ref().map_or(&[][..], |detalle| &detalle.tareas);
            self.marcha.borrow().hay_que_releer(antes.as_deref(), tareas)
        };
        if releer {
            self.cargar();
        }
    }

    // ---------- Mandar ----------

    pub(super) fn mandar_al_servicio(self: &Rc<Self>, id: String, que: &'static str) {
        let Some(proyecto) = self.proyecto_que_se_ve() else { return };
        let clave = clave(&proyecto, "servicio", &id);
        let nombre = self.un_servicio(&id).map(|servicio| servicio.nombre);
        let Some(nombre) = nombre.filter(|_| self.marcha.borrow_mut().ocupados.insert(clave.clone())) else { return };
        self.pintar_proyecto();
        let panel = self.clone();
        glib::spawn_future_local(async move {
            let cuerpo = json!({ "proyecto": proyecto, "servicio": id, "accion": que });
            let contestado = mandar::<Servicios>(&panel.cliente, "/api/servicio", cuerpo).await;
            panel.marcha.borrow_mut().ocupados.remove(&clave);
            match contestado {
                Err(fallo) => panel.avisar(&fallo.to_string()),
                Ok(Servicios { servicios, pendiente }) => {
                    if panel.proyecto_que_se_ve().as_ref() == Some(&proyecto) {
                        panel.marcha.borrow_mut().servicios = Some(servicios);
                    }
                    let suyo: [(&str, &dyn std::fmt::Display); 1] = [("servicio", &nombre)];
                    panel.avisar(&match (pendiente, que) {
                        (true, _) => t_con("«{servicio}» tarda: la orden sigue en segundo plano.", &suyo),
                        (_, "arrancar") => t_con("«{servicio}» está arrancando.", &suyo),
                        _ => t_con("«{servicio}» se está parando.", &suyo),
                    });
                }
            }
            panel.pintar_proyecto();
            panel.vigilar();
        });
    }

    fn un_servicio(&self, id: &str) -> Option<datos::Servicio> {
        self.marcha.borrow().servicios.iter().flatten().find(|servicio| servicio.id == id).cloned()
    }

    fn un_agente(&self, id: &str) -> Option<Agente> {
        self.marcha.borrow().agentes.iter().flatten().find(|agente| agente.id == id).cloned()
    }

    pub(super) fn mandar_al_agente(self: &Rc<Self>, id: String, que: &'static str) {
        let Some(proyecto) = self.proyecto_que_se_ve() else { return };
        let clave = clave(&proyecto, "agente", &id);
        if !self.marcha.borrow_mut().ocupados.insert(clave.clone()) {
            return;
        }
        if que == "borrar" {
            self.marcha.borrow_mut().borrando = None;
        }
        self.pintar_proyecto();
        let panel = self.clone();
        glib::spawn_future_local(async move {
            let cuerpo = json!({ "proyecto": proyecto, "accion": que, "id": id });
            let contestado = mandar::<DelAgente>(&panel.cliente, "/api/agente", cuerpo).await;
            panel.marcha.borrow_mut().ocupados.remove(&clave);
            let bien = contestado.is_ok();
            let mismo = panel.proyecto_que_se_ve().as_ref() == Some(&proyecto);
            match contestado {
                Err(fallo) => panel.avisar(&fallo.to_string()),
                Ok(DelAgente { agentes, conservado, .. }) => {
                    if let Some(agentes) = agentes.filter(|_| mismo) {
                        panel.poner_agentes(agentes);
                    }
                    panel.avisar(&match que {
                        "adjuntar" => t("Sesión abierta en una terminal."),
                        "parar" => t("Sesión parada. Su conversación y su rama se conservan."),
                        "conservar" => {
                            let donde = conservado.unwrap_or_default();
                            t_con("Informe y registro conservados en {conservado}.", &[("conservado", &donde)])
                        }
                        _ => t("Agente borrado: su sesión, su worktree y su conversación."),
                    });
                }
            }
            panel.pintar_proyecto();
            if bien && mismo && matches!(que, "conservar" | "borrar") {
                panel.cargar(); // y sigue vigilando
            } else {
                panel.vigilar();
            }
        });
    }

    pub(super) fn lanzar(self: &Rc<Self>, linea: u32, texto: String, modelo: Modelo) {
        let Some(proyecto) = self.proyecto_que_se_ve() else { return };
        let clave = clave(&proyecto, "tarea", &linea.to_string());
        if !self.marcha.borrow_mut().ocupados.insert(clave.clone()) {
            return;
        }
        self.repintar_notas();
        let panel = self.clone();
        glib::spawn_future_local(async move {
            let mut cuerpo = json!({ "proyecto": proyecto, "accion": "lanzar", "linea": linea, "texto": texto });
            cuerpo["herramienta"] = json!(modelo.herramienta);
            if let Some(id) = &modelo.id {
                cuerpo["modelo"] = json!(id);
            }
            let contestado = mandar::<DelAgente>(&panel.cliente, "/api/agente", cuerpo).await;
            panel.marcha.borrow_mut().ocupados.remove(&clave);
            panel.repintar_notas();
            match contestado {
                Err(fallo) => {
                    panel.avisar(&fallo.to_string());
                    if matches!(fallo, Fallo::DelServidor { estado: 409, .. }) {
                        panel.cargar(); // la tarea ya no es la que era
                    }
                }
                Ok(DelAgente { agentes, tope, .. }) => {
                    if let Some(agentes) = agentes.filter(|_| panel.proyecto_que_se_ve().as_ref() == Some(&proyecto)) {
                        panel.poner_agentes(agentes);
                    }
                    let con_que = match (modelo.herramienta.as_str(), &modelo.id) {
                        ("claude-code", None) => None,
                        ("claude-code", Some(_)) => Some(modelo.nombre.clone()),
                        (otra, _) => Some(format!("{} ({})", nombre_de_herramienta(otra), modelo.nombre)),
                    };
                    let lanzado = con_que
                        .map_or_else(|| t("Agente lanzado."), |con| t_con("Agente lanzado con {modelo}.", &[("modelo", &con)]));
                    let tope = tope.unwrap_or_default();
                    let hasta = t_con("Trabaja en su rama y se parará solo a los {tope} minutos.", &[("tope", &tope)]);
                    panel.avisar(&format!("{lanzado} {hasta}"));
                }
            }
            panel.vigilar();
        });
    }

    /// Pregunta en el sitio si se borra ese agente o, con `None`, quita la pregunta.
    pub(super) fn preguntar_por_agente(self: &Rc<Self>, id: Option<String>) {
        let antes = std::mem::replace(&mut self.marcha.borrow_mut().borrando, id.clone());
        let vez = self.preguntas.get() + 1;
        self.preguntas.set(vez);
        self.pintar_proyecto();
        if let Some(id) = &id {
            let nombre = format!("borrar-{id}");
            dar_el_teclado(&self.identidad, &nombre);
            // La pregunta sale al pie de la tarjeta, que puede quedar fuera de lo que se ve.
            if let Some(pregunta) = buscar_por_nombre(self.identidad.upcast_ref(), &nombre) {
                llevar_a_la_vista(&pregunta);
            }
            let suyo = Rc::downgrade(self);
            glib::timeout_add_local_once(SIN_CONTESTAR, move || {
                if let Some(panel) = suyo.upgrade().filter(|panel| panel.preguntas.get() == vez) {
                    panel.marcha.borrow_mut().borrando = None;
                    panel.pintar_proyecto();
                }
            });
        } else if let Some(antes) = antes {
            dar_el_teclado(&self.identidad, &format!("pedir-borrar-{antes}"));
        }
    }

    // ---------- Registros e informes ----------

    /// La ventana donde se leen, si no hay otra delante.
    fn abrir_registro(self: &Rc<Self>, poner: impl FnOnce(&Rc<Registro>)) {
        if self.ventana.visible_dialog().is_some() {
            return;
        }
        let suyo = Rc::downgrade(self);
        let abierto = Registro::nuevo(&self.ventana, self.cliente.clone(), move || {
            let ido = suyo.upgrade().and_then(|panel| panel.registro.take());
            drop(ido);
        });
        self.registro.replace(Some(abierto.clone()));
        poner(&abierto);
        self.vigilar();
    }

    pub(super) fn leer_servicio(self: &Rc<Self>, id: &str) {
        let (Some(proyecto), Some(servicio)) = (self.proyecto_que_se_ve(), self.un_servicio(id)) else { return };
        self.abrir_registro(|abierto| abierto.leer(Lectura::de_servicio(&proyecto, &servicio)));
    }

    pub(super) fn leer_agente(self: &Rc<Self>, id: &str, informe: bool) {
        let (Some(proyecto), Some(agente)) = (self.proyecto_que_se_ve(), self.un_agente(id)) else { return };
        let lectura = if informe {
            Lectura::informe(&proyecto, &agente.tarea, ("id", &agente.id))
        } else {
            Lectura::de_agente(&proyecto, &agente)
        };
        self.abrir_registro(|abierto| abierto.leer(lectura));
    }

    /// El informe que dejó el agente de una tarea por revisar: el conservado o su borrador.
    pub(super) fn leer_informe_de(self: &Rc<Self>, linea: u32) {
        let Some(proyecto) = self.proyecto_que_se_ve() else { return };
        let tarea = self.detalle.borrow().as_ref().and_then(|d| d.tareas.iter().find(|tarea| tarea.linea == linea).cloned());
        let Some(tarea) = tarea else { return };
        let texto = notas::sin_etiquetas(&tarea.texto);
        let titulo = texto.split(" → ").next().unwrap_or_default();
        let cual = match (&tarea.informe, &tarea.borrador) {
            (Some(fichero), _) => ("fichero", fichero.as_str()),
            (None, Some(id)) => ("id", id.as_str()),
            (None, None) => return,
        };
        self.abrir_registro(|abierto| abierto.leer(Lectura::informe(&proyecto, titulo, cual)));
    }

    pub(super) fn ver_informes_guardados(self: &Rc<Self>) {
        let Some(proyecto) = self.proyecto_que_se_ve() else { return };
        let guardados = self.detalle.borrow().as_ref().map(|detalle| detalle.informes.clone()).unwrap_or_default();
        self.abrir_registro(|abierto| abierto.ver_guardados(&proyecto, guardados));
    }

    // ---------- Escena e idioma ----------

    pub(super) fn volver_a_montar(&self, con_escena: bool) {
        montar(&self.ventana, self.cliente.clone(), self.opciones.clone(), con_escena);
    }

    pub(super) fn poner_escena(&self, puesta: bool) {
        if puesta == self.escena.is_some() || self.ventana.visible_dialog().is_some() {
            return;
        }
        self.recordar(|recuerdo| recuerdo.sin_escena = !puesta);
        // Quién pinta la ventana se decide al arrancar (`main.rs`): por el procesador, la escena iría a tirones.
        if puesta && self.ventana.renderer().is_some_and(|quien| quien.type_().name() == "GskCairoRenderer") {
            return self.avisar(&t("La escena 3D vuelve la próxima vez que abras la aplicación."));
        }
        self.volver_a_montar(puesta);
    }

    /// Los textos ya puestos son del idioma de antes: se vuelve a montar la ventana entera, que se queda donde estaba. Las
    /// sesiones son del servidor y llegan otra vez con la foto.
    pub(super) fn cambiar_de_idioma(self: &Rc<Self>, codigo: String) {
        if codigo == idioma::actual().idioma || self.ventana.visible_dialog().is_some() {
            return;
        }
        let panel = self.clone();
        glib::spawn_future_local(async move {
            let hecho = match mandar::<Cambio>(&panel.cliente, "/api/idioma", json!({ "idioma": codigo })).await {
                Ok(_) => pedir::<Textos>(&panel.cliente, "/api/textos".into()).await,
                Err(fallo) => Err(fallo),
            };
            match hecho {
                Err(fallo) => panel.avisar(&fallo.to_string()),
                Ok(textos) => {
                    idioma::poner(textos);
                    panel.volver_a_montar(panel.escena.is_some());
                }
            }
        });
    }
}
