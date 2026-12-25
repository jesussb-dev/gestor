//! El cliente contra el ManAgents de Python de este repo, con la demostración: bóveda, sesiones y `claude` inventados.

use std::os::unix::process::CommandExt;
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::mpsc::{channel, Receiver};
use std::sync::Arc;
use std::time::{Duration, Instant};

use escritorio::datos::Proyectos;
use escritorio::encuentro::{conectar, Servidor};
use escritorio::flujo::{seguir, Aviso, Suceso};
use escritorio::http::{con_consulta, Cliente, Fallo};
use serde_json::{json, Value};

const ESPERA: Duration = Duration::from_secs(20);
const ENSEGUIDA: &[Duration] = &[Duration::from_millis(50)];

/// Un ManAgents que se para solo al acabar la prueba.
struct Demo {
    proceso: Child,
    carpeta: PathBuf,
}

impl Demo {
    fn nueva(nombre: &str) -> Demo {
        let carpeta = std::env::temp_dir().join(format!("escritorio-{nombre}-{}", std::process::id()));
        std::fs::create_dir_all(&carpeta).unwrap();
        let orden = Path::new(env!("CARGO_MANIFEST_DIR")).join("../bin/managents");
        let proceso = Command::new("python3")
            .arg(orden)
            .args(["--demo", "--escritorio", "--encuentro"])
            .arg(carpeta.join("panel.json"))
            .envs([("LC_ALL", "es_ES.UTF-8"), ("TMPDIR", carpeta.to_str().unwrap()), ("PYTHONDONTWRITEBYTECODE", "1")])
            .stdout(Stdio::null())
            .process_group(0)
            .spawn()
            .unwrap();
        Demo { proceso, carpeta }
    }

    fn servidor(&self) -> Servidor {
        let limite = Instant::now() + ESPERA;
        while Instant::now() < limite {
            if let Some(servidor) = conectar(&self.carpeta.join("panel.json")) {
                return servidor;
            }
            std::thread::sleep(Duration::from_millis(20));
        }
        panic!("ManAgents no ha arrancado");
    }
}

impl Drop for Demo {
    fn drop(&mut self) {
        // SIGTERM, para que cierre sus sesiones y borre su carpeta.
        let _ = Command::new("kill").arg(self.proceso.id().to_string()).status();
        let _ = self.proceso.wait();
        let _ = std::fs::remove_dir_all(&self.carpeta);
    }
}

fn escuchar(cliente: &Arc<Cliente>) -> Receiver<Aviso> {
    let (enviar, recibir) = channel();
    seguir(cliente.clone(), ENSEGUIDA, move |aviso| enviar.send(aviso).is_ok());
    recibir
}

/// Los avisos hasta el primero que cumpla la condición, incluido.
fn hasta(recibir: &Receiver<Aviso>, vale: impl Fn(&Aviso) -> bool) -> Vec<Aviso> {
    let mut vistos = Vec::new();
    while !vistos.last().is_some_and(&vale) {
        vistos.push(recibir.recv_timeout(ESPERA).unwrap_or_else(|_| panic!("no llega; hasta ahora: {vistos:?}")));
    }
    vistos
}

fn salida(avisos: &[Aviso]) -> String {
    let bytes: Vec<u8> = avisos
        .iter()
        .flat_map(|a| if let Aviso::Suceso(Suceso::Salida { bytes, .. }) = a { bytes.clone() } else { vec![] })
        .collect();
    String::from_utf8_lossy(&bytes).into_owned()
}

/// Sigue leyendo hasta que la terminal haya pintado ese texto.
fn hasta_que_pinte(recibir: &Receiver<Aviso>, texto: &str) {
    let mut vistos = Vec::new();
    while !salida(&vistos).contains(texto) {
        vistos.push(recibir.recv_timeout(ESPERA).unwrap_or_else(|_| panic!("no pinta «{texto}»: {}", salida(&vistos))));
    }
}

#[test]
fn proyectos_errores_y_llave() {
    let demo = Demo::nueva("api");
    let servidor = demo.servidor();
    assert_eq!((servidor.apuntado.pid, servidor.apuntado.escritorio), (demo.proceso.id() as i32, true));

    let lista: Proyectos = servidor.cliente.pedir("/api/proyectos").unwrap();
    let faro = lista.proyectos.iter().find(|p| p.nombre == "Faro").unwrap();
    assert_eq!((faro.tareas_abiertas, faro.sesiones, faro.tiene_ficha), (4, 3, true));

    let ruta = con_consulta("/api/proyecto", &[("nombre", "Ñandú & cía")]);
    let Err(Fallo::DelServidor { estado: 404, mensaje }) = servidor.cliente.pedir::<Value>(&ruta) else {
        panic!("debía ser un 404")
    };
    assert!(mensaje.contains("Ñandú & cía"), "{mensaje}");

    let otra = Cliente::nuevo(servidor.apuntado.puerto, "de-otro-arranque");
    assert_eq!(otra.pedir::<Value>("/api/proyectos"), Err(Fallo::SinLlave));
}

#[test]
fn una_sesion_de_principio_a_fin_y_la_foto_al_volver() {
    let demo = Demo::nueva("sesion");
    let cliente = Arc::new(demo.servidor().cliente);
    let recibir = escuchar(&cliente);
    let al_dia = Aviso::Suceso(Suceso::AlDia);
    assert_eq!(hasta(&recibir, |a| *a == al_dia), [Aviso::Conectado, al_dia.clone()]);

    cliente.recordar_tamano(33, 101);
    let abierta: Value = cliente.mandar("/api/sesion", &json!({"proyecto": "Faro"})).unwrap();
    let id = abierta["terminal"]["id"].as_str().unwrap().to_string();
    let vistos = hasta(&recibir, |a| matches!(a, Aviso::Suceso(Suceso::Alta { .. })));
    let Some(Aviso::Suceso(Suceso::Alta { terminal })) = vistos.last() else { unreachable!() };
    assert_eq!((&terminal.id, terminal.proyecto.as_str(), terminal.filas, terminal.columnas), (&id, "Faro", 33, 101));

    cliente.mandar::<Value>("/api/terminal", &json!({"id": id, "accion": "teclas", "datos": "ñu 🙂 "})).unwrap();
    hasta_que_pinte(&recibir, "ñu 🙂");

    // Otra ventana que llega más tarde recibe lo ya pintado antes de `al_dia`.
    let foto = hasta(&escuchar(&cliente), |a| *a == al_dia);
    assert!(salida(&foto).contains("ñu 🙂"), "{foto:?}");

    cliente.mandar::<Value>("/api/terminal", &json!({"id": id, "accion": "cerrar"})).unwrap();
    hasta(&recibir, |a| *a == Aviso::Suceso(Suceso::Baja { id: id.clone() }));
}

#[test]
fn si_managents_se_va_se_avisa_y_se_vuelve_a_intentar() {
    let demo = Demo::nueva("corte");
    let cliente = Arc::new(demo.servidor().cliente);
    let puerto = demo.servidor().apuntado.puerto;
    let recibir = escuchar(&cliente);
    hasta(&recibir, |a| *a == Aviso::Suceso(Suceso::AlDia));
    drop(demo);
    hasta(&recibir, |a| *a == Aviso::Desconectado);

    // En el mismo puerto hay ahora otro, con otra llave: deja de insistir.
    let oyente = std::net::TcpListener::bind(("127.0.0.1", puerto)).unwrap();
    let hilo = std::thread::spawn(move || {
        use std::io::{Read, Write};
        let (mut enchufe, _) = oyente.accept().unwrap();
        let _ = enchufe.read(&mut [0; 2048]);
        enchufe.write_all(b"HTTP/1.0 403 Forbidden\r\nContent-Length: 2\r\n\r\n{}").unwrap();
    });
    hasta(&recibir, |a| *a == Aviso::SinLlave);
    hilo.join().unwrap();
    assert!(recibir.recv_timeout(Duration::from_millis(300)).is_err(), "sigue insistiendo");
}
