//! El idioma de ManAgents. El catálogo es el de `managents/textos/`, que da el servidor (`/api/textos`): como en
//! Python y en la web, la clave es el propio texto en español. `tests/test_idioma.py` mira también estos ficheros.

use std::collections::BTreeMap;
use std::fmt::Display;
use std::sync::RwLock;

use gtk::glib;
use serde::Deserialize;

#[derive(Debug, Clone, Default, Deserialize)]
pub struct Textos {
    pub idioma: String,
    /// Código → cómo lo llama quien lo habla.
    pub idiomas: BTreeMap<String, String>,
    textos: BTreeMap<String, String>,
    /// Cómo se llama en cada idioma cada campo de la bitácora («Seguir por»): las notas pueden ser de antes de cambiarlo.
    pub campos_de_bitacora: BTreeMap<String, Vec<String>>,
    pub encargos: Vec<String>,
}

static ACTUAL: RwLock<Option<Textos>> = RwLock::new(None);

pub fn poner(textos: Textos) {
    *ACTUAL.write().unwrap() = Some(textos);
}

pub fn actual() -> Textos {
    ACTUAL.read().unwrap().clone().unwrap_or_default()
}

/// El texto en el idioma elegido; mientras no llega el catálogo, o si no lo trae, tal como está escrito.
pub fn t(texto: &str) -> String {
    let actual = ACTUAL.read().unwrap();
    actual.as_ref().and_then(|a| a.textos.get(texto)).map_or(texto, String::as_str).to_string()
}

/// Lo mismo, con sus `{huecos}` rellenos. Un hueco sin valor se queda como está.
pub fn t_con(texto: &str, huecos: &[(&str, &dyn Display)]) -> String {
    rellenar(&t(texto), huecos)
}

/// De una vez y no con un `replace` por hueco: un valor puede llevar llaves (un título de sesión, por ejemplo).
fn rellenar(texto: &str, huecos: &[(&str, &dyn Display)]) -> String {
    let mut hecho = String::new();
    let mut resto = texto;
    while let Some(abre) = resto.find('{') {
        let (antes, desde) = resto.split_at(abre);
        hecho += antes;
        let valor = desde.find('}').and_then(|cierra| {
            let nombre = &desde[1..cierra];
            huecos.iter().find(|(clave, _)| *clave == nombre).map(|(_, valor)| (valor, cierra + 1))
        });
        match valor {
            Some((valor, fin)) => {
                hecho += &valor.to_string();
                resto = &desde[fin..];
            }
            None => {
                hecho.push('{');
                resto = &desde[1..];
            }
        }
    }
    hecho + resto
}

/// Sin tildes ni mayúsculas, para comparar.
pub fn plano(texto: &str) -> String {
    let suelto = glib::normalize(texto, glib::NormalizeMode::Default);
    suelto.chars().filter(|letra| !('\u{300}'..='\u{36f}').contains(letra)).collect::<String>().to_lowercase()
}

/// Si el texto contiene lo que se busca. Sin búsqueda, todos valen.
pub fn coincide(texto: &str, busqueda: &str) -> bool {
    busqueda.is_empty() || plano(texto).contains(&plano(busqueda))
}

fn en_espanol() -> bool {
    ACTUAL.read().unwrap().as_ref().is_none_or(|a| a.idioma != "en")
}

/// Con los separadores de cada idioma. En español, los de miles solo desde cinco cifras.
fn con_decimales(n: f64, cuantos: usize) -> String {
    let (miles, decimal, desde) = if en_espanol() { ('.', ',', 5) } else { (',', '.', 4) };
    let escrito = format!("{:.cuantos$}", n.abs());
    let (entera, decimales) = escrito.split_once('.').unwrap_or((&escrito, ""));
    let mut salida = String::from(if n < 0.0 { "-" } else { "" });
    for (i, cifra) in entera.chars().enumerate() {
        if i > 0 && entera.len() >= desde && (entera.len() - i).is_multiple_of(3) {
            salida.push(miles);
        }
        salida.push(cifra);
    }
    if !decimales.is_empty() {
        salida.push(decimal);
        salida += decimales;
    }
    salida
}

pub fn cifra(n: u64) -> String {
    con_decimales(n as f64, 0)
}

pub fn en_dolares(coste: f64) -> String {
    t_con("{cifra} $", &[("cifra", &con_decimales(coste, 2))])
}

pub fn en_miles(tokens: u64) -> String {
    match tokens {
        0..1000 => tokens.to_string(),
        1000..10_000 => format!("{}k", con_decimales(tokens as f64 / 1000.0, 1)),
        _ => format!("{}k", (tokens as f64 / 1000.0).round()),
    }
}

/// En la órbita hay sitio para uno: «37,5k», y «150k» desde cien mil.
pub fn en_miles_con_decimal(tokens: u64) -> String {
    match tokens {
        1000..100_000 => format!("{}k", con_decimales(tokens as f64 / 1000.0, 1)),
        _ => en_miles(tokens),
    }
}

#[cfg(test)]
mod pruebas {
    use super::*;

    #[test]
    fn los_huecos_se_rellenan_de_una_vez_y_en_el_orden_del_texto() {
        assert_eq!(rellenar("{b} de {a}, {c}", &[("a", &"{b}"), ("b", &2)]), "2 de {b}, {c}");
        assert_eq!(rellenar("sin cerrar { y {a}", &[("a", &1)]), "sin cerrar { y 1");
    }

    #[test]
    fn se_busca_sin_tildes_ni_mayusculas() {
        assert!(coincide("Previsión de VIENTO", "prevision") && coincide("prevision", "SIÓN"));
        assert!(coincide("Montan\u{303}a", "montaña"), "la tilde puede ir suelta");
        assert!(coincide("lo que sea", "") && !coincide("Previsión", "mareas"));
    }

    #[test]
    fn las_cifras_llevan_los_separadores_del_espanol() {
        assert_eq!((cifra(1234), cifra(1_234_567)), ("1234".into(), "1.234.567".into()));
        assert_eq!((en_dolares(1234.5), en_dolares(0.0)), ("1234,50 $".into(), "0,00 $".into()));
        assert_eq!([en_miles(999), en_miles(1000), en_miles(9999), en_miles(96_400)], ["999", "1,0k", "10,0k", "96k"]);
        assert_eq!([999, 37_512, 150_400].map(en_miles_con_decimal), ["999", "37,5k", "150k"]);
    }
}
