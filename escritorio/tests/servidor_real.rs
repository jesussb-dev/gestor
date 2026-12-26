//! El cliente contra el ManAgents de Python de este repo, con la demostración: bóveda, sesiones y `claude` inventados.

use std::io::{Read, Write};
use std::os::unix::process::CommandExt;
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::mpsc::{channel, Receiver};
use std::sync::Arc;
use std::time::{Duration, Instant};

use escritorio::agentes::Marcha;
use escritorio::datos::{
    Abierta, Agentes, Archivadas, Baja, Cambiadas, Costes, Cuotas, DelAgente, Detalle, Informe, Proyectos, Registro, Reglas,
    Servicios,
};
use escritorio::encuentro::{conectar, reencontrar, Servidor};
use escritorio::flujo::{seguir, Aviso, Suceso};
use escritorio::http::{con_consulta, Cliente, Fallo};
use escritorio::idioma::Textos;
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
            // Para el primer commit de un proyecto nuevo, sin depender de la configuración de quien prueba.
            .envs(["AUTHOR", "COMMITTER"].map(|quien| (format!("GIT_{quien}_NAME"), "Prueba")))
            .envs(["AUTHOR", "COMMITTER"].map(|quien| (format!("GIT_{quien}_EMAIL"), "prueba@example.org")))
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
    seguir(cliente.clone(), ENSEGUIDA, |_| false, move |aviso| enviar.send(aviso).is_ok());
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
    assert_eq!((faro.tareas_abiertas, faro.sesiones, faro.planetas, faro.tiene_ficha), (4, 3, 3, true));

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

/// De esto depende que la aplicación deje de mandar teclas a una sesión que ya no está y diga cómo acabó.
#[test]
fn a_una_sesion_terminada_no_se_le_escribe_y_dice_su_codigo() {
    let demo = Demo::nueva("fin");
    let cliente = Arc::new(demo.servidor().cliente);
    let detalle: Detalle = cliente.pedir(&con_consulta("/api/proyecto", &[("nombre", "Faro")])).unwrap();
    let herramienta = detalle.herramienta_elegida(None).unwrap().nombre.clone();
    assert_eq!(herramienta, "claude-code");

    let recibir = escuchar(&cliente);
    let abierta: Abierta = cliente.mandar("/api/sesion", &json!({"proyecto": "Faro", "herramienta": herramienta})).unwrap();
    assert!(abierta.cargando.is_none());
    let id = abierta.terminal.unwrap().id;
    let escribir = |texto| {
        let cuerpo = json!({"id": id, "accion": "teclas", "datos": texto});
        cliente.mandar::<Value>("/api/terminal", &cuerpo).map(|_| ())
    };
    escribir("/exit\r").unwrap();
    hasta(&recibir, |a| *a == Aviso::Suceso(Suceso::Fin { id: id.clone(), codigo: Some(0) }));
    assert!(matches!(escribir("tarde"), Err(Fallo::DelServidor { estado: 409, .. })));

    cliente.mandar::<Value>("/api/terminal", &json!({"id": id, "accion": "cerrar"})).unwrap();
    assert!(matches!(escribir("más tarde"), Err(Fallo::DelServidor { estado: 404, .. })));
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

    // En el mismo puerto hay ahora otro, con otra llave: se dice una sola vez.
    let oyente = std::net::TcpListener::bind(("127.0.0.1", puerto)).unwrap();
    let veces = Arc::new(AtomicUsize::new(0));
    let suyas = veces.clone();
    std::thread::spawn(move || {
        while let Ok((mut enchufe, _)) = oyente.accept() {
            let _ = enchufe.read(&mut [0; 2048]);
            enchufe.write_all(b"HTTP/1.0 403 Forbidden\r\nContent-Length: 2\r\n\r\n{}").unwrap();
            suyas.fetch_add(1, Ordering::Relaxed);
        }
    });
    hasta(&recibir, |a| *a == Aviso::SinLlave);
    while veces.load(Ordering::Relaxed) < 4 {
        std::thread::sleep(Duration::from_millis(10));
    }
    assert!(recibir.try_recv().is_err(), "lo repite en cada intento");
}

#[test]
fn si_se_arranca_otro_se_pasa_a_el_sin_cerrar_la_ventana() {
    let (uno, otro) = (Demo::nueva("uno"), Demo::nueva("otro"));
    let cliente = Arc::new(uno.servidor().cliente);
    let nuevo = otro.servidor();
    let fichero = uno.carpeta.with_extension("json"); // el de «uno» se va con él
    std::fs::copy(uno.carpeta.join("panel.json"), &fichero).unwrap();
    let (enviar, recibir) = channel();
    let suyo = fichero.clone();
    seguir(cliente.clone(), ENSEGUIDA, move |cliente| reencontrar(&suyo, cliente), move |aviso| enviar.send(aviso).is_ok());
    hasta(&recibir, |a| *a == Aviso::Suceso(Suceso::AlDia));
    drop(uno);
    hasta(&recibir, |a| *a == Aviso::Desconectado);
    std::fs::copy(otro.carpeta.join("panel.json"), &fichero).unwrap();
    assert_eq!(hasta(&recibir, |a| *a == Aviso::Suceso(Suceso::AlDia))[0], Aviso::Conectado);
    assert!(cliente.habla_con(nuevo.apuntado.puerto, &nuevo.apuntado.llave));
    assert!(cliente.pedir::<Proyectos>("/api/proyectos").is_ok());
    std::fs::remove_file(&fichero).unwrap();
}

fn detalle(cliente: &Cliente, nombre: &str) -> Detalle {
    cliente.pedir(&con_consulta("/api/proyecto", &[("nombre", nombre)])).unwrap()
}

#[test]
fn marcar_archivar_y_una_tarea_que_ha_cambiado() {
    let demo = Demo::nueva("tareas");
    let cliente = demo.servidor().cliente;
    let faro = detalle(&cliente, "Faro");
    let fichero = Path::new(faro.notas.as_ref().unwrap()).join("Tareas.md");
    let (tarea, archivadas) = (faro.tareas.iter().find(|tarea| !tarea.hecha).unwrap(), faro.archivadas);
    let marcar = |texto: &str| {
        let cuerpo = json!({"proyecto": "Faro", "linea": tarea.linea, "texto": texto, "hecha": true});
        cliente.mandar::<Cambiadas>("/api/tarea", &cuerpo)
    };

    let antes = std::fs::read_to_string(&fichero).unwrap();
    assert!(matches!(marcar("otra cosa"), Err(Fallo::DelServidor { estado: 409, .. })));
    assert_eq!(std::fs::read_to_string(&fichero).unwrap(), antes, "no se escribe nada");

    let marcadas = marcar(&tarea.texto).unwrap();
    assert!(marcadas.tareas.iter().any(|una| una.texto == tarea.texto && una.hecha));

    let hechas = marcadas.tareas.iter().filter(|una| una.hecha).count() as u32;
    let quedan: Cambiadas = cliente.mandar("/api/archivar", &json!({"proyecto": "Faro"})).unwrap();
    assert_eq!((quedan.movidas, quedan.archivadas), (Some(hechas), Some(archivadas + hechas)));
    assert!(quedan.tareas.iter().all(|una| !una.hecha));
    let todas: Archivadas = cliente.pedir(&con_consulta("/api/archivadas", &[("nombre", "Faro")])).unwrap();
    assert_eq!(todas.archivadas.len() as u32, archivadas + hechas);
    assert!(todas.archivadas.iter().any(|una| una.texto == tarea.texto && !una.fecha.is_empty()));
}

#[test]
fn borrar_una_conversacion_no_quita_su_gasto_del_libro() {
    let demo = Demo::nueva("borrar");
    let cliente = demo.servidor().cliente;
    let gastado = || cliente.pedir::<Costes>("/api/coste").unwrap().proyectos["Faro"].coste;
    let (antes, faro) = (gastado(), detalle(&cliente, "Faro"));
    let suya = faro.sesiones.iter().find(|sesion| sesion.borrable && sesion.coste.is_some()).unwrap();
    cliente.mandar::<Value>("/api/borrar", &json!({"proyecto": "Faro", "sesion": suya.id})).unwrap();
    assert!(detalle(&cliente, "Faro").sesiones.iter().all(|sesion| sesion.id != suya.id));
    assert_eq!(gastado(), antes);
}

#[test]
fn crear_un_proyecto_y_borrarlo_con_su_nombre() {
    let demo = Demo::nueva("alta");
    let cliente = demo.servidor().cliente;
    let crear = |nombre: &str| {
        let cuerpo = json!({"proyecto": nombre, "resumen": "Una prueba", "tarea": ""});
        cliente.mandar::<Value>("/api/proyecto", &cuerpo)
    };
    assert!(matches!(crear("faro"), Err(Fallo::DelServidor { estado: 409, .. })));
    let nombre = "Muelle 2";
    assert_eq!(crear(nombre).unwrap()["proyecto"], nombre);

    let baja: Baja = cliente.pedir(&con_consulta("/api/baja", &[("nombre", nombre)])).unwrap();
    assert_eq!((baja.proyecto.as_str(), baja.impedimentos.len()), (nombre, 0));
    let borrar = |confirmacion: &str| {
        cliente.mandar::<Value>("/api/baja", &json!({"proyecto": nombre, "confirmacion": confirmacion})).map(|_| ())
    };
    assert!(matches!(borrar("otro"), Err(Fallo::DelServidor { .. })));
    assert!(Path::new(baja.carpeta.as_ref().unwrap()).exists());
    borrar(nombre).unwrap();
    assert!(!Path::new(baja.carpeta.as_ref().unwrap()).exists());
    let quedan: Proyectos = cliente.pedir("/api/proyectos").unwrap();
    assert!(quedan.proyectos.iter().all(|proyecto| proyecto.nombre != nombre));
}

#[test]
fn las_reglas_de_un_proyecto_se_leen_sin_poner_nada() {
    let demo = Demo::nueva("reglas");
    let cliente = demo.servidor().cliente;
    let reglas: Reglas = cliente.pedir(&con_consulta("/api/reglas", &[("nombre", "Faro")])).unwrap();
    assert_eq!((reglas.proyecto.as_str(), reglas.activas), ("Faro", false));
    assert!(reglas.desactivar.ends_with(" Faro") && !reglas.controles.is_empty(), "{reglas:?}");
}

#[test]
fn lo_que_esta_en_marcha_y_con_que_se_lanza_un_agente() {
    let demo = Demo::nueva("marcha");
    let cliente = demo.servidor().cliente;
    let de_faro = |ruta: &str| con_consulta(ruta, &[("nombre", "Faro")]);
    let Servicios { servicios, pendiente } = cliente.pedir(&de_faro("/api/servicios")).unwrap();
    assert_eq!((servicios.len(), servicios[0].id.as_str(), servicios[0].puerto, pendiente), (1, "web", Some(8765), false));
    let registro = con_consulta("/api/registro", &[("nombre", "Faro"), ("servicio", "web")]);
    cliente.pedir::<Registro>(&registro).unwrap();
    let marcha = Marcha { servicios: Some(servicios), ..Default::default() };
    assert!(!marcha.con_prisa(), "nada está cambiando");

    let Agentes { agentes, tope, modelos } = cliente.pedir(&de_faro("/api/agentes")).unwrap();
    assert!(agentes.is_empty() && tope > 0);
    assert_eq!(modelos.iter().filter(|modelo| modelo.defecto).count(), 1, "{modelos:?}");

    // La demostración no lanza ninguno, y dice por qué; una tarea que ya no es esa ni se intenta.
    let faro = detalle(&cliente, "Faro");
    let tarea = faro.tareas.iter().find(|tarea| tarea.auto && !tarea.hecha).unwrap();
    let lanzar = |texto: &str| {
        let cuerpo =
            json!({"proyecto": "Faro", "accion": "lanzar", "linea": tarea.linea, "texto": texto, "herramienta": "claude-code"});
        cliente.mandar::<DelAgente>("/api/agente", &cuerpo).map(|_| ())
    };
    assert!(matches!(lanzar("otra cosa"), Err(Fallo::DelServidor { estado: 409, .. })));
    assert!(matches!(lanzar(&tarea.texto), Err(Fallo::DelServidor { mensaje, .. }) if !mensaje.is_empty()));

    let informe = con_consulta("/api/informe", &[("nombre", "Faro"), ("fichero", "no-esta.md")]);
    assert!(matches!(cliente.pedir::<Informe>(&informe), Err(Fallo::DelServidor { estado: 404, .. })));

    let Cuotas { herramientas } = cliente.pedir("/api/cuota").unwrap();
    assert!(herramientas.iter().any(|una| una.nombre == "claude-code"), "{herramientas:?}");
}

#[test]
fn al_cambiar_de_idioma_las_sesiones_siguen_abiertas() {
    let demo = Demo::nueva("idioma");
    let cliente = Arc::new(demo.servidor().cliente);
    let abierta: Abierta = cliente.mandar("/api/sesion", &json!({"proyecto": "Faro"})).unwrap();
    let id = abierta.terminal.unwrap().id;
    assert!(matches!(cliente.mandar::<Value>("/api/idioma", &json!({"idioma": "xx"})), Err(Fallo::DelServidor { .. })));
    cliente.mandar::<Value>("/api/idioma", &json!({"idioma": "en"})).unwrap();
    let textos: Textos = cliente.pedir("/api/textos").unwrap();
    assert!(textos.idioma == "en" && textos.idiomas.contains_key("es"), "{:?}", textos.idiomas);

    // La ventana se vuelve a montar y escucha de nuevo: la sesión llega viva con la foto.
    let foto = hasta(&escuchar(&cliente), |a| *a == Aviso::Suceso(Suceso::AlDia));
    let suya = |aviso: &Aviso| matches!(aviso, Aviso::Suceso(Suceso::Alta { terminal }) if terminal.id == id && terminal.viva);
    assert!(foto.iter().any(suya), "{foto:?}");
}
