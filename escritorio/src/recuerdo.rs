//! Lo que la ventana recuerda de una vez para otra: lo mismo que la web guarda en el navegador. Si el fichero no está o no
//! se entiende, se empieza de cero.

use std::path::{Path, PathBuf};

use gtk::glib;
use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Default, PartialEq, Serialize, Deserialize)]
#[serde(default)]
pub struct Recuerdo {
    pub proyecto: Option<String>,
    /// La sesión abierta que se vio la última vez.
    pub terminal: Option<String>,
    /// Se cerró viendo una sesión.
    pub en_sesion: bool,
    /// La terminal, a todo lo ancho.
    pub ancha: bool,
    /// Lo que enseña la columna de una sesión: vivo o tareas.
    pub cara: Option<String>,
    /// Lo que enseñan las notas en la cabina: tareas, bitacora o ficha.
    pub pestana: Option<String>,
    /// La escena, apagada por la persona.
    pub sin_escena: bool,
}

pub fn fichero(demo: bool) -> PathBuf {
    glib::user_data_dir().join("managents").join(if demo { "escritorio-demo.json" } else { "escritorio.json" })
}

impl Recuerdo {
    pub fn leer(fichero: &Path) -> Recuerdo {
        std::fs::read(fichero).ok().and_then(|leido| serde_json::from_slice(&leido).ok()).unwrap_or_default()
    }

    /// Si no se puede guardar, la próxima vez se empieza de cero: no merece un aviso.
    pub fn guardar(&self, fichero: &Path) {
        let nuevo = fichero.with_extension("nuevo");
        let _ = std::fs::create_dir_all(fichero.parent().unwrap());
        if std::fs::write(&nuevo, serde_json::to_vec(self).unwrap()).is_ok() {
            let _ = std::fs::rename(&nuevo, fichero);
        }
    }
}

#[cfg(test)]
mod pruebas {
    use super::*;

    #[test]
    fn se_guarda_y_lo_que_no_se_entiende_no_estorba() {
        let carpeta = std::env::temp_dir().join(format!("recuerdo-{}", std::process::id()));
        let fichero = carpeta.join("escritorio.json");
        let suyo = Recuerdo { proyecto: Some("Ñandú".into()), ancha: true, ..Default::default() };
        suyo.guardar(&fichero);
        assert_eq!(Recuerdo::leer(&fichero), suyo);
        // De una versión que guardaba menos cosas, vale lo que hay.
        std::fs::write(&fichero, r#"{"cara": "tareas", "de_otra_version": 3}"#).unwrap();
        assert_eq!(Recuerdo::leer(&fichero), Recuerdo { cara: Some("tareas".into()), ..Default::default() });
        std::fs::write(&fichero, "{\"proy").unwrap();
        assert_eq!(Recuerdo::leer(&fichero), Recuerdo::default());
        std::fs::remove_dir_all(&carpeta).unwrap();
    }
}
