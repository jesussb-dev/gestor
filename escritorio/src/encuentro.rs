//! Dar con el ManAgents en marcha o arrancar uno. El servidor apunta su puerto y su llave en un fichero que solo lee
//! esta cuenta (`managents/encuentro.py`); si lo que hay apuntado no contesta, es de uno que ya no está.

use std::cmp::Ordering as Cmp;
use std::fs::{self, File};
use std::io::ErrorKind;
use std::os::unix::process::CommandExt;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::sync::atomic::{AtomicU32, Ordering};
use std::time::{Duration, Instant};

use gtk::glib;
use serde::Deserialize;

use crate::http::Cliente;
use crate::idioma::{self, t, t_con, Textos};

/// El de `managents/encuentro.py`, que dice cuándo subirlo. Un servidor de antes de que lo hubiera no apunta ninguno: 0.
pub const CONTRATO: u32 = 1;

const ESPERA: Duration = Duration::from_secs(30);
const DESCARGAS: &str = "https://github.com/jesussb-dev/managents/releases";
const INSTALAR: &str = "pipx install git+https://github.com/jesussb-dev/managents";

#[derive(Debug, Clone, PartialEq, Deserialize)]
pub struct Apuntado {
    pub puerto: u16,
    pub llave: String,
    pub pid: i32,
    /// Lo arrancó la aplicación, y le toca pararlo al salir. El que arrancó la persona no se toca.
    pub escritorio: bool,
    #[serde(default)]
    pub contrato: u32,
}

impl Apuntado {
    /// Si esta aplicación y ese ManAgents se entienden; si no, qué hay que actualizar.
    pub fn se_entiende(&self) -> Result<(), String> {
        match self.contrato.cmp(&CONTRATO) {
            Cmp::Equal => Ok(()),
            Cmp::Less => Err(managents_es_viejo()),
            Cmp::Greater => Err(t_con(
                "Esta aplicación es más antigua que ManAgents y no se entienden. Descarga la última de {enlace}",
                &[("enlace", &DESCARGAS)],
            )),
        }
    }
}

fn managents_es_viejo() -> String {
    t("ManAgents es más antiguo que esta aplicación y no se entienden. Actualízalo («pipx upgrade managents», o «git pull» si usas el repositorio); si está en marcha, páralo y arráncalo otra vez.")
}

pub struct Servidor {
    pub cliente: Cliente,
    pub apuntado: Apuntado,
}

#[derive(Debug, Clone, Default)]
pub struct Opciones {
    /// Con proyectos inventados, en un ManAgents aparte del de siempre.
    pub demo: bool,
}

impl Opciones {
    pub fn fichero(&self) -> PathBuf {
        let nombre = if self.demo { format!("demo-{}.json", std::process::id()) } else { "panel.json".into() };
        glib::user_runtime_dir().join("managents").join(nombre)
    }
}

pub fn leer(fichero: &Path) -> Option<Apuntado> {
    serde_json::from_slice(&fs::read(fichero).ok()?).ok()
}

/// Si hay apuntado otro ManAgents que el de antes, y se entienden, `cliente` pasa a hablar con él. Dice si ha cambiado.
pub fn reencontrar(fichero: &Path, cliente: &Cliente) -> bool {
    let nuevo = leer(fichero).filter(|apuntado| apuntado.se_entiende().is_ok());
    nuevo.is_some_and(|apuntado| cliente.cambiar(apuntado.puerto, &apuntado.llave))
}

/// El que esté en marcha, si contesta. De paso trae el idioma, que hace falta antes de pintar nada.
pub fn conectar(fichero: &Path) -> Option<Servidor> {
    let apuntado = leer(fichero)?;
    let cliente = Cliente::nuevo(apuntado.puerto, &apuntado.llave);
    idioma::poner(cliente.pedir::<Textos>("/api/textos").ok()?);
    Some(Servidor { cliente, apuntado })
}

/// El proceso de ManAgents que ha arrancado esta ventana; 0 si ya había uno. Se sabe antes de que conteste: la ventana se
/// puede cerrar mientras arranca.
pub static LANZADO: AtomicU32 = AtomicU32::new(0);

pub fn conectar_o_arrancar(opciones: &Opciones) -> Result<Servidor, String> {
    let fichero = opciones.fichero();
    if let Some(servidor) = conectar(&fichero) {
        return servidor.apuntado.se_entiende().map(|()| servidor);
    }
    let casa = glib::home_dir();
    let registro = glib::user_cache_dir().join("managents").join("escritorio.log");
    fs::create_dir_all(registro.parent().unwrap()).map_err(|error| error.to_string())?;
    let salida = File::create(&registro).map_err(|error| error.to_string())?;
    // Abierta desde el escritorio, KDE no trae ~/.local/bin, que es donde están `managents` y `claude`.
    let camino = con_carpeta(&std::env::var_os("PATH").unwrap_or_default(), &casa.join(".local/bin"));
    let orden = std::env::var_os("MANAGENTS_ORDEN").unwrap_or_else(|| "managents".into());
    let mut lanzado = Command::new(&orden);
    lanzado.arg("--escritorio").arg("--encuentro").arg(&fichero).env("PATH", camino);
    if opciones.demo {
        lanzado.arg("--demo");
    }
    // En su propio grupo: un Ctrl+C en la terminal que abrió la ventana no cierra las sesiones.
    lanzado.process_group(0).stdin(Stdio::null()).stderr(salida.try_clone().map_err(|e| e.to_string())?).stdout(salida);
    let mut proceso = lanzado.spawn().map_err(|error| {
        if error.kind() == ErrorKind::NotFound {
            return t_con(
                "La aplicación necesita la orden «{orden}» y no la encuentra. Instálala con «{instalar}» y vuelve a intentarlo.",
                &[("orden", &orden.to_string_lossy()), ("instalar", &INSTALAR)],
            );
        }
        t_con("No se pudo arrancar «{orden}»: {error}", &[("orden", &orden.to_string_lossy()), ("error", &error)])
    })?;

    LANZADO.store(proceso.id(), Ordering::Relaxed);
    let limite = Instant::now() + ESPERA;
    loop {
        // Antes de volver a mirar si contesta: si acaba porque otro se apuntó primero, se usa ese.
        let acabo = proceso.try_wait().ok().flatten();
        if let Some(servidor) = conectar(&fichero) {
            let vale = servidor.apuntado.se_entiende();
            if vale.is_err() && servidor.apuntado.pid == proceso.id() as i32 {
                // Recién arrancado y sin sesiones: no se deja en marcha uno que no sirve.
                let _ = Command::new("kill").arg(proceso.id().to_string()).status();
                let _ = proceso.wait();
                LANZADO.store(0, Ordering::Relaxed);
            }
            return vale.map(|()| servidor);
        }
        // Con 2 acaba si no conoce los argumentos: es de antes de que hubiera aplicación.
        if acabo.is_some_and(|como| como.code() == Some(2)) {
            return Err(managents_es_viejo());
        }
        if acabo.is_some() || Instant::now() > limite {
            let _ = proceso.kill();
            let dicho = fs::read_to_string(&registro).unwrap_or_default();
            let ultima = dicho.trim_end().lines().last().unwrap_or_default().to_string();
            let motivo = if ultima.is_empty() { t("no ha dicho por qué") } else { ultima };
            return Err(t_con("ManAgents no ha arrancado: {motivo}", &[("motivo", &motivo)]));
        }
        std::thread::sleep(Duration::from_millis(40));
    }
}

fn con_carpeta(camino: &std::ffi::OsStr, carpeta: &Path) -> std::ffi::OsString {
    if std::env::split_paths(camino).any(|una| una == carpeta) {
        return camino.into();
    }
    let todas = std::iter::once(carpeta.to_path_buf()).chain(std::env::split_paths(camino));
    std::env::join_paths(todas).unwrap_or_else(|_| camino.into())
}

#[cfg(test)]
mod pruebas {
    use super::*;

    #[test]
    fn la_carpeta_se_anade_una_sola_vez() {
        let con = |camino: &str| con_carpeta(camino.as_ref(), Path::new("/c/bin")).into_string().unwrap();
        assert_eq!(con("/usr/bin:/bin"), "/c/bin:/usr/bin:/bin");
        assert_eq!(con("/usr/bin:/c/bin"), "/usr/bin:/c/bin");
    }

    #[test]
    fn un_fichero_vacio_o_de_uno_que_ya_no_esta_no_vale() {
        let fichero = std::env::temp_dir().join(format!("encuentro-{}.json", std::process::id()));
        let libre = std::net::TcpListener::bind("127.0.0.1:0").unwrap().local_addr().unwrap().port();
        for texto in [String::new(), format!(r#"{{"puerto": {libre}, "llave": "x", "pid": 1, "escritorio": true}}"#)] {
            fs::write(&fichero, texto).unwrap();
            assert!(conectar(&fichero).is_none());
        }
        fs::remove_file(&fichero).unwrap();
        assert!(conectar(&fichero).is_none());
    }
}
