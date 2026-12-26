//! El cliente de la API de ManAgents. Solo habla con 127.0.0.1 y con un servidor que contesta siempre con
//! `Content-Length`, así que basta con la biblioteca estándar. Bloquea: se llama desde otro hilo que el de la ventana.

use std::io::{BufRead, BufReader, Read, Write};
use std::net::{Ipv4Addr, SocketAddr, TcpStream};
use std::sync::{Mutex, RwLock};
use std::time::Duration;

use serde::de::DeserializeOwned;
use serde_json::Value;

use crate::idioma::{t, t_con};

const CONEXION: Duration = Duration::from_secs(5);
/// Lanzar un agente o arrancar un servicio puede llevarle al servidor medio minuto.
const RESPUESTA: Duration = Duration::from_secs(180);
/// El flujo manda un latido cada 15 segundos: si calla mucho más, el servidor ya no está.
const SILENCIO: Duration = Duration::from_secs(60);

#[derive(Debug, Clone, PartialEq)]
pub enum Fallo {
    /// No hay nadie en ese puerto, o se cortó a medias.
    SinRespuesta,
    /// La llave es de otro arranque.
    SinLlave,
    /// Hay uno en marcha, pero de una versión que no se entiende con esta. Lleva qué hacer.
    OtraVersion(String),
    /// Lo que el servidor dice que ha pasado, ya en el idioma de la persona.
    DelServidor { estado: u16, mensaje: String },
}

impl std::fmt::Display for Fallo {
    fn fmt(&self, f: &mut std::fmt::Formatter) -> std::fmt::Result {
        match self {
            Fallo::SinRespuesta => f.write_str(&t("ManAgents no responde. Comprueba que sigue en marcha en su terminal.")),
            Fallo::SinLlave => f.write_str(&t("ManAgents se ha reiniciado y esta ventana sigue con la llave de antes.")),
            Fallo::OtraVersion(mensaje) | Fallo::DelServidor { mensaje, .. } => f.write_str(mensaje),
        }
    }
}

impl From<std::io::Error> for Fallo {
    fn from(_: std::io::Error) -> Self {
        Fallo::SinRespuesta
    }
}

pub struct Cliente {
    /// El puerto y la llave. Cambian si ManAgents se para y se arranca otro con la ventana abierta.
    donde: RwLock<(u16, String)>,
    /// Lo último que midió el hueco de la terminal: va en cada petición para que la sesión que se abra nazca con él.
    tamano: Mutex<Option<(i64, i64)>>,
}

impl Cliente {
    pub fn nuevo(puerto: u16, llave: &str) -> Self {
        Cliente { donde: RwLock::new((puerto, llave.into())), tamano: Mutex::new(None) }
    }

    /// Pasa a hablar con ese ManAgents. Dice si es otro que el de antes.
    pub fn cambiar(&self, puerto: u16, llave: &str) -> bool {
        let nuevo = (puerto, llave.to_string());
        let mut donde = self.donde.write().unwrap();
        let otro = *donde != nuevo;
        *donde = nuevo;
        otro
    }

    /// Si es con ese con el que habla ahora.
    pub fn habla_con(&self, puerto: u16, llave: &str) -> bool {
        let donde = self.donde.read().unwrap();
        donde.0 == puerto && donde.1 == llave
    }

    pub fn recordar_tamano(&self, filas: i64, columnas: i64) {
        *self.tamano.lock().unwrap() = Some((filas, columnas));
    }

    pub fn pedir<T: DeserializeOwned>(&self, ruta: &str) -> Result<T, Fallo> {
        self.hablar("GET", ruta, None)
    }

    pub fn mandar<T: DeserializeOwned>(&self, ruta: &str, cuerpo: &Value) -> Result<T, Fallo> {
        self.hablar("POST", ruta, Some(cuerpo))
    }

    /// El flujo de las terminales, ya pasadas las cabeceras: una línea JSON por suceso, hasta que se corte.
    pub fn flujo(&self) -> Result<BufReader<TcpStream>, Fallo> {
        let (estado, longitud, mut lector) = self.enviar("GET", "/api/terminales/flujo", None)?;
        if estado != 200 {
            return Err(rechazo(estado, &cuerpo(&mut lector, longitud)?));
        }
        lector.get_ref().set_read_timeout(Some(SILENCIO))?;
        Ok(lector)
    }

    fn hablar<T: DeserializeOwned>(&self, metodo: &str, ruta: &str, datos: Option<&Value>) -> Result<T, Fallo> {
        let (estado, longitud, mut lector) = self.enviar(metodo, ruta, datos)?;
        let leido = cuerpo(&mut lector, longitud)?;
        if estado != 200 {
            return Err(rechazo(estado, &leido));
        }
        serde_json::from_slice(&leido).map_err(|error| Fallo::DelServidor {
            estado,
            mensaje: t_con(
                "ManAgents contestó algo que esta versión de la aplicación no entiende: {error}",
                &[("error", &error)],
            ),
        })
    }

    fn enviar(&self, metodo: &str, ruta: &str, datos: Option<&Value>) -> Result<(u16, usize, BufReader<TcpStream>), Fallo> {
        let (puerto, llave) = self.donde.read().unwrap().clone();
        let direccion = SocketAddr::from((Ipv4Addr::LOCALHOST, puerto));
        let mut enchufe = TcpStream::connect_timeout(&direccion, CONEXION)?;
        enchufe.set_nodelay(true)?;
        enchufe.set_read_timeout(Some(RESPUESTA))?;
        let mut peticion = format!(
            "{metodo} {ruta} HTTP/1.1\r\nHost: 127.0.0.1:{}\r\nX-ManAgents-Token: {}\r\nConnection: close\r\n",
            puerto, llave
        );
        if let Some((filas, columnas)) = *self.tamano.lock().unwrap() {
            peticion += &format!("X-ManAgents-Tamano: {filas},{columnas}\r\n");
        }
        let datos = datos.map(Value::to_string).unwrap_or_default();
        if !datos.is_empty() {
            peticion += &format!("Content-Type: application/json\r\nContent-Length: {}\r\n", datos.len());
        }
        enchufe.write_all(format!("{peticion}\r\n{datos}").as_bytes())?;

        let mut lector = BufReader::new(enchufe);
        let mut linea = String::new();
        lector.read_line(&mut linea)?;
        let estado = linea.split(' ').nth(1).and_then(|n| n.parse().ok()).ok_or(Fallo::SinRespuesta)?;
        let mut longitud = 0;
        loop {
            linea.clear();
            if lector.read_line(&mut linea)? == 0 {
                return Err(Fallo::SinRespuesta);
            }
            let Some((clave, valor)) = linea.trim_end().split_once(':') else { break };
            if clave.eq_ignore_ascii_case("content-length") {
                longitud = valor.trim().parse().map_err(|_| Fallo::SinRespuesta)?;
            }
        }
        Ok((estado, longitud, lector))
    }
}

fn cuerpo(lector: &mut impl Read, longitud: usize) -> Result<Vec<u8>, Fallo> {
    let mut leido = vec![0; longitud];
    lector.read_exact(&mut leido)?;
    Ok(leido)
}

fn rechazo(estado: u16, leido: &[u8]) -> Fallo {
    if estado == 403 {
        return Fallo::SinLlave;
    }
    let dicho = serde_json::from_slice::<Value>(leido).ok().and_then(|datos| Some(datos["error"].as_str()?.to_string()));
    let mensaje = dicho.unwrap_or_else(|| t_con("ManAgents respondió con un error {status}.", &[("status", &estado)]));
    Fallo::DelServidor { estado, mensaje }
}

/// `ruta?clave=valor&…`, con los valores escapados.
pub fn con_consulta(ruta: &str, valores: &[(&str, &str)]) -> String {
    let mut entera = ruta.to_string();
    for (i, (clave, valor)) in valores.iter().enumerate() {
        entera.push(if i == 0 { '?' } else { '&' });
        entera += clave;
        entera.push('=');
        for byte in valor.bytes() {
            match byte {
                b'A'..=b'Z' | b'a'..=b'z' | b'0'..=b'9' | b'-' | b'_' | b'.' | b'~' => entera.push(byte as char),
                _ => entera += &format!("%{byte:02X}"),
            }
        }
    }
    entera
}

#[cfg(test)]
mod pruebas {
    use super::*;

    #[test]
    fn la_consulta_escapa_lo_que_no_es_ascii_y_lo_que_la_partiria() {
        assert_eq!(
            con_consulta("/api/x", &[("nombre", "Año & más"), ("id", "a-1")]),
            "/api/x?nombre=A%C3%B1o%20%26%20m%C3%A1s&id=a-1"
        );
        assert_eq!(con_consulta("/api/x", &[]), "/api/x");
    }

    #[test]
    fn sin_nadie_en_el_puerto_no_hay_respuesta() {
        let libre = std::net::TcpListener::bind("127.0.0.1:0").unwrap().local_addr().unwrap().port();
        assert_eq!(Cliente::nuevo(libre, "x").pedir::<Value>("/api/proyectos"), Err(Fallo::SinRespuesta));
    }

    #[test]
    fn una_respuesta_cortada_a_medias_no_vale() {
        let oyente = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
        let puerto = oyente.local_addr().unwrap().port();
        let hilo = std::thread::spawn(move || {
            let (mut enchufe, _) = oyente.accept().unwrap();
            let _ = enchufe.read(&mut [0; 1024]);
            enchufe.write_all(b"HTTP/1.0 200 OK\r\nContent-Length: 50\r\n\r\n{\"a\": 1}").unwrap();
        });
        assert_eq!(Cliente::nuevo(puerto, "x").pedir::<Value>("/"), Err(Fallo::SinRespuesta));
        hilo.join().unwrap();
    }
}
