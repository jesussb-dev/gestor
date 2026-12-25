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
    pub tareas: Vec<Tarea>,
    pub archivadas: u32,
    pub ficha: String,
    pub bitacora: Vec<Entrada>,
    pub arranque: Option<Arranque>,
    pub seguir_por: Option<SeguirPor>,
    pub actualizada: Option<String>,
    /// Con qué se puede abrir una sesión nueva, y lo que hay en el equipo pero no se puede usar.
    pub herramientas: Vec<Herramienta>,
    /// La que se usa si no se elige otra.
    pub herramienta: String,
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
}

impl Sesion {
    /// Una sesión recién abierta aún no tiene título.
    pub fn nombre(&self) -> String {
        if self.titulo.is_empty() {
            t("Sin título")
        } else {
            self.titulo.clone()
        }
    }
}

#[derive(Debug, Clone, Deserialize)]
pub struct Tarea {
    pub linea: u32,
    pub ambito: String,
    pub texto: String,
    pub hecha: bool,
    pub auto: bool,
    pub revisar: bool,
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

#[derive(Debug, Clone, Default, Deserialize)]
pub struct Servicios {
    pub servicios: Vec<Servicio>,
}

#[derive(Debug, Clone, Deserialize)]
pub struct Servicio {
    pub id: String,
    pub nombre: String,
    pub puerto: Option<u16>,
    pub estado: String,
    pub detalle: String,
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
}

/// Lo gastado de cada ventana de la cuota. La que no se sabe, o ya se ha reiniciado, falta.
#[derive(Debug, Clone, Deserialize)]
pub struct Cuota {
    pub cinco_horas: Option<Ventana>,
    pub semanal: Option<Ventana>,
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
    fn se_abre_con_la_elegida_si_se_puede_usar() {
        let una = |nombre: &str, disponible| serde_json::json!({"nombre": nombre, "continuar_ultima": false, "disponible": disponible, "motivo": null});
        let mut detalle: Detalle = serde_json::from_value(serde_json::json!({
            "nombre": "Faro", "resumen": "", "estado": "", "ruta": "/", "existe": true, "tiene_ficha": true, "servicios": 0,
            "sesiones": [], "tareas": [], "archivadas": 0, "ficha": "", "bitacora": [], "arranque": null, "seguir_por": null,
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
