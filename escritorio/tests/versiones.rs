//! Con un ManAgents que no se entiende con la aplicación, o sin ninguno. Una sola prueba: cada caso cambia el entorno del
//! proceso, que es de todos.

use std::os::unix::fs::PermissionsExt;
use std::path::Path;
use std::sync::atomic::Ordering;

use escritorio::encuentro::{conectar_o_arrancar, leer, Opciones, LANZADO};

#[test]
fn si_no_se_entienden_dice_cual_hay_que_actualizar() {
    let carpeta = std::env::temp_dir().join(format!("versiones-{}", std::process::id()));
    std::fs::create_dir_all(&carpeta).unwrap();
    let orden = carpeta.join("orden-managents");
    let repo = Path::new(env!("CARGO_MANIFEST_DIR")).parent().unwrap();
    for (clave, valor) in [("XDG_RUNTIME_DIR", &carpeta), ("XDG_CACHE_HOME", &carpeta), ("MANAGENTS_ORDEN", &orden)] {
        std::env::set_var(clave, valor);
    }
    for (clave, valor) in [("LC_ALL", "es_ES.UTF-8"), ("PYTHONDONTWRITEBYTECODE", "1")] {
        std::env::set_var(clave, valor);
    }
    let opciones = Opciones { demo: true };
    let con = |guion: &str| {
        std::fs::write(&orden, guion).unwrap();
        std::fs::set_permissions(&orden, std::fs::Permissions::from_mode(0o755)).unwrap();
        conectar_o_arrancar(&opciones)
    };
    let motivo = |hecho: Result<_, String>| hecho.err().expect("se ha conectado");
    // El de este repo, diciendo otro contrato; `None`, sin decir ninguno.
    let real = |contrato: Option<u32>| {
        let cambio = contrato.map_or(
            "e.publicar = lambda f, d, p=e.publicar: p(f, {c: v for c, v in d.items() if c != 'contrato'})".into(),
            |n| format!("e.CONTRATO = {n}"),
        );
        let repo = repo.display();
        format!("#!/usr/bin/env python3\nimport sys\nsys.path.insert(0, '{repo}')\nfrom managents import encuentro as e, servidor\n{cambio}\nservidor.main()\n")
    };

    let falta = motivo(conectar_o_arrancar(&opciones));
    assert!(falta.contains("no la encuentra") && falta.contains("pipx install"), "{falta}");

    // De antes de que hubiera aplicación: no conoce los argumentos.
    let sin_ellos = motivo(con("#!/bin/sh\nexit 2\n"));
    assert!(sin_ellos.contains("ManAgents es más antiguo"), "{sin_ellos}");
    let otro_fallo = motivo(con("#!/bin/sh\necho la bóveda no está >&2\nexit 1\n"));
    assert!(otro_fallo.contains("la bóveda no está"), "{otro_fallo}");

    for (contrato, dicho) in
        [(None, "ManAgents es más antiguo"), (Some(0), "ManAgents es más antiguo"), (Some(2), "Esta aplicación es más antigua")]
    {
        let motivo = motivo(con(&real(contrato)));
        assert!(motivo.contains(dicho), "{contrato:?}: {motivo}");
        // El que arrancó para nada no se queda en marcha.
        assert_eq!(LANZADO.load(Ordering::Relaxed), 0);
        assert!(leer(&opciones.fichero()).is_none(), "{contrato:?}: sigue apuntado");
    }

    let vale = con(&real(Some(1))).map_err(|motivo| panic!("{motivo}")).unwrap();
    // Uno que ya estaba y no vale se deja como está: es de la persona.
    let texto = std::fs::read_to_string(opciones.fichero()).unwrap();
    std::fs::write(opciones.fichero(), texto.replace("\"contrato\": 1", "\"contrato\": 0")).unwrap();
    let antiguo = motivo(conectar_o_arrancar(&opciones));
    assert!(antiguo.contains("ManAgents es más antiguo"), "{antiguo}");
    assert!(vale.cliente.pedir::<serde_json::Value>("/api/proyectos").is_ok(), "lo ha parado");

    let _ = std::process::Command::new("kill").arg(vale.apuntado.pid.to_string()).status();
    std::thread::sleep(std::time::Duration::from_millis(500));
    let _ = std::fs::remove_dir_all(&carpeta);
}
