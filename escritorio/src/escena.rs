//! La escena: el cielo a toda la ventana y, en el hueco del visor, el astro del proyecto con sus sesiones en órbita. La
//! pinta OpenGL en un `GtkGLArea` (`escena.glsl`); los rótulos van encima, como texto de GTK, puestos con la misma cámara.
//!
//!   distancia al centro = contexto · tamaño = coste · color = ligera o pesada · anillo dorado = umbral de aviso
//!
//! Semillas, colores, medidas y encuadre son los de `managents/web/escena.js`: el cielo y cada planeta salen iguales.

use std::cell::{Cell, RefCell};
use std::collections::{HashMap, HashSet};
use std::f32::consts::TAU;
use std::rc::Rc;

use glow::HasContext;
use gtk::prelude::*;
use gtk::{glib, graphene, pango};

use crate::datos::Sesion;
use crate::idioma::{en_miles, t};
use crate::piezas::{color, Lienzo, ORO, TINTA_2, TINTA_3, VERDE};

const R_MIN: f32 = 3.9;
const R_MAX: f32 = 13.5;
const CAMPO: f32 = 42.0;
const AZIMUT: f32 = 0.6;
const ELEVACION: f32 = 0.5;
const COSTE_CON_ANILLOS: f64 = 100.0;
/// Las que se pintan, de la más reciente a la más antigua. Las órbitas van en una lista del sombreador, y tiene tope.
const PLANETAS: usize = 64;
const LADO_DE_LA_NEBULOSA: i32 = 2048;
const ASTROS: [&str; 5] = ["#ffc24d", "#ffb03b", "#ff9f38", "#ffcc5e", "#ffa648"];
type Paleta = [&'static str; 3];
const LIGERAS: [Paleta; 3] =
    [["#0b3a47", "#2fa39a", "#c4f7ea"], ["#0c3550", "#38a9c4", "#d0f4ff"], ["#0d4636", "#5cc8b8", "#e6fff5"]];
const PESADAS: [Paleta; 3] =
    [["#4a1208", "#e2542f", "#ffc79e"], ["#45101f", "#e0456a", "#ffc0ad"], ["#4a2606", "#f0862e", "#ffe2a8"]];
const VACIA: Paleta = ["#262b40", "#6c7594", "#c6ccdf"];

/// La misma semilla que en la web: cada proyecto y cada sesión conservan su aspecto.
fn semilla(texto: &str) -> u32 {
    texto.encode_utf16().fold(2166136261, |valor, unidad| (valor ^ unidad as u32).wrapping_mul(16777619))
}

/// El generador de la web (`azar`): con la misma semilla, el mismo cielo.
struct Azar(u32);

impl Azar {
    fn sigue(&mut self) -> f32 {
        self.0 = self.0.wrapping_add(0x6d2b79f5);
        let mut t = self.0;
        t = (t ^ (t >> 15)).wrapping_mul(t | 1);
        t ^= t.wrapping_add((t ^ (t >> 7)).wrapping_mul(t | 61));
        ((t ^ (t >> 14)) as f64 / 4294967296.0) as f32
    }

    fn campana(&mut self) -> f32 {
        (self.sigue() + self.sigue() + self.sigue() + self.sigue() - 2.0) / 2.0
    }
}

pub fn color_de_proyecto(nombre: &str) -> &'static str {
    ASTROS[semilla(nombre) as usize % ASTROS.len()]
}

fn lineal(hex: &str) -> [f32; 3] {
    let c = color(hex);
    [c.red(), c.green(), c.blue()].map(|n| if n <= 0.04045 { n / 12.92 } else { ((n + 0.055) / 1.055).powf(2.4) })
}

fn mezcla(a: [f32; 3], b: [f32; 3], parte: f32) -> [f32; 3] {
    std::array::from_fn(|i| a[i] + (b[i] - a[i]) * parte)
}

struct Planeta {
    tonos: [[f32; 3]; 3],
    tipo: f32,
    semilla: f32,
    inclinacion: (f32, f32),
    vuelta: f32,
    con_anillos: bool,
    orbita: f32,
    radio: f32,
    angulo: f32,
    abierta: bool,
    rotulo: String,
    /// Cuánto espera a salir, en segundos.
    espera: f32,
}

#[derive(Default)]
struct Sistema {
    astro: [f32; 3],
    planetas: Vec<Planeta>,
    aviso: u64,
    /// Cuántos umbrales caben hasta el borde.
    umbrales: f32,
}

fn radio_de(parte: f32) -> f32 {
    R_MIN + parte.min(1.0).sqrt() * (R_MAX - R_MIN)
}

impl Sistema {
    fn nuevo(proyecto: &str, sesiones: &[Sesion], aviso: u64, abiertas: &HashSet<String>) -> Sistema {
        let maximo = sesiones.iter().filter_map(|s| s.contexto).fold(2 * aviso, u64::max) as f32;
        let planetas = sesiones.iter().take(PLANETAS).enumerate().map(|(orden, sesion)| {
            let suya = semilla(&sesion.id);
            let paleta = match sesion.contexto {
                None => VACIA,
                Some(n) if n >= aviso => PESADAS[suya as usize % 3],
                Some(_) => LIGERAS[suya as usize % 3],
            };
            let coste = sesion.coste.unwrap_or(0.0);
            let con_anillos = coste >= COSTE_CON_ANILLOS;
            let abierta = abiertas.contains(&sesion.id);
            let cifra = sesion.contexto.map(en_miles);
            let rotulo = if abierta { cifra.into_iter().chain([t("sesión abierta")]).collect() } else { Vec::from_iter(cifra) };
            Planeta {
                tonos: paleta.map(lineal),
                tipo: if sesion.contexto.is_none() {
                    2.0
                } else if con_anillos {
                    0.0
                } else {
                    (suya % 3) as f32
                },
                semilla: (suya % 1000) as f32 / 10.0,
                inclinacion: (((suya >> 4) % 100) as f32 / 100.0 * 0.5 - 0.25, ((suya >> 11) % 100) as f32 / 100.0 * 0.7 - 0.35),
                vuelta: 0.12 + ((suya >> 7) % 100) as f32 / 100.0 * 0.3,
                con_anillos,
                orbita: sesion.contexto.map_or(R_MIN - 1.0, |n| radio_de(n as f32 / maximo)),
                radio: 0.34 + 0.6 * ((1.0 + coste).log10() / 601f64.log10()).min(1.0) as f32,
                angulo: (suya as f64 / 4294967296.0) as f32 * TAU,
                abierta,
                rotulo: rotulo.join(" · "),
                espera: 0.5 + orden as f32 * 0.07,
            }
        });
        Sistema {
            astro: lineal(color_de_proyecto(proyecto)),
            planetas: planetas.collect(),
            aviso,
            umbrales: maximo / aviso.max(1) as f32,
        }
    }

    fn umbral(&self) -> f32 {
        radio_de(1.0 / self.umbrales)
    }
}

impl Planeta {
    /// Los de dentro van más deprisa.
    fn angulo(&self, tiempo: f32) -> f32 {
        self.angulo + tiempo * 0.07 * (R_MIN / self.orbita).powf(1.5)
    }

    fn sitio(&self, tiempo: f32) -> [f32; 3] {
        let angulo = self.angulo(tiempo);
        [angulo.cos() * self.orbita, 0.0, angulo.sin() * self.orbita]
    }

    /// Cuánto ha salido ya, de 0 a 1.
    fn escala(&self, desde: f32) -> f32 {
        1.0 - (-6.0 * (desde - self.espera).max(0.0)).exp()
    }
}

/// Un rectángulo de la ventana, desde arriba a la izquierda.
#[derive(Clone, Copy, Debug, Default)]
struct Caja {
    x: f32,
    y: f32,
    ancho: f32,
    alto: f32,
}

/// Desde dónde se mira: lo que gira la persona al arrastrar y lo que se mueve solo.
#[derive(Clone, Copy)]
struct Mirada {
    azimut: f32,
    elevacion: f32,
    /// A cuántas veces su distancia está aún la cámara: al entrar, se acerca.
    entrada: f32,
}

/// La cámara de la web: el astro cae en el centro del visor, y sube lo justo para que la leyenda no tape las órbitas.
struct Camara {
    ojo: [f32; 3],
    frente: [f32; 3],
    derecha: [f32; 3],
    arriba: [f32; 3],
    foco: f32,
    /// Desde abajo a la izquierda, como en OpenGL.
    centro: (f32, f32),
}

const ALTO_DEL_ROTULO: f32 = 21.0;

impl Camara {
    /// `leyenda`: su borde derecho y el de arriba, dentro del visor.
    fn nueva(alto: f32, visor: Caja, leyenda: Option<(f32, f32)>, mirada: Mirada) -> Camara {
        let foco = alto / 2.0 / (CAMPO.to_radians() / 2.0).tan();
        let (se, ce) = mirada.elevacion.sin_cos();
        let borde = R_MAX + 2.2;
        let cerca = (foco * (borde / (visor.ancho / 2.0)).max((borde * se + 2.0) / (visor.alto / 2.0))).clamp(18.0, 150.0);
        let (lejos, sube) = leyenda.map_or((cerca, 0.0), |leyenda| Self::librar(foco, cerca, visor, leyenda, mirada.elevacion));
        let distancia = lejos * mirada.entrada;
        let (sa, ca) = mirada.azimut.sin_cos();
        let frente = [-ce * sa, -se, -ce * ca];
        Camara {
            ojo: frente.map(|n| -n * distancia),
            frente,
            derecha: [ca, 0.0, -sa],
            arriba: [-se * sa, ce, -se * ca],
            foco,
            centro: (visor.x + visor.ancho / 2.0, alto - (visor.y + visor.alto / 2.0 - sube)),
        }
    }

    /// A qué distancia y cuánto más arriba, para que la órbita de fuera no pase por detrás de la leyenda.
    fn librar(foco: f32, cerca: f32, visor: Caja, leyenda: (f32, f32), elevacion: f32) -> (f32, f32) {
        let (derecha, techo, medio) = (leyenda.0 + 8.0, leyenda.1, visor.alto / 2.0);
        let borde = R_MAX + 0.9; // la órbita y medio planeta
        let (alto, fondo) = (borde * elevacion.sin(), borde * elevacion.cos());
        // Lo que tiene que subir: se mira el cuarto de órbita de delante a la izquierda.
        let falta = |lejos: f32| {
            (0..=24).fold(0.0f32, |sube, i| {
                let (s, c) = (i as f32 / 24.0 * TAU / 4.0).sin_cos();
                let escala = foco / (lejos - fondo * c);
                if visor.ancho / 2.0 - borde * s * escala < derecha {
                    sube.max(medio + alto * c * escala + (ALTO_DEL_ROTULO - 6.0) - techo)
                } else {
                    sube
                }
            })
        };
        // Lo que puede subir: por detrás, la órbita ocupa menos. El margen es el de «Arrastra para girar».
        let sobra = |lejos: f32| (medio - alto * foco / (lejos + fondo) - 1.2 * ALTO_DEL_ROTULO).max(0.0);
        if falta(cerca) <= sobra(cerca) {
            return (cerca, falta(cerca));
        }
        let (mut corto, mut largo) = (cerca, 220.0);
        for _ in 0..10 {
            let lejos = (corto + largo) / 2.0;
            if falta(lejos) > sobra(lejos) {
                corto = lejos;
            } else {
                largo = lejos;
            }
        }
        (largo, falta(largo))
    }

    /// Dónde cae un punto y cuántos píxeles mide allí una unidad.
    fn a_pantalla(&self, punto: [f32; 3]) -> (f32, f32, f32) {
        let v: [f32; 3] = std::array::from_fn(|i| punto[i] - self.ojo[i]);
        let por = |eje: &[f32; 3]| v[0] * eje[0] + v[1] * eje[1] + v[2] * eje[2];
        let fondo = por(&self.frente);
        let (x, y) = (self.foco * por(&self.derecha) / fondo, self.foco * por(&self.arriba) / fondo);
        (self.centro.0 + x, self.centro.1 + y, self.foco / fondo)
    }

    /// La misma, para un lienzo con más píxeles por unidad.
    fn ampliada(mut self, escala: f32) -> Camara {
        self.foco *= escala;
        self.centro = (self.centro.0 * escala, self.centro.1 * escala);
        self
    }
}

// ---------- OpenGL ----------

const FUENTE: &str = include_str!("escena.glsl");
const RUIDO: &str = include_str!("ruido.glsl");

/// Un trozo de `escena.glsl`: lo que va de su raya `//#` a la siguiente.
fn trozo(nombre: &str) -> &'static str {
    let suyo = FUENTE.split("//# ").skip(1).filter_map(|trozo| trozo.split_once('\n')).find(|(suyo, _)| *suyo == nombre);
    suyo.unwrap_or_else(|| panic!("escena.glsl no tiene «{nombre}»")).1
}

/// Un programa con sus uniformes ya localizados.
struct Programa {
    programa: glow::Program,
    sitios: RefCell<HashMap<&'static str, Option<glow::UniformLocation>>>,
}

struct Pintor {
    gl: glow::Context,
    fondo: Programa,
    planeta: Programa,
    estela: Programa,
    polvo: Programa,
    estrella: Programa,
    nebulosa: glow::Texture,
    vacio: glow::VertexArray,
    motas: (glow::VertexArray, i32),
    estrellas: (glow::VertexArray, i32),
}

#[link(name = "EGL")]
extern "C" {
    fn eglGetProcAddress(nombre: *const std::ffi::c_char) -> *const std::ffi::c_void;
}

fn cielo_de_estrellas() -> Vec<f32> {
    const SUELTAS: usize = 9000;
    const EN_BANDA: usize = 17000;
    let mut azar = Azar(20261112);
    let mut todo = Vec::with_capacity((SUELTAS + EN_BANDA) * 8);
    for i in 0..SUELTAS + EN_BANDA {
        let banda = i >= SUELTAS;
        let hacia = if banda {
            // Una franja densa alrededor del ecuador de la cúpula.
            let (s, c) = (azar.sigue() * TAU).sin_cos();
            let (sl, cl) = (azar.campana() * 0.34).sin_cos();
            [c * cl, sl, s * cl]
        } else {
            let u = azar.sigue() * 2.0 - 1.0;
            let (s, c) = (azar.sigue() * TAU).sin_cos();
            let ancho = (1.0 - u * u).sqrt();
            [ancho * c, u, ancho * s]
        };
        let radio = 380.0 + azar.sigue() * 160.0;
        let clase = azar.sigue();
        let brillo = match clase {
            _ if banda => 0.4 + azar.sigue() * 0.4,
            ..0.72 => 0.65 + azar.sigue() * 0.3,
            ..0.96 => 1.0,
            _ => 1.7,
        };
        let tinte = match azar.sigue() {
            ..0.55 => [0.8, 0.87, 1.0],
            ..0.85 => [1.0, 0.97, 0.9],
            _ => [1.0, 0.82, 0.62],
        };
        let tamano = match clase {
            _ if banda => 1.4 + azar.sigue() * 1.5,
            ..0.72 => 1.8 + azar.sigue() * 1.5,
            ..0.96 => 3.0 + azar.sigue() * 2.0,
            _ => 5.5 + azar.sigue() * 3.5,
        };
        todo.extend(hacia.map(|n| n * radio));
        todo.push(tamano);
        todo.extend(tinte.map(|n| n * brillo));
        todo.push(azar.sigue());
    }
    todo
}

fn polvo_del_umbral() -> Vec<f32> {
    const MOTAS: usize = 2600;
    let mut azar = Azar(150000);
    let mut lista = |sacar: &dyn Fn(&mut Azar) -> f32| (0..MOTAS).map(|_| sacar(&mut azar)).collect::<Vec<f32>>();
    let columnas = [
        lista(&|a| a.sigue() * TAU),
        lista(&|a| a.campana() * 0.42),
        lista(&|a| a.campana() * 0.1),
        lista(&|a| 0.4 + a.sigue() * a.sigue() * 1.7),
        lista(&|a| a.sigue()),
    ];
    (0..MOTAS).flat_map(|i| columnas.each_ref().map(|columna| columna[i])).collect()
}

/// El giro de la cúpula, por columnas: primero en z, luego en y y al final en x.
fn giro_del_cielo(tiempo: f32) -> [f32; 9] {
    let ((sx, cx), (sy, cy), (sz, cz)) = (0.5f32.sin_cos(), (tiempo * 0.003).sin_cos(), 0.42f32.sin_cos());
    [
        cy * cz,
        cx * sz + sx * sy * cz,
        sx * sz - cx * sy * cz,
        -cy * sz,
        cx * cz - sx * sy * sz,
        sx * cz + cx * sy * sz,
        sy,
        -sx * cy,
        cx * cy,
    ]
}

/// El color de la cola de una estela: el del planeta, un paso hacia el violeta y más saturado.
fn color_de_cola(tono: &[f32; 3]) -> [f32; 3] {
    let visto = tono.map(|n| n.powf(1.0 / 2.2));
    let (mayor, menor) = (visto[0].max(visto[1]).max(visto[2]), visto[0].min(visto[1]).min(visto[2]));
    let (d, l) = (mayor - menor, (mayor + menor) / 2.0);
    if d <= 0.0 {
        return *tono;
    }
    let h = match visto {
        [r, g, b] if r == mayor => ((g - b) / d).rem_euclid(6.0),
        [r, g, b] if g == mayor => (b - r) / d + 2.0,
        [r, g, _] => (r - g) / d + 4.0,
    } / 6.0;
    let saturacion = (d / (1.0 - (2.0 * l - 1.0).abs()) * 1.15 + 0.1).min(1.0);
    let hacia = (0.75 - h + 1.5) % 1.0 - 0.5;
    let h = (h + hacia.signum() * hacia.abs().min(0.1)).rem_euclid(1.0);
    // Con la luminosidad en 0,5, cada canal va de (1 - s) / 2 a (1 + s) / 2.
    [0.0, 4.0, 2.0].map(|canal: f32| {
        let puro = (((h * 6.0 + canal) % 6.0 - 3.0).abs() - 1.0).clamp(0.0, 1.0);
        (0.5 + saturacion * (puro - 0.5)).powf(2.2)
    })
}

/// Compila y enlaza dos trozos de `escena.glsl`.
unsafe fn montar(gl: &glow::Context, cabecera: &str, vertices: &str, fragmento: &str) -> Result<Programa, String> {
    let programa = gl.create_program()?;
    let de_color = format!("{RUIDO}\n{}{}{}", trozo("revelar"), trozo("rayo"), trozo(fragmento));
    for (clase, fuente) in [(glow::VERTEX_SHADER, trozo(vertices)), (glow::FRAGMENT_SHADER, &de_color)] {
        let parte = gl.create_shader(clase)?;
        gl.shader_source(parte, &format!("{cabecera}{fuente}"));
        gl.compile_shader(parte);
        if !gl.get_shader_compile_status(parte) {
            return Err(format!("{vertices}, {fragmento}: {}", gl.get_shader_info_log(parte)));
        }
        gl.attach_shader(programa, parte);
        gl.delete_shader(parte);
    }
    gl.link_program(programa);
    if gl.get_program_link_status(programa) {
        Ok(Programa { programa, sitios: RefCell::default() })
    } else {
        Err(format!("{vertices}, {fragmento}: {}", gl.get_program_info_log(programa)))
    }
}

/// Puntos con sus datos en la memoria de la gráfica; `partes` dice cuántos números lleva cada atributo.
unsafe fn puntos(gl: &glow::Context, datos: &[f32], partes: [i32; 2]) -> Result<(glow::VertexArray, i32), String> {
    let (lista, memoria) = (gl.create_vertex_array()?, gl.create_buffer()?);
    gl.bind_vertex_array(Some(lista));
    gl.bind_buffer(glow::ARRAY_BUFFER, Some(memoria));
    let bytes: Vec<u8> = datos.iter().flat_map(|n| n.to_ne_bytes()).collect();
    gl.buffer_data_u8_slice(glow::ARRAY_BUFFER, &bytes, glow::STATIC_DRAW);
    let paso = partes[0] + partes[1];
    for (i, desde) in [(0, 0), (1, partes[0])] {
        gl.enable_vertex_attrib_array(i);
        gl.vertex_attrib_pointer_f32(i, partes[i as usize], glow::FLOAT, false, paso * 4, desde * 4);
    }
    Ok((lista, datos.len() as i32 / paso))
}

/// Pinta la nebulosa en una textura: es siempre la misma.
unsafe fn pintar_nebulosa(gl: &glow::Context, cabecera: &str, vacio: glow::VertexArray) -> Result<glow::Texture, String> {
    let una_vez = montar(gl, cabecera, "todo.vert", "nebulosa.frag")?;
    let (textura, lienzo) = (gl.create_texture()?, gl.create_framebuffer()?);
    let (ancho, alto) = (LADO_DE_LA_NEBULOSA, LADO_DE_LA_NEBULOSA / 2);
    gl.bind_texture(glow::TEXTURE_2D, Some(textura));
    let sin_datos = glow::PixelUnpackData::Slice(None);
    gl.tex_image_2d(glow::TEXTURE_2D, 0, glow::RGBA8 as i32, ancho, alto, 0, glow::RGBA, glow::UNSIGNED_BYTE, sin_datos);
    for (clave, valor) in [
        (glow::TEXTURE_MIN_FILTER, glow::LINEAR),
        (glow::TEXTURE_MAG_FILTER, glow::LINEAR),
        (glow::TEXTURE_WRAP_S, glow::REPEAT),
        (glow::TEXTURE_WRAP_T, glow::CLAMP_TO_EDGE),
    ] {
        gl.tex_parameter_i32(glow::TEXTURE_2D, clave, valor as i32);
    }
    gl.bind_framebuffer(glow::FRAMEBUFFER, Some(lienzo));
    gl.framebuffer_texture_2d(glow::FRAMEBUFFER, glow::COLOR_ATTACHMENT0, glow::TEXTURE_2D, Some(textura), 0);
    gl.viewport(0, 0, ancho, alto);
    gl.disable(glow::BLEND);
    gl.use_program(Some(una_vez.programa));
    gl.bind_vertex_array(Some(vacio));
    gl.draw_arrays(glow::TRIANGLES, 0, 3);
    gl.bind_framebuffer(glow::FRAMEBUFFER, None);
    gl.delete_framebuffer(lienzo);
    gl.delete_program(una_vez.programa);
    Ok(textura)
}

impl Pintor {
    fn nuevo() -> Result<Pintor, String> {
        unsafe {
            let gl = glow::Context::from_loader_function_cstr(|nombre| eglGetProcAddress(nombre.as_ptr()));
            let de_moviles = gl.get_parameter_string(glow::VERSION).contains("ES");
            let version = if de_moviles { "#version 300 es\nprecision highp float;" } else { "#version 330 core" };
            let cabecera =
                format!("{version}\n#define ORBITAS {PLANETAS}\n#define LADO {LADO_DE_LA_NEBULOSA}.0\n{}", trozo("comun"));
            if !de_moviles {
                gl.enable(glow::PROGRAM_POINT_SIZE);
            }
            let vacio = gl.create_vertex_array()?;
            let hacer = |vertices, fragmento| montar(&gl, &cabecera, vertices, fragmento);
            Ok(Pintor {
                fondo: hacer("todo.vert", "fondo.frag")?,
                planeta: hacer("planeta.vert", "planeta.frag")?,
                estela: hacer("estela.vert", "estela.frag")?,
                polvo: hacer("polvo.vert", "punto.frag")?,
                estrella: hacer("estrella.vert", "punto.frag")?,
                motas: puntos(&gl, &polvo_del_umbral(), [4, 1])?,
                estrellas: puntos(&gl, &cielo_de_estrellas(), [4, 4])?,
                nebulosa: pintar_nebulosa(&gl, &cabecera, vacio)?,
                vacio,
                gl,
            })
        }
    }

    fn usar<'a>(&'a self, programa: &'a Programa, camara: &Camara, tiempo: f32, tamano: (i32, i32)) -> Puesto<'a> {
        unsafe { self.gl.use_program(Some(programa.programa)) };
        let puesto = Puesto { gl: &self.gl, programa };
        puesto.numeros("uTam", &[tamano.0 as f32, tamano.1 as f32]);
        puesto.numeros("uCentro", &[camara.centro.0, camara.centro.1]);
        puesto.numeros("uFoco", &[camara.foco]);
        puesto.numeros("uTiempo", &[tiempo]);
        for (nombre, eje) in
            [("uOjo", camara.ojo), ("uFrente", camara.frente), ("uDerecha", camara.derecha), ("uArriba", camara.arriba)]
        {
            puesto.numeros(nombre, &eje);
        }
        puesto
    }

    /// Sin `con_sistema`, solo el cielo.
    fn pintar(
        &self,
        sistema: &Sistema,
        con_sistema: bool,
        camara: &Camara,
        momento: &Momento,
        (ancho, alto, escala): (i32, i32, i32),
        paneles: &[[i32; 4]],
    ) {
        let (gl, tiempo, tamano, escala) = (&self.gl, momento.tiempo, (ancho, alto), escala as f32);
        let cielo = giro_del_cielo(tiempo);
        let escala_de = |planeta: &Planeta| planeta.escala(momento.desde);
        unsafe {
            gl.viewport(0, 0, tamano.0, tamano.1);
            gl.disable(glow::DEPTH_TEST);
            gl.disable(glow::BLEND);
            gl.bind_vertex_array(Some(self.vacio));

            let fondo = self.usar(&self.fondo, camara, tiempo, tamano);
            gl.active_texture(glow::TEXTURE0);
            gl.bind_texture(glow::TEXTURE_2D, Some(self.nebulosa));
            gl.uniform_1_i32(fondo.sitio("uCielo").as_ref(), 0);
            gl.uniform_matrix_3_f32_slice(fondo.sitio("uGiroDelCielo").as_ref(), false, &cielo);
            fondo.numeros("uAstro", &sistema.astro);
            fondo.numeros("uUmbral", &[if con_sistema { sistema.umbral() } else { 0.0 }]);
            fondo.numeros("uMaximo", &[R_MAX]);
            fondo.numeros("uAviso", &[sistema.umbrales]);
            let orbitas: Vec<f32> = sistema.planetas.iter().flat_map(|p| [p.orbita, 0.12 * escala_de(p)]).collect();
            gl.uniform_1_i32(fondo.sitio("uCuantas").as_ref(), sistema.planetas.len() as i32);
            if !orbitas.is_empty() {
                gl.uniform_2_f32_slice(fondo.sitio("uOrbitas[0]").as_ref(), &orbitas);
            }
            gl.draw_arrays(glow::TRIANGLES, 0, 3);

            gl.enable(glow::BLEND);
            // Del que está más lejos al que está más cerca. Cada uno quita de alfa lo que tapa.
            gl.blend_func_separate(glow::ONE, glow::ONE_MINUS_SRC_ALPHA, glow::ZERO, glow::ONE_MINUS_SRC_ALPHA);
            let mut planetas: Vec<&Planeta> = sistema.planetas.iter().filter(|p| con_sistema && escala_de(p) > 0.01).collect();
            planetas.sort_by(|a, b| camara.a_pantalla(a.sitio(tiempo)).2.total_cmp(&camara.a_pantalla(b.sitio(tiempo)).2));
            let suyo = self.usar(&self.planeta, camara, tiempo, tamano);
            suyo.numeros("uAstro", &sistema.astro);
            for planeta in &planetas {
                let [x, y, z] = planeta.sitio(tiempo);
                suyo.numeros("uSitio", &[x, y, z, planeta.radio * escala_de(planeta)]);
                suyo.numeros(
                    "uAbarca",
                    &[if planeta.con_anillos {
                        2.5
                    } else if planeta.abierta {
                        2.3
                    } else {
                        1.2
                    }],
                );
                let anillos = if planeta.con_anillos { 1.0 } else { 0.0 };
                let abierta = if planeta.abierta { 1.0 } else { 0.0 };
                suyo.numeros("uGiro", &[planeta.inclinacion.0, planeta.inclinacion.1, tiempo * planeta.vuelta, anillos]);
                suyo.numeros("uClase", &[planeta.tipo, planeta.semilla, abierta, 1.0]);
                for (nombre, tono) in ["uA", "uB", "uC"].into_iter().zip(&planeta.tonos) {
                    suyo.numeros(nombre, tono);
                }
                gl.draw_arrays(glow::TRIANGLE_STRIP, 0, 4);
            }

            // Los paneles dejan ver el color del cielo, pero no sus puntos, que ensucian la letra: la web lo desenfoca.
            gl.disable(glow::BLEND);
            gl.color_mask(false, false, false, true);
            gl.clear_color(0.0, 0.0, 0.0, 0.0);
            gl.enable(glow::SCISSOR_TEST);
            for [x, y, ancho, alto] in paneles {
                gl.scissor(*x, *y, *ancho, *alto);
                gl.clear(glow::COLOR_BUFFER_BIT);
            }
            gl.disable(glow::SCISSOR_TEST);
            gl.color_mask(true, true, true, true);
            gl.enable(glow::BLEND);

            // Lo que solo brilla: se suma, y no se ve delante de lo sólido.
            gl.blend_func_separate(glow::DST_ALPHA, glow::ONE, glow::ZERO, glow::ONE);
            let suya = self.usar(&self.estela, camara, tiempo, tamano);
            for planeta in &planetas {
                let (arco, tamano) = ((7.0 / planeta.orbita).min(1.7), planeta.radio * escala_de(planeta));
                suya.numeros("uCinta", &[planeta.angulo(tiempo), planeta.orbita, arco, tamano]);
                suya.numeros("uTrazo", &[planeta.semilla, (tamano / (arco * planeta.orbita)).min(0.5), escala_de(planeta), 0.0]);
                suya.numeros("uA", &mezcla(planeta.tonos[2], planeta.tonos[1], 0.35));
                suya.numeros("uB", &planeta.tonos[1]);
                suya.numeros("uC", &color_de_cola(&planeta.tonos[1]));
                gl.draw_arrays(glow::TRIANGLE_STRIP, 0, 98);
            }
            let suyo = self.usar(&self.polvo, camara, tiempo, tamano);
            suyo.numeros("uUmbral", &[sistema.umbral()]);
            suyo.numeros("uEscala", &[escala]);
            gl.bind_vertex_array(Some(self.motas.0));
            gl.draw_arrays(glow::POINTS, 0, if con_sistema { self.motas.1 } else { 0 });
            let suyas = self.usar(&self.estrella, camara, tiempo, tamano);
            gl.uniform_matrix_3_f32_slice(suyas.sitio("uGiroDelCielo").as_ref(), false, &cielo);
            suyas.numeros("uEscala", &[escala]);
            gl.bind_vertex_array(Some(self.estrellas.0));
            gl.draw_arrays(glow::POINTS, 0, self.estrellas.1);

            // El alfa solo servía para esto: a GTK se le da un lienzo opaco.
            gl.disable(glow::BLEND);
            gl.color_mask(false, false, false, true);
            gl.clear_color(0.0, 0.0, 0.0, 1.0);
            gl.clear(glow::COLOR_BUFFER_BIT);
            gl.color_mask(true, true, true, true);
        }
    }
}

struct Puesto<'a> {
    gl: &'a glow::Context,
    programa: &'a Programa,
}

impl Puesto<'_> {
    fn sitio(&self, nombre: &'static str) -> Option<glow::UniformLocation> {
        let mut sitios = self.programa.sitios.borrow_mut();
        let buscar = || unsafe { self.gl.get_uniform_location(self.programa.programa, nombre) };
        *sitios.entry(nombre).or_insert_with(buscar)
    }

    fn numeros(&self, nombre: &'static str, valor: &[f32]) {
        let (gl, sitio) = (self.gl, self.sitio(nombre));
        unsafe {
            match valor.len() {
                1 => gl.uniform_1_f32_slice(sitio.as_ref(), valor),
                2 => gl.uniform_2_f32_slice(sitio.as_ref(), valor),
                3 => gl.uniform_3_f32_slice(sitio.as_ref(), valor),
                _ => gl.uniform_4_f32_slice(sitio.as_ref(), valor),
            }
        }
    }
}

// ---------- El widget ----------

/// Lo que cambia de un cuadro a otro.
struct Momento {
    tiempo: f32,
    /// Segundos desde que se puso el proyecto.
    desde: f32,
    mirada: Mirada,
    azimut: f32,
    elevacion: f32,
    /// Al arrastrar: dónde estaban azimut y elevación al empezar.
    arrastre: Option<(f32, f32)>,
}

impl Momento {
    fn pasar(&mut self, dt: f32) {
        let suave = |ritmo: f32| 1.0 - (-dt * ritmo).exp();
        self.tiempo += dt;
        self.desde += dt;
        if self.arrastre.is_none() {
            self.azimut += dt * 0.018;
        }
        self.mirada.azimut += (self.azimut - self.mirada.azimut) * suave(4.0);
        self.mirada.elevacion += (self.elevacion - self.mirada.elevacion) * suave(4.0);
        self.mirada.entrada += (1.0 - self.mirada.entrada) * suave(1.5);
    }

    /// Sin movimiento, todo está ya en su sitio.
    fn asentar(&mut self) {
        self.desde = 60.0;
        self.mirada = Mirada { azimut: self.azimut, elevacion: self.elevacion, entrada: 1.0 };
    }
}

pub struct Escena {
    pub nodo: gtk::Overlay,
    sistema: Rc<RefCell<Sistema>>,
    momento: Rc<RefCell<Momento>>,
    proyecto: RefCell<String>,
    area: gtk::GLArea,
}

impl Escena {
    /// `visor`: el hueco de la ventana en el que se centra el sistema y con el que se gira. `leyenda`, lo que no debe tapar.
    /// `paneles`: lo que va encima del cielo y no debe llevar estrellas detrás de la letra.
    pub fn nueva(visor: &gtk::Widget, leyenda: &gtk::Widget, paneles: &[gtk::Widget]) -> Escena {
        let area = gtk::GLArea::builder().hexpand(true).vexpand(true).build();
        let sistema: Rc<RefCell<Sistema>> = Rc::default();
        let quieta = Mirada { azimut: AZIMUT, elevacion: ELEVACION, entrada: 2.4 };
        let momento = Momento { tiempo: 0.0, desde: 0.0, mirada: quieta, azimut: AZIMUT, elevacion: ELEVACION, arrastre: None };
        let momento = Rc::new(RefCell::new(momento));
        let pintor: Rc<RefCell<Option<Pintor>>> = Rc::default();
        let nodo = gtk::Overlay::builder().child(&area).css_classes(["escena"]).build();

        let suyo = pintor.clone();
        area.connect_realize(move |area| {
            area.make_current();
            match area.error().map(|error| error.to_string()).map_or_else(Pintor::nuevo, Err) {
                Ok(nuevo) => drop(suyo.replace(Some(nuevo))),
                Err(error) => {
                    eprintln!("managents-escritorio: sin escena 3D: {error}");
                    area.set_visible(false);
                }
            }
        });
        let suyo = pintor.clone();
        area.connect_unrealize(move |area| {
            area.make_current();
            suyo.replace(None);
        });

        let (hueco, tapa, suyo) = (visor.downgrade(), leyenda.downgrade(), momento.clone());
        let camara = Rc::new(move |este: &gtk::Widget| {
            let (ancho, alto) = (este.width() as f32, este.height() as f32);
            let hueco = hueco.upgrade().filter(|hueco| hueco.is_mapped());
            let caja = hueco.as_ref().and_then(|hueco| hueco.compute_bounds(este)).filter(|caja| caja.width() > 1.0);
            let caja = caja.map_or(Caja { x: 0.0, y: 0.0, ancho, alto }, |caja| Caja {
                x: caja.x(),
                y: caja.y(),
                ancho: caja.width(),
                alto: caja.height().max(1.0),
            });
            let tapa = tapa.upgrade().filter(|tapa| tapa.is_mapped());
            let tapa = tapa.zip(hueco).and_then(|(tapa, hueco)| tapa.compute_bounds(&hueco)).map(|t| (t.x() + t.width(), t.y()));
            (Camara::nueva(alto, caja, tapa, suyo.borrow().mirada), caja)
        });

        let (suyo, suya, ahora, encuadre) = (pintor, sistema.clone(), momento.clone(), camara.clone());
        let paneles: Vec<_> = paneles.iter().map(|panel| panel.downgrade()).collect();
        let suyo_es = visor.downgrade();
        let se_ve = move || suyo_es.upgrade().is_some_and(|visor| visor.is_mapped());
        let se_ve_el_rotulo = se_ve.clone();
        area.connect_render(move |area, _| {
            if let Some(pintor) = suyo.borrow().as_ref() {
                let escala = area.scale_factor();
                let camara = encuadre(area.upcast_ref()).0.ampliada(escala as f32);
                let tamano = (area.width() * escala, area.height() * escala, escala);
                let paneles = paneles.iter().filter_map(|panel| panel.upgrade().filter(|panel| panel.is_mapped()));
                let paneles: Vec<_> = paneles
                    .filter_map(|panel| panel.compute_bounds(area))
                    .map(|c| {
                        // GTK cuenta desde arriba y OpenGL desde abajo.
                        let abajo = area.height() as f32 - c.y() - c.height();
                        [c.x(), abajo, c.width(), c.height()].map(|lado| lado as i32 * escala)
                    })
                    .collect();
                pintor.pintar(&suya.borrow(), se_ve(), &camara, &ahora.borrow(), tamano, &paneles);
            }
            glib::Propagation::Stop
        });

        let (suya, ahora) = (sistema.clone(), momento.clone());
        let rotulos = Lienzo::nuevo(0, 0, move |este, foto, _, alto| {
            if !se_ve_el_rotulo() {
                return;
            }
            let (camara, caja) = camara(este);
            pintar_rotulos(este, foto, alto, &suya.borrow(), &ahora.borrow(), &camara, caja);
        });
        rotulos.set_hexpand(true);
        rotulos.set_vexpand(true);
        nodo.add_overlay(&rotulos);

        Self::dejar_girar(visor, &momento, &area, &rotulos);
        Self::dar_cuerda(&area, &rotulos, &momento);
        Escena { nodo, sistema, momento, proyecto: RefCell::default(), area }
    }

    /// Arrastrar gira; con doble clic, la vista vuelve a su sitio.
    fn dejar_girar(visor: &gtk::Widget, momento: &Rc<RefCell<Momento>>, area: &gtk::GLArea, rotulos: &Lienzo) {
        visor.set_cursor_from_name(Some("grab"));
        let repintar = {
            let (area, rotulos, momento) = (area.clone(), rotulos.clone(), momento.clone());
            // Con «reducir movimiento» no corre el reloj: lo que se gira se ve porque se pide aquí.
            move || {
                if !area.settings().is_gtk_enable_animations() {
                    momento.borrow_mut().asentar();
                }
                area.queue_render();
                rotulos.queue_draw();
            }
        };
        let girar = gtk::GestureDrag::new();
        let (suyo, suya) = (momento.clone(), visor.downgrade());
        girar.connect_drag_begin(move |_, _, _| {
            let mut momento = suyo.borrow_mut();
            momento.arrastre = Some((momento.azimut, momento.elevacion));
            if let Some(visor) = suya.upgrade() {
                visor.set_cursor_from_name(Some("grabbing"));
            }
        });
        let (suyo, pedir) = (momento.clone(), repintar.clone());
        girar.connect_drag_update(move |_, dx, dy| {
            {
                let mut momento = suyo.borrow_mut();
                if let Some((azimut, elevacion)) = momento.arrastre {
                    momento.azimut = azimut - dx as f32 * 0.006;
                    momento.elevacion = (elevacion + dy as f32 * 0.005).clamp(0.16, 1.35);
                }
            }
            pedir();
        });
        let (suyo, suya) = (momento.clone(), visor.downgrade());
        girar.connect_drag_end(move |_, _, _| {
            suyo.borrow_mut().arrastre = None;
            if let Some(visor) = suya.upgrade() {
                visor.set_cursor_from_name(Some("grab"));
            }
        });
        visor.add_controller(girar);
        let recolocar = gtk::GestureClick::new();
        let suyo = momento.clone();
        recolocar.connect_pressed(move |_, veces, _, _| {
            if veces == 2 {
                {
                    let mut momento = suyo.borrow_mut();
                    momento.azimut = (momento.azimut / TAU).round() * TAU + AZIMUT;
                    momento.elevacion = ELEVACION;
                }
                repintar();
            }
        });
        visor.add_controller(recolocar);
    }

    /// Un cuadro de cada dos de la pantalla: es un fondo que se mueve despacio. Solo mientras se ve, y con «reducir
    /// movimiento», quieto.
    fn dar_cuerda(area: &gtk::GLArea, rotulos: &Lienzo, momento: &Rc<RefCell<Momento>>) {
        let reloj: Rc<RefCell<Option<gtk::TickCallbackId>>> = Rc::default();
        let (suyo, rotulos, momento) = (reloj.clone(), rotulos.clone(), momento.clone());
        area.connect_map(move |area| {
            let (momento, rotulos, toca, antes) = (momento.clone(), rotulos.clone(), Cell::new(false), Cell::new(None::<i64>));
            let tic = area.add_tick_callback(move |area, reloj| {
                let va = reloj.frame_time();
                let paso = antes.replace(Some(va)).map_or(0.0, |previo| (va - previo) as f32 / 1e6);
                if area.settings().is_gtk_enable_animations() {
                    momento.borrow_mut().pasar(paso.min(0.1));
                    if toca.replace(!toca.get()) {
                        area.queue_render();
                        rotulos.queue_draw();
                    }
                }
                glib::ControlFlow::Continue
            });
            suyo.replace(Some(tic));
        });
        area.connect_unmap(move |_| {
            if let Some(tic) = reloj.take() {
                tic.remove();
            }
        });
    }

    pub fn poner(&self, proyecto: &str, sesiones: &[Sesion], aviso: u64, abiertas: &HashSet<String>) {
        self.sistema.replace(Sistema::nuevo(proyecto, sesiones, aviso, abiertas));
        let mut momento = self.momento.borrow_mut();
        if self.proyecto.replace(proyecto.into()) != proyecto {
            if momento.tiempo > 0.0 && momento.mirada.entrada < 1.5 {
                momento.azimut += 1.1;
            }
            momento.desde = 0.0;
        }
        if !self.area.settings().is_gtk_enable_animations() {
            momento.asentar();
        }
        self.area.queue_render();
    }
}

/// Las cifras de los anillos, en el extremo derecho de cada uno, y la de cada planeta a su lado. La que pisaría a otra no
/// se pone.
fn pintar_rotulos(
    este: &gtk::Widget,
    foto: &gtk::Snapshot,
    alto: f32,
    sistema: &Sistema,
    momento: &Momento,
    camara: &Camara,
    caja: Caja,
) {
    let hacer = |texto: &str, negrita: bool| {
        let letra = este.create_pango_layout(Some(texto));
        let mut fuente = este.pango_context().font_description().unwrap_or_default();
        fuente.set_absolute_size(15.0 * pango::SCALE as f64);
        fuente.set_weight(if negrita { pango::Weight::Bold } else { pango::Weight::Normal });
        letra.set_font_description(Some(&fuente));
        letra
    };
    let poner = |letra: &pango::Layout, x: f32, y: f32, tono: &str| {
        foto.save();
        foto.translate(&graphene::Point::new(x.round(), (y - letra.pixel_size().1 as f32 / 2.0).round()));
        foto.append_layout(letra, &color(tono));
        foto.restore();
    };
    if sistema.aviso == 0 {
        return;
    }
    let (sa, ca) = momento.mirada.azimut.sin_cos();
    let mut marcas: Vec<(f32, f32)> = Vec::new();
    for n in 1..=sistema.umbrales as u64 {
        let radio = radio_de(n as f32 / sistema.umbrales);
        let (x, y, _) = camara.a_pantalla([ca * radio, 0.0, -sa * radio]);
        let letra = hacer(&en_miles(n * sistema.aviso), n == 1);
        let x = (x + 6.0).min(caja.x + caja.ancho - letra.pixel_size().0 as f32 - 2.0);
        let y = alto - y;
        if marcas.last().is_none_or(|(mx, my)| (mx - x).abs() >= 48.0 || (my - y).abs() >= 17.0) {
            poner(&letra, x, y, if n == 1 { ORO } else { TINTA_3 });
            marcas.push((x, y));
        }
    }
    for planeta in sistema.planetas.iter().filter(|p| p.escala(momento.desde) > 0.4 && !p.rotulo.is_empty()) {
        let (x, y, escala) = camara.a_pantalla(planeta.sitio(momento.tiempo));
        let y = alto - y;
        let ancho = match (planeta.abierta, planeta.con_anillos) {
            (true, true) => 3.9,
            (true, false) => 2.5,
            (false, true) => 2.2,
            (false, false) => 1.0,
        };
        let aparte = planeta.radio * escala * ancho + 7.0;
        let letra = hacer(&planeta.rotulo, planeta.abierta);
        let mide = letra.pixel_size().0 as f32;
        // A la derecha del planeta; a la izquierda, si por la derecha se sale del visor.
        let x = if x + aparte + mide <= caja.x + caja.ancho { x + aparte } else { x - aparte - mide };
        if marcas.iter().all(|(mx, my)| (mx - x).abs() >= 44.0 || (my - y).abs() >= 15.0) {
            poner(&letra, x, y, if planeta.abierta { VERDE } else { TINTA_2 });
        }
    }
}

#[cfg(test)]
mod pruebas {
    use super::*;

    #[test]
    fn cada_proyecto_tiene_el_tono_que_le_da_la_web() {
        // Sacados de `colorDeProyecto` de `managents/web/escena.js` con node.
        let web = [("Faro", FARO), ("Marea", MAREA), ("Ñandú", NANDU)];
        assert_eq!(web.map(|(nombre, _)| color_de_proyecto(nombre)), web.map(|(_, tono)| tono));
    }

    const DE_LA_WEB: [f32; 3] = [0.931_365_9, 0.348_347_54, 0.739_155_5];
    const FARO: &str = "#ffcc5e";
    const MAREA: &str = "#ffa648";
    const NANDU: &str = "#ffc24d";

    const QUIETA: Mirada = Mirada { azimut: AZIMUT, elevacion: ELEVACION, entrada: 1.0 };

    /// El visor de la web a 1440×900 y a 1920×1080, uno estrecho y uno bajo; con ventana y leyenda.
    const VISORES: [(f32, Caja, (f32, f32)); 4] = [
        (900.0, Caja { x: 377.0, y: 72.0, ancho: 608.0, alto: 412.0 }, (283.0, 325.0)),
        (1080.0, Caja { x: 377.0, y: 72.0, ancho: 1088.0, alto: 506.0 }, (283.0, 419.0)),
        (900.0, Caja { x: 20.0, y: 72.0, ancho: 420.0, alto: 412.0 }, (283.0, 325.0)),
        (620.0, Caja { x: 377.0, y: 72.0, ancho: 500.0, alto: 260.0 }, (283.0, 173.0)),
    ];

    #[test]
    fn el_sistema_cabe_en_el_visor_y_no_pasa_por_detras_de_la_leyenda() {
        for (alto, visor, leyenda) in VISORES {
            let camara = Camara::nueva(alto, visor, Some(leyenda), QUIETA);
            let (x, y, _) = camara.a_pantalla([0.0; 3]);
            assert!((x - camara.centro.0).abs() < 0.01 && (y - camara.centro.1).abs() < 0.01);
            assert!((x - visor.x - visor.ancho / 2.0).abs() < 0.01, "el astro no está en el medio");
            for grado in 0..360 {
                let (s, c) = (grado as f32).to_radians().sin_cos();
                let (x, y, _) = camara.a_pantalla([c * R_MAX, 0.0, s * R_MAX]);
                let (x, y) = (x - visor.x, alto - y - visor.y);
                assert!((0.0..=visor.ancho).contains(&x) && (0.0..=visor.alto).contains(&y), "{visor:?}: {x},{y}");
                assert!(x > leyenda.0 || y < leyenda.1, "{visor:?}: {x},{y} cae en la leyenda");
            }
        }
    }

    #[test]
    fn el_azar_es_el_de_la_web() {
        // Los tres primeros de `azar(20261112)` de `managents/web/escena.js`, con node.
        let mut azar = Azar(20261112);
        let sale = [azar.sigue(), azar.sigue(), azar.sigue()];
        assert!(sale.iter().zip(DE_LA_WEB).all(|(a, b)| (a - b).abs() < 1e-6), "{sale:?}");
    }
}
