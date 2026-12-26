//! Lo que contesta la API, con los nombres que le pone `managents/servidor.py`.

use crate::idioma::t;
use serde::Deserialize;

#[derive(Debug, Clone, Default, Deserialize)]
pub struct Proyectos {
    pub proyectos: Vec<Proyecto>,
    pub aviso_contexto: u64,
    pub carpeta: String,
}

#[derive(Debug, Clone, Deserialize)]
pub struct Proyecto {
    pub nombre: String,
    pub resumen: String,
    pub estado: String,
    pub existe: bool,
    pub tiene_ficha: bool,
    pub tareas_abiertas: u32,
    pub sesiones: u32,
    pub planetas: u32,
}

#[derive(Debug, Clone, Deserialize)]
pub struct Detalle {
    pub nombre: String,
    pub resumen: String,
    pub estado: String,
    pub ruta: String,
    pub existe: bool,
    pub tiene_ficha: bool,
    pub servicios: u32,
    pub sesiones: Vec<Sesion>,
    pub planetas: Vec<Hilo>,
    pub tareas: Vec<Tarea>,
    pub archivadas: u32,
    pub ficha: String,
    pub bitacora: Vec<Entrada>,
    pub arranque: Option<Arranque>,
    pub seguir_por: Option<SeguirPor>,
    pub actualizada: Option<String>,
    /// La carpeta de la bóveda, si tiene ficha.
    pub notas: Option<String>,
    /// Las listas de sesiones que no se pudieron leer.
    #[serde(default)]
    pub aviso_sesiones: Vec<String>,
    /// Con qué se puede abrir una sesión nueva, y lo que hay en el equipo pero no se puede usar.
    pub herramientas: Vec<Herramienta>,
    /// La que se usa si no se elige otra.
    pub herramienta: String,
    /// Los que se conservaron en `Informes/`.
    #[serde(default)]
    pub informes: Vec<Guardado>,
}

#[derive(Debug, Clone, PartialEq, Deserialize)]
pub struct Herramienta {
    pub nombre: String,
    /// Sabe seguir la última sesión de una carpeta.
    pub continuar_ultima: bool,
    pub disponible: bool,
    /// Por qué no se puede usar.
    pub motivo: Option<String>,
}

impl Detalle {
    /// Una fila por planeta: su sesión más reciente, con el coste de todas las que enlaza `/clear`.
    pub fn en_lista(&self) -> Vec<Sesion> {
        let suya = |hilo: &Hilo| {
            let ultima = self.sesiones.iter().find(|sesion| sesion.id == hilo.sesion)?;
            Some(Sesion { coste: hilo.coste, enlazadas: hilo.sesiones, ..ultima.clone() })
        };
        self.planetas.iter().filter_map(suya).collect()
    }

    /// Con la que se abre: la que se haya elegido, si se puede usar, o la del proyecto. Sin ficha no se elige.
    pub fn herramienta_elegida(&self, elegida: Option<&str>) -> Option<&Herramienta> {
        let disponible = |nombre: &str| self.herramientas.iter().find(|una| una.disponible && una.nombre == nombre);
        elegida.and_then(disponible).or_else(|| disponible(&self.herramienta)).filter(|_| self.tiene_ficha)
    }
}

#[derive(Debug, Clone, Deserialize)]
pub struct Sesion {
    pub id: String,
    pub titulo: String,
    pub fecha: String,
    pub contexto: Option<u64>,
    pub coste: Option<f64>,
    pub rama: String,
    pub herramienta: String,
    /// El de su planeta: el mismo para las que enlaza `/clear`.
    pub hilo: String,
    /// Su herramienta sabe borrarla.
    #[serde(default)]
    pub borrable: bool,
    /// En la lista, cuántas enlaza `/clear` en su hilo.
    #[serde(skip)]
    pub enlazadas: u32,
}

/// Una sesión recién abierta aún no tiene título.
fn o_sin_titulo(titulo: &str) -> String {
    if titulo.is_empty() {
        t("Sin título")
    } else {
        titulo.into()
    }
}

impl Sesion {
    pub fn nombre(&self) -> String {
        o_sin_titulo(&self.titulo)
    }
}

/// Las sesiones que enlaza `/clear`: un planeta, con lo de la más reciente y el coste de todas.
#[derive(Debug, Clone, Deserialize)]
pub struct Hilo {
    pub id: String,
    /// La más reciente.
    pub sesion: String,
    pub titulo: String,
    pub contexto: Option<u64>,
    pub coste: Option<f64>,
    /// Cuántas son.
    pub sesiones: u32,
}

impl Hilo {
    pub fn nombre(&self) -> String {
        o_sin_titulo(&self.titulo)
    }
}

/// El planeta de una sesión abierta. Con `/clear` es otra sesión, y hasta que sale en la lista vale el de `antes`.
pub fn planeta_de(sesiones: &[Sesion], sesion: &str, antes: Option<&str>) -> String {
    let en_la_lista = |id: &str| sesiones.iter().find(|una| una.id == id).map(|una| una.hilo.clone());
    let el_de_antes = || antes.map(|id| en_la_lista(id).unwrap_or_else(|| id.into()));
    en_la_lista(sesion).or_else(el_de_antes).unwrap_or_else(|| sesion.into())
}

#[derive(Debug, Clone, Deserialize)]
pub struct Tarea {
    pub linea: u32,
    pub ambito: String,
    pub texto: String,
    pub hecha: bool,
    pub auto: bool,
    pub revisar: bool,
    /// De una por revisar, el informe conservado de su agente (su fichero) o, si aún no lo está, el agente que lo dejó.
    #[serde(default)]
    pub informe: Option<String>,
    #[serde(default)]
    pub borrador: Option<String>,
}

/// Lo que contesta marcar una tarea o archivar las hechas.
#[derive(Debug, Clone, Deserialize)]
pub struct Cambiadas {
    pub tareas: Vec<Tarea>,
    pub archivadas: Option<u32>,
    pub movidas: Option<u32>,
}

#[derive(Debug, Clone, Deserialize)]
pub struct Archivadas {
    pub archivadas: Vec<Archivada>,
}

#[derive(Debug, Clone, Deserialize)]
pub struct Archivada {
    /// Vacía si se apuntó a mano sin ella.
    pub fecha: String,
    pub texto: String,
}

/// Qué se borraría con un proyecto, qué conviene saber antes y qué lo impide.
#[derive(Debug, Clone, Deserialize)]
pub struct Baja {
    pub proyecto: String,
    pub carpeta: Option<String>,
    pub notas: Option<String>,
    pub impedimentos: Vec<String>,
    pub avisos: Vec<String>,
}

#[derive(Debug, Clone, Deserialize)]
pub struct Reglas {
    pub proyecto: String,
    pub controles: Vec<Control>,
    pub reglas: Vec<Regla>,
    /// Por qué no se pueden leer las reglas, si hay una mal escrita.
    pub rota: String,
    pub activas: bool,
    /// Activar pondría algo.
    pub falta: bool,
    /// La orden que quita los controles.
    pub desactivar: String,
    /// Recién activadas, qué se ha puesto.
    #[serde(default)]
    pub hecho: Vec<String>,
}

#[derive(Debug, Clone, Deserialize)]
pub struct Control {
    pub nombre: String,
    /// `None`: no se exige.
    pub puesto: Option<bool>,
    pub detalle: String,
}

#[derive(Debug, Clone, Deserialize)]
pub struct Regla {
    pub id: String,
    pub skill: String,
    pub tipo: String,
    pub motivo: String,
    pub cuando: String,
    pub quien: String,
    pub ficheros: Vec<String>,
    pub patron: String,
    pub salta: Vec<String>,
    pub no_salta: Vec<String>,
    pub puesta: bool,
    /// La orden que la apaga.
    pub apagar: String,
}

#[derive(Debug, Clone, Deserialize)]
pub struct Entrada {
    pub titulo: String,
    pub cuerpo: String,
}

/// Lo que ocupa el resumen con el que arranca una sesión nueva, frente a su tope.
#[derive(Debug, Clone, Deserialize)]
pub struct Arranque {
    pub caracteres: u64,
    pub tokens: u64,
    pub tope: u64,
}

#[derive(Debug, Clone, Deserialize)]
pub struct SeguirPor {
    pub texto: String,
    pub entrada: String,
}

#[derive(Debug, Clone, Deserialize)]
pub struct Servicios {
    pub servicios: Vec<Servicio>,
    /// Al mandarle algo: tarda, y la orden sigue en segundo plano.
    #[serde(default)]
    pub pendiente: bool,
}

#[derive(Debug, Clone, PartialEq, Deserialize)]
pub struct Servicio {
    pub id: String,
    /// `compose` o `proceso`.
    pub tipo: String,
    pub nombre: String,
    pub puerto: Option<u16>,
    pub estado: String,
    pub detalle: String,
    pub contenedores: Vec<Contenedor>,
}

#[derive(Debug, Clone, PartialEq, Deserialize)]
pub struct Contenedor {
    pub servicio: String,
    pub estado: String,
    /// Vacía si no la comprueba.
    pub salud: String,
}

/// Las sesiones en segundo plano de un proyecto y con qué se puede lanzar otra.
#[derive(Debug, Clone, Deserialize)]
pub struct Agentes {
    pub agentes: Vec<Agente>,
    /// Los minutos que puede trabajar uno.
    pub tope: u32,
    pub modelos: Vec<Modelo>,
}

#[derive(Debug, Clone, PartialEq, Deserialize)]
pub struct Agente {
    pub id: String,
    /// Vacía si la sesión no tiene nombre.
    pub tarea: String,
    /// Lo lanzó ManAgents.
    pub auto: bool,
    pub estado: String,
    pub vivo: bool,
    pub desde: Option<String>,
    pub rama: Option<String>,
    pub herramienta: String,
    pub adjuntable: bool,
    /// Su informe está en `Informes/`.
    #[serde(default)]
    pub conservado: bool,
}

#[derive(Debug, Clone, PartialEq, Deserialize)]
pub struct Modelo {
    pub id: Option<String>,
    pub nombre: String,
    pub nota: String,
    pub defecto: bool,
    pub herramienta: String,
}

/// Lo que contesta actuar sobre un agente o lanzarlo.
#[derive(Debug, Clone, Deserialize)]
pub struct DelAgente {
    /// Cómo quedan; al adjuntar no los trae.
    pub agentes: Option<Vec<Agente>>,
    pub conservado: Option<String>,
    pub tope: Option<u32>,
}

/// Un informe guardado en `Informes/` del proyecto.
#[derive(Debug, Clone, Deserialize)]
pub struct Guardado {
    pub fichero: String,
    pub tarea: String,
    pub estado: Option<String>,
    pub cuando: Option<String>,
    pub conservado: Option<String>,
    /// Tiene también su registro.
    pub registro: bool,
}

#[derive(Debug, Clone, Deserialize)]
pub struct Informe {
    pub informe: String,
    pub estado: String,
    pub guardado: Option<String>,
}

/// De lo que contesta el servidor solo importa que ha ido bien.
#[derive(Debug, Clone, Deserialize)]
pub struct Cambio {}

#[derive(Debug, Clone, Deserialize)]
pub struct Registro {
    pub registro: String,
}

#[derive(Debug, Clone, Default, Deserialize)]
pub struct Costes {
    pub proyectos: std::collections::BTreeMap<String, Coste>,
}

#[derive(Debug, Clone, Deserialize)]
pub struct Coste {
    pub coste: f64,
    pub sin_precio: bool,
    /// Por mes, «2026-12».
    pub por_mes: std::collections::BTreeMap<String, DelMes>,
}

#[derive(Debug, Clone, Deserialize)]
pub struct DelMes {
    pub coste: f64,
}

#[derive(Debug, Clone, Default, Deserialize)]
pub struct Cuotas {
    pub herramientas: Vec<CuotaDe>,
}

#[derive(Debug, Clone, Deserialize)]
pub struct CuotaDe {
    pub nombre: String,
    pub cuota: Option<Cuota>,
    /// De una herramienta sin cuota, lo usado en las últimas cinco horas.
    pub uso_5h: Option<Uso>,
}

#[derive(Debug, Clone, Deserialize)]
pub struct Uso {
    /// Los tokens de cada tramo de `tramo` segundos, a partir de `desde`.
    pub tramos: Vec<u64>,
    pub desde: f64,
    pub tramo: f64,
    pub tokens: u64,
    pub coste: f64,
}

/// Lo gastado de cada ventana de la cuota. La que no se sabe, o ya se ha reiniciado, falta.
#[derive(Debug, Clone, Deserialize)]
pub struct Cuota {
    pub cinco_horas: Option<Ventana>,
    pub semanal: Option<Ventana>,
    /// Por qué no se sabe.
    #[serde(default)]
    pub nota: Option<String>,
}

#[derive(Debug, Clone, Deserialize)]
pub struct Ventana {
    pub porcentaje: f64,
    /// En segundos de reloj.
    pub reinicia: f64,
}

/// Una terminal que el servidor tiene abierta.
#[derive(Debug, Clone, PartialEq, Deserialize)]
pub struct Terminal {
    pub id: String,
    pub proyecto: String,
    /// La sesión de la herramienta; cambia con `/clear`.
    pub sesion: Option<String>,
    pub titulo: String,
    pub herramienta: Option<String>,
    pub viva: bool,
    pub codigo: Option<i32>,
    pub filas: i64,
    pub columnas: i64,
}

#[derive(Debug, Clone, Deserialize)]
pub struct Abierta {
    pub terminal: Option<Terminal>,
    /// Aún no se ha abierto: la herramienta está instalando lo que piden sus plugins.
    pub cargando: Option<Cargando>,
}

#[derive(Debug, Clone, Deserialize)]
pub struct Cargando {
    pub herramienta: String,
    pub segundos: u64,
}

/// «En vivo»: lo que está usando una sesión (`managents/vivo.py`).
#[derive(Debug, Clone, PartialEq, Deserialize)]
pub struct Vivo {
    pub sesion: Option<String>,
    pub trabajando: bool,
    pub contexto: Option<u64>,
    pub aviso: u64,
    pub aumento: Option<i64>,
    pub modelo: Option<String>,
    pub rama: Option<String>,
    /// `None`: la herramienta no avisa de sus skills.
    pub skills: Option<Skills>,
    pub archivos: Archivos,
}

#[derive(Debug, Clone, PartialEq, Deserialize)]
pub struct Skills {
    pub usadas: Vec<Skill>,
    pub otras: Vec<String>,
    pub cargadas: usize,
}

#[derive(Debug, Clone, PartialEq, Deserialize)]
pub struct Skill {
    pub nombre: String,
    pub veces: u32,
    pub ahora: bool,
    pub ultimo: f64,
}

#[derive(Debug, Clone, Default, PartialEq, Deserialize)]
pub struct Archivos {
    pub lista: Vec<Archivo>,
    pub editados: usize,
    pub leidos: usize,
}

#[derive(Debug, Clone, PartialEq, Deserialize)]
pub struct Archivo {
    pub ruta: String,
    pub estado: String,
    pub veces: u32,
    pub ahora: bool,
    pub accion: Option<String>,
    pub ultimo: f64,
}

#[cfg(test)]
mod pruebas {
    use super::*;

    #[test]
    fn el_planeta_de_una_sesion_abierta_sigue_tras_un_clear() {
        let una = |id: &str, hilo: &str| Sesion {
            id: id.into(),
            titulo: String::new(),
            fecha: String::new(),
            contexto: None,
            coste: None,
            rama: String::new(),
            herramienta: "claude-code".into(),
            hilo: hilo.into(),
            borrable: true,
            enlazadas: 1,
        };
        let lista = [una("a", "a"), una("b", "a"), una("c", "c")];
        assert_eq!(planeta_de(&lista, "b", None), "a");
        assert_eq!(planeta_de(&lista, "nueva", Some("a")), "a", "la nueva aún no está en la lista");
        assert_eq!(planeta_de(&lista, "nueva", Some("b")), "a", "se apuntó antes de tener la lista");
        assert_eq!(planeta_de(&lista, "c", Some("a")), "c", "ha pasado a otra que ya estaba");
        assert_eq!(planeta_de(&lista, "nueva", None), "nueva");
    }

    #[test]
    fn en_la_lista_hay_una_fila_por_hilo_con_su_ultima_sesion_y_el_coste_de_todas() {
        let una = |id: &str, coste: f64| serde_json::json!({"id": id, "titulo": id, "fecha": "", "contexto": 1, "coste": coste, "rama": "", "herramienta": "claude-code", "hilo": "a"});
        let detalle: Detalle = serde_json::from_value(serde_json::json!({
            "nombre": "Faro", "resumen": "", "estado": "", "ruta": "/", "existe": true, "tiene_ficha": true, "servicios": 0,
            "sesiones": [una("b", 2.0), una("a", 1.0)],
            "planetas": [{"id": "a", "sesion": "b", "titulo": "b", "contexto": 1, "coste": 3.0, "sesiones": 2}],
            "tareas": [], "archivadas": 0, "ficha": "", "bitacora": [], "arranque": null, "seguir_por": null,
            "herramientas": [], "herramienta": "claude-code",
        }))
        .unwrap();
        let filas: Vec<_> = detalle.en_lista().into_iter().map(|s| (s.id, s.hilo, s.coste, s.enlazadas)).collect();
        assert_eq!(filas, [("b".into(), "a".into(), Some(3.0), 2)]);
    }

    #[test]
    fn se_abre_con_la_elegida_si_se_puede_usar() {
        let una = |nombre: &str, disponible| serde_json::json!({"nombre": nombre, "continuar_ultima": false, "disponible": disponible, "motivo": null});
        let mut detalle: Detalle = serde_json::from_value(serde_json::json!({
            "nombre": "Faro", "resumen": "", "estado": "", "ruta": "/", "existe": true, "tiene_ficha": true, "servicios": 0,
            "sesiones": [], "planetas": [], "tareas": [], "archivadas": 0, "ficha": "", "bitacora": [], "arranque": null, "seguir_por": null,
            "herramientas": [una("claude-code", true), una("opencode", true), una("codex", false)], "herramienta": "opencode",
        }))
        .unwrap();
        let con = |detalle: &Detalle, elegida| detalle.herramienta_elegida(elegida).map(|una| una.nombre.clone());
        assert_eq!(con(&detalle, None).as_deref(), Some("opencode"));
        assert_eq!(con(&detalle, Some("claude-code")).as_deref(), Some("claude-code"));
        assert_eq!(con(&detalle, Some("codex")).as_deref(), Some("opencode"));
        detalle.tiene_ficha = false;
        assert_eq!(con(&detalle, None), None);
    }
}
