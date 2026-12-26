//! El Markdown de la bóveda, con las mismas reglas que `managents/web/md.js`. Aquí solo se entiende; lo pinta `notas.rs`.
//! Nada de lo que viene de las notas se interpreta como marcado: el texto se escapa antes de dárselo a Pango.

use gtk::glib;

#[derive(Debug, Clone, PartialEq)]
pub enum Bloque {
    Parrafo(String),
    Titulo(usize, String),
    Codigo(String),
    /// Con números o con puntos; cada elemento, con su nivel (0 a 2).
    Lista(bool, Vec<(usize, String)>),
    Tabla {
        cabecera: Vec<String>,
        filas: Vec<Vec<String>>,
    },
}

/// Lo que va entre `abre` y `cierra` al principio del texto, si no está vacío ni lleva nada de `sin`.
fn entre<'a>(texto: &'a str, abre: &str, cierra: &str, sin: &[char]) -> Option<(&'a str, &'a str)> {
    let dentro = texto.strip_prefix(abre)?;
    let fin = dentro.find(cierra)?;
    let contenido = &dentro[..fin];
    (!contenido.is_empty() && !contenido.contains(sin) && !contenido.contains('\n'))
        .then(|| (contenido, &dentro[fin + cierra.len()..]))
}

/// Código, negrita, cursiva y enlaces, como marcado de Pango. De un enlace queda su texto.
pub fn en_linea(texto: &str) -> String {
    let mut hecho = String::new();
    let mut llano = String::new();
    let mut resto = texto;
    while let Some(primero) = resto.chars().next() {
        let hallado = match primero {
            '`' => entre(resto, "`", "`", &[])
                .map(|(dentro, sigue)| (format!("<span font_family=\"JetBrains Mono, JetBrainsMono Nerd Font, Noto Sans Mono, monospace\" size=\"10.5pt\" color=\"#b6bfe0\">{}</span>", glib::markup_escape_text(dentro)), sigue)),
            '*' => entre(resto, "**", "**", &['*'])
                .map(|(dentro, sigue)| (format!("<b>{}</b>", glib::markup_escape_text(dentro)), sigue))
                .or_else(|| {
                    let (dentro, sigue) = entre(resto, "*", "*", &[])?;
                    (!dentro.starts_with(char::is_whitespace)).then(|| (format!("<i>{}</i>", glib::markup_escape_text(dentro)), sigue))
                }),
            '[' => entre(resto, "[[", "]]", &[']'])
                .map(|(dentro, sigue)| {
                    let (destino, alias) = dentro.split_once('|').unwrap_or((dentro, ""));
                    let visto = if alias.is_empty() { destino.rsplit('/').next().unwrap_or(destino) } else { alias };
                    (glib::markup_escape_text(visto).to_string(), sigue)
                })
                .or_else(|| {
                    let (visto, sigue) = entre(resto, "[", "]", &[])?;
                    let (_, sigue) = entre(sigue, "(", ")", &[])?;
                    Some((glib::markup_escape_text(visto).to_string(), sigue))
                }),
            _ => None,
        };
        match hallado {
            Some((marcado, sigue)) => {
                hecho += &glib::markup_escape_text(&std::mem::take(&mut llano));
                hecho += &marcado;
                resto = sigue;
            }
            None => {
                llano.push(primero);
                resto = &resto[primero.len_utf8()..];
            }
        }
    }
    hecho + &glib::markup_escape_text(&llano)
}

/// (sangría, con número, contenido) si la línea es un elemento de lista.
fn elemento(linea: &str) -> Option<(usize, bool, &str)> {
    let sin_sangria = linea.trim_start();
    let sangria = linea.len() - sin_sangria.len();
    let cifras = sin_sangria.len() - sin_sangria.trim_start_matches(|c: char| c.is_ascii_digit()).len();
    let (numerada, resto) = match cifras {
        0 => (false, sin_sangria.strip_prefix(['-', '*'])?),
        _ => (true, sin_sangria[cifras..].strip_prefix('.')?),
    };
    resto.starts_with(char::is_whitespace).then(|| (sangria, numerada, resto.trim_start()))
}

/// Los elementos de primer nivel, con sus líneas de continuación unidas, o `None` si el texto no es solo una lista.
pub fn elementos_de_lista(texto: &str) -> Option<Vec<String>> {
    let mut elementos: Vec<String> = Vec::new();
    for linea in texto.lines().filter(|linea| !linea.trim().is_empty()) {
        match elemento(linea) {
            Some((0, _, contenido)) => elementos.push(contenido.into()),
            _ if linea.starts_with(char::is_whitespace) => {
                let ultimo = elementos.last_mut()?;
                ultimo.push(' ');
                *ultimo += linea.trim();
            }
            _ => return None,
        }
    }
    (!elementos.is_empty()).then_some(elementos)
}

fn celdas(fila: &str) -> Vec<String> {
    let fila = fila.trim();
    let fila = fila.strip_prefix('|').unwrap_or(fila);
    fila.strip_suffix('|').unwrap_or(fila).split('|').map(|celda| celda.trim().into()).collect()
}

fn sin_comentarios(texto: &str) -> String {
    let mut hecho = String::new();
    let mut resto = texto;
    while let Some((antes, desde)) = resto.split_once("<!--") {
        let Some((_, despues)) = desde.split_once("-->") else { break };
        hecho += antes;
        resto = despues;
    }
    hecho + resto
}

pub fn bloques(texto: &str) -> Vec<Bloque> {
    let limpio = sin_comentarios(texto);
    let lineas: Vec<&str> = limpio.lines().collect();
    let mut hechos = Vec::new();
    let mut parrafo: Vec<&str> = Vec::new();
    let mut i = 0;
    let es_valla = |linea: &str| linea.trim_start().starts_with("```");
    let es_tabla = |linea: &str| linea.trim_start().starts_with('|');
    while i < lineas.len() {
        let linea = lineas[i];
        let almohadillas = linea.len() - linea.trim_start_matches('#').len();
        let titulo = (1..=6).contains(&almohadillas) && linea[almohadillas..].starts_with(char::is_whitespace);
        let especial = es_valla(linea) || titulo || es_tabla(linea) || elemento(linea).is_some();
        if (especial || linea.trim().is_empty()) && !parrafo.is_empty() {
            hechos.push(Bloque::Parrafo(std::mem::take(&mut parrafo).join(" ")));
        }
        if es_valla(linea) {
            let hasta = lineas[i + 1..].iter().position(|l| es_valla(l)).map_or(lineas.len(), |n| i + 1 + n);
            hechos.push(Bloque::Codigo(lineas[i + 1..hasta].join("\n")));
            i = hasta + 1;
        } else if titulo {
            hechos.push(Bloque::Titulo(almohadillas, linea[almohadillas..].trim().into()));
            i += 1;
        } else if es_tabla(linea) {
            let hasta = lineas[i..].iter().position(|l| !es_tabla(l)).map_or(lineas.len(), |n| i + n);
            let mut filas: Vec<Vec<String>> = lineas[i..hasta].iter().map(|l| celdas(l)).collect();
            let con_cabecera = hasta - i > 1 && lineas[i + 1].chars().all(|c| c.is_whitespace() || "|:-".contains(c));
            let cabecera = if con_cabecera { filas.drain(..2).next().unwrap() } else { Vec::new() };
            hechos.push(Bloque::Tabla { cabecera, filas });
            i = hasta;
        } else if let Some((_, numerada, _)) = elemento(linea) {
            let mut elementos: Vec<(usize, String)> = Vec::new();
            while i < lineas.len() {
                if let Some((sangria, _, contenido)) = elemento(lineas[i]) {
                    elementos.push(((sangria / 2).min(2), contenido.into()));
                } else if lineas[i].starts_with(char::is_whitespace) && !lineas[i].trim().is_empty() {
                    let ultimo = elementos.last_mut().unwrap();
                    ultimo.1.push(' ');
                    ultimo.1 += lineas[i].trim();
                } else {
                    break;
                }
                i += 1;
            }
            hechos.push(Bloque::Lista(numerada, elementos));
        } else {
            if !linea.trim().is_empty() {
                parrafo.push(linea.trim());
            }
            i += 1;
        }
    }
    if !parrafo.is_empty() {
        hechos.push(Bloque::Parrafo(parrafo.join(" ")));
    }
    hechos
}

#[derive(Debug, Clone, Copy, PartialEq)]
pub enum Clase {
    Encargo,
    Herramienta,
    Error,
    Texto,
}

/// Un apunte del registro de un agente. `nombre`: el del encargo o el de la herramienta.
#[derive(Debug, Clone, PartialEq)]
pub struct Apunte {
    pub clase: Clase,
    pub hora: String,
    pub nombre: String,
    pub texto: String,
}

/// «[10:42:07] resto»: la hora y lo que sigue.
fn con_hora(linea: &str) -> Option<(&str, &str)> {
    let (hora, resto) = linea.strip_prefix('[')?.split_once("] ")?;
    let bien = hora.len() == 8 && hora.bytes().enumerate().all(|(i, c)| if i % 3 == 2 { c == b':' } else { c.is_ascii_digit() });
    bien.then_some((hora, resto))
}

/// El registro de un agente, apunte a apunte. Las líneas sin hora siguen al de antes. `encargos`: cómo empieza un encargo
/// en cada idioma («Encargo:»).
pub fn apuntes(texto: &str, encargos: &[String]) -> Vec<Apunte> {
    let lineas: Vec<&str> = texto.trim_end_matches('\n').split('\n').collect();
    let con_horas = lineas.iter().any(|linea| con_hora(linea).is_some());
    let mut hechos: Vec<Apunte> = Vec::new();
    for linea in lineas {
        let (hora, resto) = con_hora(linea).unwrap_or(("", linea));
        if let Some(ultimo) = hechos.last_mut().filter(|_| con_horas && hora.is_empty()) {
            ultimo.texto.push('\n');
            ultimo.texto += linea;
            continue;
        }
        let encargo = encargos.iter().find_map(|marca| Some((marca, resto.strip_prefix(marca.as_str())?.strip_prefix(' ')?)));
        let herramienta = resto.strip_prefix("▸ ").and_then(|suyo| suyo.split_once(':')).filter(|(nombre, _)| !nombre.is_empty());
        let (clase, nombre, texto) = match (encargo, herramienta, resto.strip_prefix("✗ ")) {
            (Some((marca, texto)), ..) => (Clase::Encargo, marca.trim_end_matches(':'), texto),
            (_, Some((nombre, texto)), _) => (Clase::Herramienta, nombre, texto.strip_prefix(' ').unwrap_or(texto)),
            (.., Some(texto)) => (Clase::Error, "", texto),
            _ => (Clase::Texto, "", resto),
        };
        hechos.push(Apunte { clase, hora: hora.into(), nombre: nombre.into(), texto: texto.into() });
    }
    hechos
}

/// Un elemento de un informe: lo medido es «**Rótulo:** valor»; lo que afirma el agente, «**1.** ✓ texto», con la marca de
/// su prueba.
#[derive(Debug, PartialEq)]
pub enum DeInforme<'a> {
    Medido(&'a str, &'a str),
    Afirmado(&'a str, char, &'a str),
    Suelto(&'a str),
}

pub fn de_informe(elemento: &str) -> DeInforme<'_> {
    let Some((fuerte, resto)) = elemento.strip_prefix("**").and_then(|dentro| dentro.split_once("**")) else {
        return DeInforme::Suelto(elemento);
    };
    if fuerte.trim_end().ends_with(':') {
        return DeInforme::Medido(fuerte, resto.trim_start());
    }
    let numero = fuerte.strip_suffix('.').is_some_and(|n| !n.is_empty() && n.bytes().all(|c| c.is_ascii_digit()));
    let marca = resto.strip_prefix(' ').and_then(|resto| {
        let marca = resto.chars().next().filter(|marca| "✓✗—".contains(*marca))?;
        Some((marca, resto[marca.len_utf8()..].strip_prefix(' ')?))
    });
    match marca {
        Some((marca, texto)) if numero => DeInforme::Afirmado(fuerte, marca, texto),
        _ => DeInforme::Suelto(elemento),
    }
}

const TITULO_MINIMO: usize = 12; // «Informe: …» no deja un título que diga algo

/// Las tareas son frases largas: su título llega hasta donde empieza el detalle (dos puntos, punto y coma, punto o un
/// paréntesis que cierra la frase), sin cortar dentro de código, comillas u otro paréntesis.
pub fn separar_titulo(texto: &str) -> (String, String) {
    let c: Vec<char> = texto.chars().collect();
    let junta = |trozo: &[char]| trozo.iter().collect::<String>();
    let (mut codigo, mut negrita, mut hondo, mut parentesis) = (false, false, 0usize, 0usize);
    let mut i = 0;
    while i < c.len() {
        if c[i] == '`' {
            codigo = !codigo;
        }
        if codigo || c[i] == '`' {
            i += 1;
            continue;
        }
        if c[i] == '*' && c.get(i + 1) == Some(&'*') {
            negrita = !negrita;
            i += 2;
            continue;
        }
        let suelto = hondo == 0 && !negrita && i >= TITULO_MINIMO;
        if "(«[".contains(c[i]) {
            if hondo == 0 {
                parentesis = if c[i] == '(' && suelto && c[i - 1] == ' ' { i } else { 0 };
            }
            hondo += 1;
        } else if ")»]".contains(c[i]) {
            hondo = hondo.saturating_sub(1);
            let acaba = match c.get(i + 1) {
                None => true,
                Some(signo) => ",;:.".contains(*signo) && c.get(i + 2).is_none_or(|sigue| *sigue == ' '),
            };
            if hondo == 0 && parentesis > 0 && acaba {
                return (junta(&c[..parentesis - 1]), junta(&c[parentesis..]));
            }
        }
        if suelto && c.get(i + 1) == Some(&' ') {
            let detalle = match c[i] {
                ':' | ';' => c.get(i + 2).is_some_and(|sigue| !sigue.is_whitespace()),
                '.' => c.get(i + 2).is_some_and(|sigue| sigue.is_uppercase()),
                _ => false,
            };
            if detalle {
                return (junta(&c[..i]), junta(&c[i + 2..]));
            }
        }
        i += 1;
    }
    (texto.into(), String::new())
}

#[cfg(test)]
mod pruebas {
    use super::*;

    fn llano(texto: &str) -> String {
        gtk::pango::parse_markup(&en_linea(texto), '\0').unwrap().1.to_string()
    }

    #[test]
    fn el_registro_de_un_agente_se_parte_en_apuntes() {
        let texto = "[10:00:01] Encargo: haz\n  esto\n[10:00:02] Miro.\n[10:00:03] ▸ Bash: ls: a\n[10:00:04] ✗ falla\n\n";
        let uno = |clase, hora: &str, nombre: &str, texto: &str| Apunte {
            clase,
            hora: hora.into(),
            nombre: nombre.into(),
            texto: texto.into(),
        };
        let esperados = [
            uno(Clase::Encargo, "10:00:01", "Encargo", "haz\n  esto"),
            uno(Clase::Texto, "10:00:02", "", "Miro."),
            uno(Clase::Herramienta, "10:00:03", "Bash", "ls: a"),
            uno(Clase::Error, "10:00:04", "", "falla"),
        ];
        assert_eq!(apuntes(texto, &["Task:".into(), "Encargo:".into()]), esperados);
        // Sin horas en ninguna, cada línea es un apunte.
        assert_eq!(apuntes("uno\n[no es hora] dos", &[]).len(), 2);
    }

    #[test]
    fn de_un_informe_se_distingue_lo_medido_de_lo_afirmado() {
        assert_eq!(de_informe("**Duración:** 3 min"), DeInforme::Medido("Duración:", "3 min"));
        assert_eq!(de_informe("**12.** ✗ No pasa"), DeInforme::Afirmado("12.", '✗', "No pasa"));
        for suelto in ["**1.** sin marca", "**Ojo** ✓ no es una afirmación", "sin negrita", "**sin cerrar"] {
            assert_eq!(de_informe(suelto), DeInforme::Suelto(suelto));
        }
    }

    #[test]
    fn lo_que_viene_de_las_notas_no_es_marcado() {
        for texto in ["<b>no</b> & «sí»", "`a<b` y **x & y**", "[[x<y|<i>]]"] {
            assert!(!llano(texto).is_empty(), "{texto}");
        }
        assert_eq!(llano("<b>no</b> & «sí»"), "<b>no</b> & «sí»");
        assert_eq!(en_linea("**x** y *z*"), "<b>x</b> y <i>z</i>");
    }

    #[test]
    fn de_un_enlace_queda_su_texto_y_lo_que_no_cierra_se_deja() {
        assert_eq!(llano("[[Proyectos/Faro/Ficha]] [[a|El faro]] [ver](x.md)"), "Ficha El faro ver");
        assert_eq!(llano("[ ] suelto, 2 * 3 * 4 y `sin cerrar"), "[ ] suelto, 2 * 3 * 4 y `sin cerrar");
    }

    #[test]
    fn los_bloques_de_una_ficha() {
        let texto = "# Uno\n\nDos\ntres\n<!-- no -->\n- a\n  sigue\n  - b\n1. c\n\n| x | y |\n|---|---|\n| 1 | 2 |\n```bash\n# no es título\n```";
        assert_eq!(
            bloques(texto),
            [
                Bloque::Titulo(1, "Uno".into()),
                Bloque::Parrafo("Dos tres".into()),
                Bloque::Lista(false, vec![(0, "a sigue".into()), (1, "b".into()), (0, "c".into())]),
                Bloque::Tabla { cabecera: vec!["x".into(), "y".into()], filas: vec![vec!["1".into(), "2".into()]] },
                Bloque::Codigo("# no es título".into()),
            ]
        );
        assert_eq!(bloques("```\nsin cerrar"), [Bloque::Codigo("sin cerrar".into())]);
    }

    #[test]
    fn una_entrada_de_la_bitacora_es_una_lista_o_no_lo_es() {
        assert_eq!(elementos_de_lista("- Hecho: x\n  y\n- Pendiente: z"), Some(vec!["Hecho: x y".into(), "Pendiente: z".into()]));
        assert_eq!(elementos_de_lista("- a\nsuelto"), None);
        assert_eq!(elementos_de_lista(""), None);
    }

    #[test]
    fn el_titulo_de_una_tarea_acaba_donde_empieza_el_detalle() {
        let parte = |texto: &str| {
            let (titulo, detalle) = separar_titulo(texto);
            format!("{titulo}|{detalle}")
        };
        assert_eq!(
            parte("Decidir si pasa a escritorio: lo prueba unos días"),
            "Decidir si pasa a escritorio|lo prueba unos días"
        );
        assert_eq!(parte("Informe: esto no corta"), "Informe: esto no corta|");
        assert_eq!(parte("Restaurar `a: b` en la papelera (son dos)."), "Restaurar `a: b` en la papelera|(son dos).");
        assert_eq!(parte("Probar la versión 1.2 de todo. Después, nada"), "Probar la versión 1.2 de todo|Después, nada");
        assert_eq!(parte("Mirar «esto: aquello» y (esto) también"), "Mirar «esto: aquello» y (esto) también|");
    }
}
