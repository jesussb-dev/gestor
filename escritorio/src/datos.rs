//! Lo que contesta la API, con los nombres que le pone `managents/servidor.py`.

use serde::Deserialize;

#[derive(Debug, Clone, Deserialize)]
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
