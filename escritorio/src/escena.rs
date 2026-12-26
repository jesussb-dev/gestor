//! La escena: el cielo a toda la ventana y, en el hueco del visor, el astro del proyecto con sus sesiones en órbita. La
//! pinta OpenGL en un `GtkGLArea` (`escena.glsl`); los rótulos van encima, como texto de GTK, puestos con la misma cámara.
//!
//!   distancia al centro = contexto · tamaño = coste · color = ligera o pesada · anillo dorado = umbral de aviso
//!
//! Semillas, colores, medidas y encuadre son los de `managents/web/escena.js`: el cielo y cada planeta salen iguales.

use std::cell::{Cell, RefCell};
use std::collections::{HashMap, HashSet};
use std::f32::consts::TAU;
use std::rc::{Rc, Weak};

use glow::HasContext;
use gtk::prelude::*;
use gtk::{glib, graphene, gsk, pango};

use crate::datos::Hilo;
use crate::idioma::{en_dolares, en_miles, t, t_con};
use crate::piezas::{color, con_alfa, con_movimiento, dar_cuerda, Lienzo, CORAL, ORO, TINTA, TINTA_2, TINTA_3, VERDE};
use crate::sesiones::Lista;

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
pub(crate) fn semilla(texto: &str) -> u32 {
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
    id: String,
    titulo: String,
    contexto: Option<u64>,
    coste: Option<f64>,
    /// Cuántas sesiones ha tenido: con `/clear` sigue siendo el mismo.
    sesiones: u32,
    pesada: bool,
    tonos: [[f32; 3]; 3],
    tipo: f32,
    semilla: f32,
    inclinacion: (f32, f32),
    vuelta: f32,
    con_anillos: bool,
    radio: f32,
    abierta: bool,
    rotulo: String,
    /// Dónde está su órbita y a dónde va, si ha cambiado su contexto.
    orbita: f32,
    orbita_final: f32,
    angulo: f32,
    giro: f32,
    /// Cuánto espera a salir, en segundos; cuánto ha salido y cuánto se realza, de 0 a 1.
    espera: f32,
    escala: f32,
    realce: f32,
    /// Cuánto se apaga, de 0 a 1, porque no es de las que se buscan.
    atenuado: f32,
    se_va: bool,
}

#[derive(Default)]
struct Sistema {
    proyecto: String,
    astro: [f32; 3],
    astro_final: [f32; 3],
    planetas: Vec<Planeta>,
    aviso: u64,
    /// Cuántos umbrales caben hasta el borde.
    umbrales: f32,
    /// El que está bajo el puntero, el de la fila de la lista que lo está y el elegido.
    sobre: Option<String>,
    resaltada: Option<String>,
    elegida: Option<String>,
    /// Los que se buscan; sin búsqueda, todos.
    visibles: Option<HashSet<String>>,
    /// El que lleva la fijación dorada: tras soltarlo, hasta que se apaga.
    fijada: Option<String>,
    desde_la_fijacion: f32,
    fuerza_de_la_fijacion: f32,
}

/// La fijación dorada del elegido, en píxeles de la ventana.
struct Fijacion {
    x: f32,
    y: f32,
    aro: f32,
    /// Lo que mide mientras se cierra sobre el planeta.
    abierto: f32,
    giro: f32,
    onda: f32,
    destello: f32,
}

fn radio_de(parte: f32) -> f32 {
    R_MIN + parte.min(1.0).sqrt() * (R_MAX - R_MIN)
}

/// Cuándo sale cada planeta: de uno en uno, pero todos en 0,6 s sean 5 o 50. Hasta que sale no se puede apuntar.
fn espera_de(orden: usize, cuantos: usize) -> f32 {
    0.35 + orden as f32 * (0.6 / cuantos as f32).min(0.07)
}

impl Sistema {
    fn nuevo(proyecto: &str, sesiones: &[Hilo], aviso: u64, abiertas: &HashSet<String>) -> Sistema {
        let maximo = sesiones.iter().filter_map(|s| s.contexto).fold(2 * aviso, u64::max) as f32;
        let cuantos = sesiones.len().min(PLANETAS);
        let planetas = sesiones.iter().take(PLANETAS).enumerate().map(|(orden, sesion)| {
            let suya = semilla(&sesion.id);
            let pesada = sesion.contexto.is_some_and(|n| n >= aviso);
            let paleta = match sesion.contexto {
                None => VACIA,
                Some(_) if pesada => PESADAS[suya as usize % 3],
                Some(_) => LIGERAS[suya as usize % 3],
            };
            let coste = sesion.coste.unwrap_or(0.0);
            let con_anillos = coste >= COSTE_CON_ANILLOS;
            let abierta = abiertas.contains(&sesion.id);
            let cifra = sesion.contexto.map(en_miles);
            let rotulo = if abierta { cifra.into_iter().chain([t("sesión abierta")]).collect() } else { Vec::from_iter(cifra) };
            let orbita = sesion.contexto.map_or(R_MIN - 1.0, |n| radio_de(n as f32 / maximo));
            Planeta {
                id: sesion.id.clone(),
                titulo: sesion.nombre(),
                contexto: sesion.contexto,
                coste: sesion.coste,
                sesiones: sesion.sesiones,
                pesada,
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
                radio: 0.34 + 0.6 * ((1.0 + coste).log10() / 601f64.log10()).min(1.0) as f32,
                abierta,
                rotulo: rotulo.join(" · "),
                orbita,
                orbita_final: orbita,
                angulo: (suya as f64 / 4294967296.0) as f32 * TAU,
                giro: 0.0,
                espera: espera_de(orden, cuantos),
                escala: 0.0,
                realce: 0.0,
                atenuado: 0.0,
                se_va: false,
            }
        });
        let astro = lineal(color_de_proyecto(proyecto));
        Sistema {
            proyecto: proyecto.into(),
            astro,
            astro_final: astro,
            planetas: planetas.collect(),
            aviso,
            umbrales: maximo / aviso.max(1) as f32,
            ..Sistema::default()
        }
    }

    /// Lo que enseñaba da paso a lo nuevo: las sesiones que siguen se quedan donde están y las demás se van.
    fn dar_paso(&mut self, mut nuevo: Sistema) {
        if self.proyecto == nuevo.proyecto {
            for planeta in &mut nuevo.planetas {
                if let Some(puesto) = self.planetas.iter().position(|suyo| suyo.id == planeta.id && !suyo.se_va) {
                    let antes = self.planetas.swap_remove(puesto);
                    (planeta.orbita, planeta.angulo, planeta.giro) = (antes.orbita, antes.angulo, antes.giro);
                    (planeta.espera, planeta.escala, planeta.realce) = (antes.espera, antes.escala, antes.realce);
                    planeta.atenuado = antes.atenuado;
                }
            }
            (nuevo.sobre, nuevo.resaltada) = (self.sobre.take(), self.resaltada.take());
            (nuevo.elegida, nuevo.fijada) = (self.elegida.take(), self.fijada.take());
            (nuevo.desde_la_fijacion, nuevo.fuerza_de_la_fijacion) = (self.desde_la_fijacion, self.fuerza_de_la_fijacion);
        }
        nuevo.visibles = self.visibles.take();
        if self.aviso > 0 {
            nuevo.astro = self.astro;
        }
        self.despedir();
        nuevo.planetas.append(&mut self.planetas);
        *self = nuevo;
    }

    /// Se ha elegido otro proyecto: el sistema de este se va ya, sin esperar a los datos del otro.
    fn despedir(&mut self) {
        self.proyecto.clear();
        self.planetas.iter_mut().for_each(|planeta| planeta.se_va = true);
        (self.sobre, self.resaltada, self.elegida, self.fijada) = (None, None, None, None);
    }

    fn seleccionar(&mut self, id: Option<String>) {
        if id.is_some() && id != self.elegida {
            self.fijada = id.clone();
            self.desde_la_fijacion = 0.0;
        }
        self.elegida = id;
    }

    /// El que lleva la ficha: el que se apunta, aquí o en la lista; si no, el elegido.
    fn destacado(&self) -> Option<&str> {
        self.sobre.as_deref().or(self.resaltada.as_deref()).or(self.elegida.as_deref())
    }

    fn pasar(&mut self, dt: f32) {
        let suave = |ritmo: f32| 1.0 - (-dt * ritmo).exp();
        self.astro = mezcla(self.astro, self.astro_final, suave(3.0));
        self.desde_la_fijacion += dt;
        let fuerza = if self.elegida.is_some() { 1.0 } else { 0.0 };
        self.fuerza_de_la_fijacion += (fuerza - self.fuerza_de_la_fijacion) * suave(12.0);
        let (foco, elegida) = (self.sobre.as_deref().or(self.resaltada.as_deref()), self.elegida.as_deref());
        for planeta in &mut self.planetas {
            planeta.espera -= dt;
            let sale = planeta.espera <= 0.0 && !planeta.se_va;
            planeta.escala += (if sale { 1.0 } else { 0.0 } - planeta.escala) * suave(if planeta.se_va { 12.0 } else { 6.0 });
            let suyo = Some(planeta.id.as_str());
            let realce = if !planeta.se_va && (suyo == foco || suyo == elegida) { 1.0 } else { 0.0 };
            planeta.realce += (realce - planeta.realce) * suave(12.0);
            let fuera = self.visibles.as_ref().is_some_and(|visibles| !visibles.contains(&planeta.id));
            planeta.atenuado += (if fuera { 1.0 } else { 0.0 } - planeta.atenuado) * suave(10.0);
            planeta.orbita += (planeta.orbita_final - planeta.orbita) * suave(4.0);
            // Los de dentro van más deprisa.
            planeta.angulo += dt * 0.07 * (R_MIN / planeta.orbita).powf(1.5);
            planeta.giro += dt * planeta.vuelta;
        }
        self.planetas.retain(|planeta| !planeta.se_va || planeta.escala > 0.02);
    }

    /// Sin movimiento, todo está ya en su sitio: ni giran ni la fijación late.
    fn asentar(&mut self) {
        self.planetas.retain(|planeta| !planeta.se_va);
        let quietos: Vec<(f32, f32)> = self.planetas.iter().map(|planeta| (planeta.angulo, planeta.giro)).collect();
        self.pasar(60.0);
        for (planeta, quieto) in self.planetas.iter_mut().zip(quietos) {
            (planeta.angulo, planeta.giro) = quieto;
        }
        self.desde_la_fijacion = 1.7; // ya cerrada, y entre dos ondas
    }

    fn umbral(&self) -> f32 {
        radio_de(1.0 / self.umbrales)
    }

    /// El planeta que cae en ese punto: con los pequeños se es generoso, y si hay varios, el más cercano.
    fn en(&self, camara: &Camara, x: f32, y: f32) -> Option<&Planeta> {
        let visibles = self.planetas.iter().filter(|planeta| planeta.se_ve());
        let cerca = visibles.filter_map(|planeta| {
            let (px, py, escala) = camara.a_pantalla(planeta.sitio());
            let lejos = (px - x).hypot(py - y);
            (lejos < (planeta.tamano() * escala * 1.5).max(16.0)).then_some((lejos, planeta))
        });
        cerca.min_by(|a, b| a.0.total_cmp(&b.0)).map(|(_, planeta)| planeta)
    }

    /// Llega de fuera, se pasa un poco y se cierra sobre el planeta; después late y suelta una onda de vez en cuando.
    fn fijacion(&self, camara: &Camara, tiempo: f32) -> Option<Fijacion> {
        let suyo = self.planetas.iter().find(|p| Some(&p.id) == self.fijada.as_ref() && !p.se_va && p.escala > 0.3)?;
        if self.fuerza_de_la_fijacion < 0.02 {
            return None;
        }
        let (x, y, escala) = camara.a_pantalla(suyo.sitio());
        let desde = self.desde_la_fijacion;
        let paso = (desde / 0.5).min(1.0) - 1.0;
        let cierre = 1.0 + 2.7 * paso.powi(3) + 1.7 * paso.powi(2);
        let aro =
            (suyo.tamano() * escala * if suyo.con_anillos { 2.6 } else { 1.5 } + 12.0).max(24.0) + 1.2 * (tiempo * 3.0).sin();
        Some(Fijacion {
            x,
            y,
            aro,
            abierto: aro * (1.0 + 1.8 * (1.0 - cierre)),
            giro: TAU / 8.0 + tiempo * 0.5 + 2.0 * (1.0 - cierre),
            onda: if desde < 0.4 { 0.0 } else { (((desde - 0.4) % 2.6) / 1.3).min(1.0) % 1.0 },
            destello: (-((desde - 0.42) / 0.2).powi(2)).exp(),
        })
    }
}

impl Sistema {
    /// Lo que ocupa la fijación del elegido, hasta su cerco de rayas. Sin latido, que movería la cámara.
    fn bulto(&self, camara: &Camara) -> Option<Bulto> {
        let suyo = self.planetas.iter().find(|p| Some(&p.id) == self.elegida.as_ref())?;
        let fijacion = self.fijacion(camara, 0.0).filter(|_| self.fijada == self.elegida)?;
        Some(Bulto { orbita: suyo.orbita, angulo: suyo.angulo, radio: fijacion.aro + 16.0 })
    }
}

impl Planeta {
    fn sitio(&self) -> [f32; 3] {
        [self.angulo.cos() * self.orbita, 0.0, self.angulo.sin() * self.orbita]
    }

    fn tamano(&self) -> f32 {
        self.radio * self.escala * (1.0 + 0.3 * self.realce)
    }

    fn se_ve(&self) -> bool {
        !self.se_va && self.escala > 0.4
    }
}

/// Lo que abulta la fijación del elegido, que es más que su planeta: por dónde anda y su radio en píxeles.
#[derive(Clone, Copy)]
struct Bulto {
    orbita: f32,
    angulo: f32,
    radio: f32,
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
pub(crate) struct Mirada {
    pub azimut: f32,
    pub elevacion: f32,
    /// A cuántas veces su distancia está aún la cámara: al entrar, se acerca.
    pub entrada: f32,
    /// Lo que se aleja y lo que sube el sistema, de más, por la fijación del elegido.
    pub aparte: (f32, f32),
}

/// La cámara de la web: el astro cae en el centro del visor, y sube lo justo para que la leyenda no tape las órbitas.
pub(crate) struct Camara {
    ojo: [f32; 3],
    pub frente: [f32; 3],
    derecha: [f32; 3],
    arriba: [f32; 3],
    foco: f32,
    /// Desde abajo a la izquierda, como en OpenGL.
    centro: (f32, f32),
}

const ALTO_DEL_ROTULO: f32 = 21.0;

impl Camara {
    /// Mira al origen desde esa distancia. `foco`, en píxeles, y `centro`, dónde cae el origen, desde abajo a la izquierda.
    pub fn alrededor(azimut: f32, elevacion: f32, distancia: f32, foco: f32, centro: (f32, f32)) -> Camara {
        let ((se, ce), (sa, ca)) = (elevacion.sin_cos(), azimut.sin_cos());
        let frente = [-ce * sa, -se, -ce * ca];
        let ojo = frente.map(|n| -n * distancia);
        Camara { ojo, frente, derecha: [ca, 0.0, -sa], arriba: [-se * sa, ce, -se * ca], foco, centro }
    }

    /// `leyenda`: su borde derecho y el de arriba, dentro del visor.
    fn nueva(alto: f32, visor: Caja, leyenda: Option<(f32, f32)>, mirada: Mirada) -> Camara {
        let (foco, (lejos, sube)) = Self::hueco(alto, visor, leyenda, mirada, None);
        let (lejos, sube) = (lejos + mirada.aparte.0, sube + mirada.aparte.1);
        let centro = (visor.x + visor.ancho / 2.0, alto - (visor.y + visor.alto / 2.0 - sube));
        Self::alrededor(mirada.azimut, mirada.elevacion, lejos * mirada.entrada, foco, centro)
    }

    /// Lo que se tiene que alejar y subir, de más, para que la leyenda no tape la fijación.
    fn aparte_por(alto: f32, visor: Caja, leyenda: Option<(f32, f32)>, mirada: Mirada, elegido: Bulto) -> (f32, f32) {
        let (_, (cerca, poco)) = Self::hueco(alto, visor, leyenda, mirada, None);
        let (_, (lejos, sube)) = Self::hueco(alto, visor, leyenda, mirada, Some(elegido));
        (lejos - cerca, sube - poco)
    }

    /// El foco, a qué distancia se ve entero el sistema y cuánto sube sobre el centro del visor.
    fn hueco(alto: f32, visor: Caja, leyenda: Option<(f32, f32)>, mirada: Mirada, elegido: Option<Bulto>) -> (f32, (f32, f32)) {
        let foco = alto / 2.0 / (CAMPO.to_radians() / 2.0).tan();
        let borde = R_MAX + 2.2;
        let de_alto = (borde * mirada.elevacion.sin() + 2.0) / (visor.alto / 2.0);
        let cerca = (foco * (borde / (visor.ancho / 2.0)).max(de_alto)).clamp(18.0, 150.0);
        (foco, leyenda.map_or((cerca, 0.0), |leyenda| Self::librar(foco, cerca, visor, leyenda, mirada, elegido)))
    }

    /// A qué distancia y cuánto más arriba, para que ni la órbita de fuera ni la fijación pasen por detrás de la leyenda.
    fn librar(foco: f32, cerca: f32, visor: Caja, leyenda: (f32, f32), mirada: Mirada, elegido: Option<Bulto>) -> (f32, f32) {
        let (derecha, techo, medio) = (leyenda.0 + 8.0, leyenda.1, visor.alto / 2.0);
        let (se, ce) = mirada.elevacion.sin_cos();
        let borde = R_MAX + 0.9; // la órbita y medio planeta
        let (alto, fondo) = (borde * se, borde * ce);
        // Lo que tiene que subir: se mira el cuarto de órbita de delante a la izquierda.
        let falta = |lejos: f32| {
            let sube = (0..=24).fold(0.0f32, |sube, i| {
                let (s, c) = (i as f32 / 24.0 * TAU / 4.0).sin_cos();
                let escala = foco / (lejos - fondo * c);
                if visor.ancho / 2.0 - borde * s * escala < derecha {
                    sube.max(medio + alto * c * escala + (ALTO_DEL_ROTULO - 6.0) - techo)
                } else {
                    sube
                }
            });
            // El elegido va aparte, donde esté en ese momento.
            elegido.map_or(sube, |Bulto { orbita, angulo, radio }| {
                let (s, c) = (angulo + mirada.azimut).sin_cos();
                let escala = foco / (lejos - orbita * s * ce);
                if visor.ancho / 2.0 + orbita * c * escala - radio < derecha {
                    sube.max(medio + orbita * s * se * escala + radio - techo)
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
    pub fn a_pantalla(&self, punto: [f32; 3]) -> (f32, f32, f32) {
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

/// Donde se pinta a menos resolución, para agrandarlo después al hueco.
struct Reducido {
    marco: glow::Framebuffer,
    textura: glow::Texture,
    tamano: (i32, i32),
}

struct Pintor {
    gl: glow::Context,
    reducido: RefCell<Option<Reducido>>,
    fondo: Programa,
    planeta: Programa,
    estela: Programa,
    polvo: Programa,
    estrella: Programa,
    fijacion: Programa,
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
                fijacion: hacer("fijacion.vert", "fijacion.frag")?,
                motas: puntos(&gl, &polvo_del_umbral(), [4, 1])?,
                estrellas: puntos(&gl, &cielo_de_estrellas(), [4, 4])?,
                nebulosa: pintar_nebulosa(&gl, &cabecera, vacio)?,
                vacio,
                reducido: RefCell::default(),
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

    /// Llama a `pintar` con un lienzo de ese tamaño y lleva lo que salga al de verdad, que mide `entero`.
    fn agrandar(&self, tamano: (i32, i32), entero: (i32, i32), pintar: impl FnOnce()) -> Result<(), String> {
        let gl = &self.gl;
        unsafe {
            let destino = gl.get_parameter_framebuffer(glow::DRAW_FRAMEBUFFER_BINDING);
            let mut reducido = self.reducido.borrow_mut();
            if reducido.as_ref().is_none_or(|suyo| suyo.tamano != tamano) {
                if let Some(viejo) = reducido.take() {
                    gl.delete_framebuffer(viejo.marco);
                    gl.delete_texture(viejo.textura);
                }
                let (marco, textura) = (gl.create_framebuffer()?, gl.create_texture()?);
                gl.bind_texture(glow::TEXTURE_2D, Some(textura));
                let (nada, clase) = (glow::PixelUnpackData::Slice(None), glow::UNSIGNED_BYTE);
                gl.tex_image_2d(glow::TEXTURE_2D, 0, glow::RGBA8 as i32, tamano.0, tamano.1, 0, glow::RGBA, clase, nada);
                gl.tex_parameter_i32(glow::TEXTURE_2D, glow::TEXTURE_MIN_FILTER, glow::LINEAR as i32);
                gl.bind_framebuffer(glow::FRAMEBUFFER, Some(marco));
                gl.framebuffer_texture_2d(glow::FRAMEBUFFER, glow::COLOR_ATTACHMENT0, glow::TEXTURE_2D, Some(textura), 0);
                *reducido = Some(Reducido { marco, textura, tamano });
            }
            let marco = reducido.as_ref().map(|suyo| suyo.marco);
            gl.bind_framebuffer(glow::FRAMEBUFFER, marco);
            pintar();
            gl.bind_framebuffer(glow::DRAW_FRAMEBUFFER, destino);
            let color = glow::COLOR_BUFFER_BIT;
            gl.blit_framebuffer(0, 0, tamano.0, tamano.1, 0, 0, entero.0, entero.1, color, glow::LINEAR);
            gl.bind_framebuffer(glow::FRAMEBUFFER, destino);
        }
        Ok(())
    }

    /// Sin `con_sistema`, solo el cielo.
    fn pintar(
        &self,
        sistema: &Sistema,
        con_sistema: bool,
        camara: Camara,
        tiempo: f32,
        (ancho, alto, escala): (i32, i32, f32),
        paneles: &[[i32; 4]],
    ) {
        let (gl, tamano) = (&self.gl, (ancho, alto));
        let fijacion = sistema.fijacion(&camara, tiempo).filter(|_| con_sistema);
        let camara = &camara.ampliada(escala);
        let cielo = giro_del_cielo(tiempo);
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
            // Al cambiar de proyecto están los que llegan y, detrás, los que se van: juntos pueden pasar del tope.
            let elegida = |planeta: &Planeta| Some(&planeta.id) == sistema.elegida.as_ref();
            let fuerza =
                |p: &Planeta| (0.12 + if elegida(p) { 0.75 } else { 0.4 } * p.realce) * p.escala * (1.0 - 0.7 * p.atenuado);
            let orbitas: Vec<f32> = sistema.planetas.iter().take(PLANETAS).flat_map(|p| [p.orbita, fuerza(p)]).collect();
            gl.uniform_1_i32(fondo.sitio("uCuantas").as_ref(), orbitas.len() as i32 / 2);
            if !orbitas.is_empty() {
                gl.uniform_2_f32_slice(fondo.sitio("uOrbitas[0]").as_ref(), &orbitas);
            }
            gl.draw_arrays(glow::TRIANGLES, 0, 3);

            gl.enable(glow::BLEND);
            // Del que está más lejos al que está más cerca. Cada uno quita de alfa lo que tapa.
            gl.blend_func_separate(glow::ONE, glow::ONE_MINUS_SRC_ALPHA, glow::ZERO, glow::ONE_MINUS_SRC_ALPHA);
            let mut planetas: Vec<&Planeta> = sistema.planetas.iter().filter(|p| con_sistema && p.escala > 0.01).collect();
            planetas.sort_by(|a, b| camara.a_pantalla(a.sitio()).2.total_cmp(&camara.a_pantalla(b.sitio()).2));
            let suyo = self.usar(&self.planeta, camara, tiempo, tamano);
            suyo.numeros("uAstro", &sistema.astro);
            for planeta in &planetas {
                let [x, y, z] = planeta.sitio();
                suyo.numeros("uSitio", &[x, y, z, planeta.tamano()]);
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
                suyo.numeros("uGiro", &[planeta.inclinacion.0, planeta.inclinacion.1, planeta.giro, anillos]);
                suyo.numeros("uAtenuado", &[planeta.atenuado]);
                suyo.numeros("uClase", &[planeta.tipo, planeta.semilla, abierta, planeta.realce]);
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
                let (arco, tamano) = ((7.0 / planeta.orbita).min(1.7), planeta.tamano());
                suya.numeros("uCinta", &[planeta.angulo, planeta.orbita, arco, tamano]);
                let fuerza = planeta.escala * (1.0 - 0.85 * planeta.atenuado) * (1.0 + 0.5 * planeta.realce);
                suya.numeros("uTrazo", &[planeta.semilla, (tamano / (arco * planeta.orbita)).min(0.5), fuerza, 0.0]);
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

            // La fijación del elegido, por delante de todo. Sus trazos van en píxeles de la ventana.
            if let Some(suya) = fijacion {
                gl.blend_func_separate(glow::ONE, glow::ONE_MINUS_SRC_ALPHA, glow::ZERO, glow::ONE);
                let puesta = self.usar(&self.fijacion, camara, tiempo, tamano);
                puesta.numeros("uMedio", &[suya.x * escala, suya.y * escala, escala]);
                puesta.numeros("uAro", &[suya.abierto, suya.giro, suya.onda, suya.destello]);
                puesta.numeros("uFuerza", &[sistema.fuerza_de_la_fijacion]);
                gl.bind_vertex_array(Some(self.vacio));
                gl.draw_arrays(glow::TRIANGLE_STRIP, 0, 4);
            }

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
    mirada: Mirada,
    azimut: f32,
    elevacion: f32,
    /// Al arrastrar: dónde estaban azimut y elevación al empezar, y si ya se ha movido lo bastante para no ser un clic.
    arrastre: Option<(f32, f32, bool)>,
    /// Dónde está el puntero dentro del visor, de -0,5 a 0,5: la cámara se asoma un poco hacia él.
    puntero: Option<(f32, f32)>,
}

impl Momento {
    fn pasar(&mut self, dt: f32) {
        let suave = |ritmo: f32| 1.0 - (-dt * ritmo).exp();
        self.tiempo += dt;
        if self.arrastre.is_none() {
            self.azimut += dt * 0.018;
        }
        let (dx, dy) = self.puntero.filter(|_| self.arrastre.is_none()).unwrap_or_default();
        self.mirada.azimut += (self.azimut - 0.12 * dx - self.mirada.azimut) * suave(4.0);
        self.mirada.elevacion += (self.elevacion + 0.08 * dy - self.mirada.elevacion) * suave(4.0);
        self.mirada.entrada += (1.0 - self.mirada.entrada) * suave(1.5);
    }

    /// Sin movimiento, todo está ya en su sitio.
    fn asentar(&mut self) {
        self.mirada = Mirada { azimut: self.azimut, elevacion: self.elevacion, entrada: 1.0, aparte: self.mirada.aparte };
    }
}

/// Con cuántos píxeles se pinta la escena, según lo que aguante el equipo.
struct Calidad {
    /// Parte de los píxeles de la pantalla, por lado.
    parte: f32,
    /// La mejor en esta pantalla.
    tope: f32,
    cuadros: i32,
    tiempo: f32,
    /// Medidas malas seguidas: con una no basta, que puede ser otro programa.
    malas: u32,
}

impl Calidad {
    const MINIMA: f32 = 0.5;
    const POR_MEDIDA: i32 = 40;
    /// Los primeros cuadros no cuentan: la ventana aún se está poniendo.
    const DE_ESPERA: i32 = 30;

    /// En una pantalla de mucha densidad no se pasa de una vez y media: es un fondo, y son muchos píxeles.
    fn nueva(escala: i32) -> Calidad {
        let tope = (1.5 / escala as f32).min(1.0);
        Calidad { parte: tope, tope, cuadros: -Self::DE_ESPERA, tiempo: 0.0, malas: 0 }
    }

    /// Vuelve a verse: se prueba un paso más arriba, por si lo que la frenaba ya no está.
    fn volver(&mut self) {
        let parte = (self.parte / 0.75).min(self.tope);
        *self = Calidad { parte, tope: self.tope, cuadros: -Self::DE_ESPERA, tiempo: 0.0, malas: 0 };
    }

    /// Ha pasado un cuadro de la pantalla, que si nada lo retrasa dura `lo_suyo`. Se pinta uno de cada dos, así que con que
    /// la gráfica se coma otro ya duran, de media, la mitad más. Dice si ha bajado.
    fn pasar(&mut self, segundos: f32, lo_suyo: f32) -> bool {
        // Un parón suelto (el equipo suspendido, la ventana que vuelve) no dice nada de la gráfica.
        if segundos <= 0.0 || segundos > 0.6 {
            return false;
        }
        self.cuadros += 1;
        if self.cuadros <= 0 {
            return false;
        }
        self.tiempo += segundos;
        if self.cuadros < Self::POR_MEDIDA {
            return false;
        }
        let de_media = self.tiempo / self.cuadros as f32;
        (self.cuadros, self.tiempo) = (0, 0.0);
        // En las pantallas rápidas basta con pintar unas 28 veces por segundo, como la web.
        self.malas = if de_media > (lo_suyo * 1.4).max(0.018) { self.malas + 1 } else { 0 };
        let baja = self.malas >= 2 && self.parte > Self::MINIMA;
        if baja {
            self.parte = (self.parte * 0.75).max(Self::MINIMA);
            self.malas = 0;
        }
        baja
    }
}

/// El hueco del sistema en la ventana, desde dónde se mira y, dentro del hueco, la esquina de la leyenda.
struct Encuadre {
    camara: Camara,
    caja: Caja,
    leyenda: Option<(f32, f32)>,
}

pub struct Escena {
    pub nodo: gtk::Overlay,
    sistema: Rc<RefCell<Sistema>>,
    momento: Rc<RefCell<Momento>>,
    area: gtk::GLArea,
    rotulos: Lienzo,
    /// La lista de sesiones: lo que se apunta o se elige aquí se marca allí, y al revés.
    lista: Rc<RefCell<Weak<Lista>>>,
    asentar: Rc<dyn Fn()>,
}

thread_local! {
    /// Se ha intentado y este equipo no puede.
    pub static SIN_GRAFICA: Cell<bool> = const { Cell::new(false) };
}

impl Escena {
    /// `visor`: el hueco de la ventana en el que se centra el sistema y con el que se gira. `leyenda`, lo que no debe tapar.
    /// `paneles`: lo que va encima del cielo y no debe llevar estrellas detrás de la letra.
    /// `al_fallar`: no hay OpenGL, y sin él no hay escena.
    pub fn nueva(visor: &gtk::Widget, leyenda: &gtk::Widget, paneles: &[gtk::Widget], al_fallar: impl Fn() + 'static) -> Escena {
        let area = gtk::GLArea::builder().hexpand(true).vexpand(true).build();
        let sistema: Rc<RefCell<Sistema>> = Rc::default();
        let quieta = Mirada { azimut: AZIMUT, elevacion: ELEVACION, entrada: 2.4, aparte: (0.0, 0.0) };
        let momento =
            Momento { tiempo: 0.0, mirada: quieta, azimut: AZIMUT, elevacion: ELEVACION, arrastre: None, puntero: None };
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
                    SIN_GRAFICA.set(true);
                    al_fallar();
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
            Encuadre { camara: Camara::nueva(alto, caja, tapa, suyo.borrow().mirada), caja, leyenda: tapa }
        });

        let calidad: Rc<RefCell<Option<Calidad>>> = Rc::default();
        let (suyo, suya, ahora, encuadre) = (pintor, sistema.clone(), momento.clone(), camara.clone());
        let con_cuantos = calidad.clone();
        let paneles: Vec<_> = paneles.iter().map(|panel| panel.downgrade()).collect();
        let suyo_es = visor.downgrade();
        let se_ve = move || suyo_es.upgrade().is_some_and(|visor| visor.is_mapped());
        let se_ve_el_rotulo = se_ve.clone();
        area.connect_render(move |area, _| {
            if let Some(pintor) = suyo.borrow().as_ref() {
                let escala = area.scale_factor();
                let (camara, sistema, tiempo) = (encuadre(area.upcast_ref()).camara, suya.borrow(), ahora.borrow().tiempo);
                let parte = con_cuantos.borrow_mut().get_or_insert_with(|| Calidad::nueva(escala)).parte;
                let entero = (area.width() * escala, area.height() * escala);
                let escala = escala as f32 * parte;
                let tamano = [area.width(), area.height()].map(|lado| (lado as f32 * escala).round() as i32);
                let tamano = (tamano[0], tamano[1]);
                let paneles = paneles.iter().filter_map(|panel| panel.upgrade().filter(|panel| panel.is_mapped()));
                let paneles: Vec<_> = paneles
                    .filter_map(|panel| panel.compute_bounds(area))
                    .map(|c| {
                        // GTK cuenta desde arriba y OpenGL desde abajo.
                        let abajo = area.height() as f32 - c.y() - c.height();
                        [c.x(), abajo, c.width(), c.height()].map(|lado| (lado.floor() * escala).round() as i32)
                    })
                    .collect();
                let pintar = || pintor.pintar(&sistema, se_ve(), camara, tiempo, (tamano.0, tamano.1, escala), &paneles);
                if tamano == entero {
                    pintar();
                } else if let Err(error) = pintor.agrandar(tamano, entero, pintar) {
                    eprintln!("managents-escritorio: la escena no se puede pintar a menos resolución: {error}");
                }
            }
            glib::Propagation::Stop
        });

        let (suya, ahora, encuadre) = (sistema.clone(), momento.clone(), camara.clone());
        let rotulos = Lienzo::nuevo(0, 0, move |este, foto, _, alto| {
            if !se_ve_el_rotulo() {
                return;
            }
            pintar_rotulos(este, foto, alto, &suya.borrow(), &ahora.borrow(), &encuadre(este));
        });
        rotulos.set_hexpand(true);
        rotulos.set_vexpand(true);
        nodo.add_overlay(&rotulos);

        // Lo que falta, de más, para que la leyenda no tape la fijación del elegido.
        let (este, suya, ahora, encuadre) = (area.downgrade(), sistema.clone(), momento.clone(), camara.clone());
        let aparte = move || {
            let Some(este) = este.upgrade() else { return (0.0, 0.0) };
            let Encuadre { camara, caja, leyenda } = encuadre(este.upcast_ref());
            let (alto, mirada) = (este.height() as f32, ahora.borrow().mirada);
            let bulto = suya.borrow().bulto(&camara);
            bulto.map_or((0.0, 0.0), |bulto| Camara::aparte_por(alto, caja, leyenda, mirada, bulto))
        };
        // Sin movimiento no corre el reloj: todo está ya en su sitio.
        let (suya, ahora, meta) = (sistema.clone(), momento.clone(), aparte.clone());
        let asentar: Rc<dyn Fn()> = Rc::new(move || {
            ahora.borrow_mut().asentar();
            suya.borrow_mut().asentar();
            // Al alejarse, la fijación se ve algo menor: con dos vueltas basta.
            for _ in 0..2 {
                let meta = meta();
                ahora.borrow_mut().mirada.aparte = meta;
            }
        });

        // Un cuadro de cada dos de la pantalla: es un fondo que se mueve despacio.
        let (este, encima, suya, ahora, quieta) =
            (area.downgrade(), rotulos.clone(), sistema.clone(), momento.clone(), asentar.clone());
        let toca = Cell::new(false);
        dar_cuerda(&area, move |paso| {
            let Some(este) = este.upgrade() else { return };
            let Some(paso) = paso else {
                quieta();
                este.queue_render();
                return encima.queue_draw();
            };
            if paso == 0.0 {
                calidad.borrow_mut().iter_mut().for_each(Calidad::volver);
            }
            let lo_suyo = este.frame_clock().map_or(0, |reloj| reloj.refresh_info(reloj.frame_time()).0) as f32 / 1e6;
            if calidad.borrow_mut().as_mut().is_some_and(|calidad| calidad.pasar(paso, lo_suyo)) {
                let parte = calidad.borrow().as_ref().map_or(1.0, |calidad| calidad.parte);
                eprintln!("managents-escritorio: la gráfica no llega; la escena baja al {:.0} % de los píxeles", parte * 100.0);
            }
            let paso = paso.min(0.1);
            let meta = aparte();
            {
                let mut ahora = ahora.borrow_mut();
                ahora.pasar(paso);
                let suave = 1.0 - (-paso * 5.0).exp();
                let (lejos, sube) = ahora.mirada.aparte;
                ahora.mirada.aparte = (lejos + (meta.0 - lejos) * suave, sube + (meta.1 - sube) * suave);
            }
            suya.borrow_mut().pasar(paso);
            if toca.replace(!toca.get()) {
                este.queue_render();
                encima.queue_draw();
            }
        });

        let escena = Escena { nodo, sistema, momento, area, rotulos, lista: Rc::default(), asentar };
        escena.dejar_girar_y_apuntar(visor, camara);
        escena
    }

    /// Pide otro cuadro. Con «reducir movimiento» no corre el reloj: lo que cambia se ve porque se pide aquí.
    fn repintar(&self) {
        repintar(&self.area, &self.rotulos, &self.asentar);
    }

    /// Arrastrar gira; con doble clic, la vista vuelve a su sitio. Apuntar a un planeta enseña su ficha y pulsarlo lo elige.
    fn dejar_girar_y_apuntar(&self, visor: &gtk::Widget, encuadre: Rc<impl Fn(&gtk::Widget) -> Encuadre + 'static>) {
        visor.set_cursor_from_name(Some("grab"));
        let (area, rotulos, asentar) = (self.area.clone(), self.rotulos.clone(), self.asentar.clone());
        let pedir = move || repintar(&area, &rotulos, &asentar);
        // El planeta que hay en un punto del visor.
        let (area, sistema) = (self.area.clone(), self.sistema.clone());
        let en = move |x: f64, y: f64| {
            let Encuadre { camara, caja, .. } = encuadre(area.upcast_ref());
            let y = area.height() as f32 - caja.y - y as f32;
            sistema.borrow().en(&camara, caja.x + x as f32, y).map(|planeta| planeta.id.clone())
        };

        let apuntar = gtk::EventControllerMotion::new();
        let (momento, sistema, lista, suyo, repinta) =
            (self.momento.clone(), self.sistema.clone(), self.lista.clone(), visor.downgrade(), pedir.clone());
        let sobrevolar = Rc::new(move |id: Option<String>| {
            if sistema.borrow().sobre == id {
                return;
            }
            sistema.borrow_mut().sobre = id.clone();
            if let Some(visor) = suyo.upgrade() {
                visor.set_cursor_from_name(Some(if id.is_some() { "pointer" } else { "grab" }));
            }
            let lista = lista.borrow().upgrade();
            if let Some(lista) = lista {
                lista.sobrevolar(id.as_deref());
            }
            repinta();
        });
        let (suyo, encima, mirar) = (visor.downgrade(), sobrevolar.clone(), en.clone());
        apuntar.connect_motion(move |_, x, y| {
            if let Some(visor) = suyo.upgrade() {
                let parte = |lugar: f64, lado: i32| (lugar / lado.max(1) as f64 - 0.5) as f32;
                momento.borrow_mut().puntero = Some((parte(x, visor.width()), parte(y, visor.height())));
            }
            if momento.borrow().arrastre.is_none() {
                encima(mirar(x, y));
            }
        });
        let momento = self.momento.clone();
        apuntar.connect_leave(move |_| {
            momento.borrow_mut().puntero = None;
            sobrevolar(None);
        });
        visor.add_controller(apuntar);

        let girar = gtk::GestureDrag::new();
        let momento = self.momento.clone();
        girar.connect_drag_begin(move |_, _, _| {
            let mut momento = momento.borrow_mut();
            momento.arrastre = Some((momento.azimut, momento.elevacion, false));
        });
        let (momento, suyo, repinta) = (self.momento.clone(), visor.downgrade(), pedir.clone());
        girar.connect_drag_update(move |_, dx, dy| {
            {
                let mut momento = momento.borrow_mut();
                let Some((azimut, elevacion, movido)) = momento.arrastre else { return };
                if !movido && dx.abs() + dy.abs() > 4.0 {
                    momento.arrastre = Some((azimut, elevacion, true));
                    if let Some(visor) = suyo.upgrade() {
                        visor.set_cursor_from_name(Some("grabbing"));
                    }
                }
                momento.azimut = azimut - dx as f32 * 0.006;
                momento.elevacion = (elevacion + dy as f32 * 0.005).clamp(0.16, 1.35);
            }
            repinta();
        });
        let (momento, sistema, lista, suyo) = (self.momento.clone(), self.sistema.clone(), self.lista.clone(), visor.downgrade());
        girar.connect_drag_end(move |girar, _, _| {
            let arrastre = momento.borrow_mut().arrastre.take();
            if let Some(visor) = suyo.upgrade() {
                visor.set_cursor_from_name(Some(if sistema.borrow().sobre.is_some() { "pointer" } else { "grab" }));
            }
            let (Some((_, _, false)), Some((x, y))) = (arrastre, girar.start_point()) else { return };
            let lista = lista.borrow().upgrade();
            if let Some(lista) = lista {
                lista.elegir(en(x, y), true);
            }
        });
        visor.add_controller(girar);

        let recolocar = gtk::GestureClick::new();
        let momento = self.momento.clone();
        recolocar.connect_pressed(move |_, veces, _, _| {
            if veces == 2 {
                {
                    let mut momento = momento.borrow_mut();
                    momento.azimut = (momento.azimut / TAU).round() * TAU + AZIMUT;
                    momento.elevacion = ELEVACION;
                }
                pedir();
            }
        });
        visor.add_controller(recolocar);
    }

    pub fn unir(&self, lista: &Rc<Lista>) {
        self.lista.replace(Rc::downgrade(lista));
    }

    pub fn poner(&self, proyecto: &str, sesiones: &[Hilo], aviso: u64, abiertas: &HashSet<String>) {
        let mut momento = self.momento.borrow_mut();
        if self.sistema.borrow().proyecto != proyecto && momento.tiempo > 0.0 && momento.mirada.entrada < 1.5 {
            momento.azimut += 1.1;
        }
        drop(momento);
        self.sistema.borrow_mut().dar_paso(Sistema::nuevo(proyecto, sesiones, aviso, abiertas));
        self.repintar();
    }

    /// Se ha elegido ese proyecto: si el que se ve es otro, se va ya, sin esperar a los datos.
    pub fn esperar_a(&self, proyecto: &str) {
        if self.sistema.borrow().proyecto != proyecto {
            self.sistema.borrow_mut().despedir();
            self.repintar();
        }
    }

    /// El de la fila de la lista que está bajo el puntero.
    pub fn resaltar(&self, id: Option<&str>) {
        self.sistema.borrow_mut().resaltada = id.map(Into::into);
        self.repintar();
    }

    /// Los demás se apagan. Sin nada, se ven todos.
    pub fn filtrar(&self, planetas: Option<HashSet<String>>) {
        self.sistema.borrow_mut().visibles = planetas;
        self.repintar();
    }

    pub fn seleccionar(&self, id: Option<&str>) {
        self.sistema.borrow_mut().seleccionar(id.map(Into::into));
        self.repintar();
    }
}

fn repintar(area: &gtk::GLArea, rotulos: &Lienzo, asentar: &Rc<dyn Fn()>) {
    if !con_movimiento(area) {
        asentar();
    }
    area.queue_render();
    rotulos.queue_draw();
}

/// Dónde va la ficha de un planeta, dentro del visor: a su derecha, a su izquierda, debajo o encima. El primer sitio donde
/// quepa entera sin pisar la leyenda; si no lo hay, el primero donde quepa.
fn sitio_de_la_ficha(
    (px, py): (f32, f32),
    aparte: f32,
    (ancho, alto): (f32, f32),
    visor: (f32, f32),
    leyenda: Option<(f32, f32)>,
) -> (f32, f32) {
    // Al lado se puede correr en vertical, y arriba o abajo, en horizontal.
    let dentro = |lugar: f32, mide: f32, tope: f32| lugar.min(tope - mide - 4.0).max(4.0);
    let (y, x) = (dentro(py - 26.0, alto, visor.1), dentro(px - ancho / 2.0, ancho, visor.0));
    let sitios = [(px + aparte, y), (px - aparte - ancho, y), (x, py + aparte), (x, py - aparte - alto)];
    let cabe = |(x, y): &(f32, f32)| *x >= 4.0 && *y >= 4.0 && x + ancho <= visor.0 - 4.0 && y + alto <= visor.1 - 4.0;
    let pisa = |(x, y): &(f32, f32)| leyenda.is_some_and(|(derecha, arriba)| *x < derecha && y + alto > arriba);
    let mut caben = sitios.iter().filter(|sitio| cabe(sitio));
    let libre = caben.clone().find(|sitio| !pisa(sitio)).or(caben.next()).copied();
    libre.unwrap_or((dentro(sitios[0].0, ancho, visor.0), y))
}

/// Las cifras de los anillos, en el extremo derecho de cada uno, y la de cada planeta a su lado. La que pisaría a otra no
/// se pone. El que se apunta o se elige lleva, en vez de su cifra, su ficha.
fn pintar_rotulos(
    este: &gtk::Widget,
    foto: &gtk::Snapshot,
    alto: f32,
    sistema: &Sistema,
    momento: &Momento,
    encuadre: &Encuadre,
) {
    let Encuadre { camara, caja, leyenda } = encuadre;
    let escribir = |texto: &str, negrita: bool, lado: f64| {
        let letra = este.create_pango_layout(Some(texto));
        let mut fuente = este.pango_context().font_description().unwrap_or_default();
        fuente.set_absolute_size(lado * pango::SCALE as f64);
        fuente.set_weight(if negrita { pango::Weight::Bold } else { pango::Weight::Normal });
        letra.set_font_description(Some(&fuente));
        letra
    };
    let hacer = |texto: &str, negrita: bool| escribir(texto, negrita, 15.0);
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
    let (destacado, elegida) = (sistema.destacado(), sistema.elegida.as_deref());
    let con_cifra = |p: &&Planeta| {
        let suyo = Some(p.id.as_str());
        p.se_ve() && !p.rotulo.is_empty() && suyo != destacado && suyo != elegida
    };
    for planeta in sistema.planetas.iter().filter(con_cifra) {
        let (x, y, escala) = camara.a_pantalla(planeta.sitio());
        let y = alto - y;
        let ancho = match (planeta.abierta, planeta.con_anillos) {
            (true, true) => 3.9,
            (true, false) => 2.5,
            (false, true) => 2.2,
            (false, false) => 1.0,
        };
        let aparte = planeta.tamano() * escala * ancho + 7.0;
        let letra = hacer(&planeta.rotulo, planeta.abierta);
        let mide = letra.pixel_size().0 as f32;
        // A la derecha del planeta; a la izquierda, si por la derecha se sale del visor.
        let x = if x + aparte + mide <= caja.x + caja.ancho { x + aparte } else { x - aparte - mide };
        if marcas.iter().all(|(mx, my)| (mx - x).abs() >= 44.0 || (my - y).abs() >= 15.0) {
            poner(&letra, x, y, if planeta.abierta { VERDE } else { TINTA_2 });
        }
    }

    let Some(planeta) = sistema.planetas.iter().find(|p| p.se_ve() && Some(p.id.as_str()) == destacado) else { return };
    let dice = match planeta.contexto.map(en_miles) {
        None => t("Sin turnos"),
        Some(tokens) if planeta.pesada => t_con("{tokens} de contexto, pasa del umbral", &[("tokens", &tokens)]),
        Some(tokens) => t_con("{tokens} de contexto", &[("tokens", &tokens)]),
    };
    let cuantas = (planeta.sesiones > 1).then(|| t_con("{n} sesiones con /clear", &[("n", &planeta.sesiones.to_string())]));
    let coste = planeta.coste.map(en_dolares).into_iter().chain(cuantas).collect::<Vec<_>>().join(" · ");
    let lineas = [
        (escribir(&planeta.titulo, true, 17.3), TINTA),
        (hacer(&dice, false), if planeta.pesada { CORAL } else { VERDE }),
        (hacer(&coste, false), TINTA_3),
    ];
    let lineas = if coste.is_empty() { &lineas[..2] } else { &lineas[..] };
    let (margen, arriba, abajo) = (13.0, 7.0, 8.0);
    let tope = (336.0f32).min(caja.ancho - 8.0) - 2.0 * margen;
    for (letra, _) in lineas {
        if letra.pixel_size().0 as f32 > tope {
            letra.set_width(tope as i32 * pango::SCALE);
            letra.set_ellipsize(pango::EllipsizeMode::End);
        }
    }
    let mide = |(letra, _): &(pango::Layout, &str)| letra.pixel_size();
    let ancho = lineas.iter().map(|linea| mide(linea).0).max().unwrap_or(0) as f32 + 2.0 * margen;
    let largo = lineas.iter().map(|linea| mide(linea).1).sum::<i32>() as f32 + arriba + abajo;
    let (x, y, escala) = camara.a_pantalla(planeta.sitio());
    let fijada = sistema.fijacion(camara, momento.tiempo).filter(|_| Some(&planeta.id) == sistema.fijada.as_ref());
    let aparte = fijada.map_or(planeta.tamano() * escala * if planeta.con_anillos { 2.3 } else { 1.0 } + 14.0, |f| f.aro + 22.0);
    let dentro = (x - caja.x, alto - y - caja.y);
    let (x, y) = sitio_de_la_ficha(dentro, aparte, (ancho, largo), (caja.ancho, caja.alto), *leyenda);
    let (x, y) = ((caja.x + x).round(), (caja.y + y).round());
    let forma = gsk::RoundedRect::from_rect(graphene::Rect::new(x, y, ancho, largo), 12.0);
    foto.append_outset_shadow(&forma, &color("rgba(0,0,0,0.6)"), 0.0, 10.0, -8.0, 26.0);
    foto.push_rounded_clip(&forma);
    foto.append_color(&color("rgba(4,7,22,0.9)"), forma.bounds());
    foto.pop();
    foto.append_border(&forma, &[1.0; 4], &[con_alfa(&color("#a8b8ff"), 0.32); 4]);
    let mut y = y + arriba;
    for (letra, tono) in lineas {
        let suyo = letra.pixel_size().1 as f32;
        poner(letra, x + margen, y + suyo / 2.0, tono);
        y += suyo;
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

    const QUIETA: Mirada = Mirada { azimut: AZIMUT, elevacion: ELEVACION, entrada: 1.0, aparte: (0.0, 0.0) };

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
    fn la_camara_libra_la_leyenda_con_la_fijacion_del_elegido() {
        let mut tapaban = 0;
        for (alto, visor, leyenda) in VISORES {
            for grado in (0..360).step_by(3) {
                for orbita in [R_MIN, 9.0, R_MAX] {
                    let bulto = Bulto { orbita, angulo: (grado as f32).to_radians(), radio: 48.0 };
                    let pisa = |mirada: Mirada| {
                        let camara = Camara::nueva(alto, visor, Some(leyenda), mirada);
                        let (s, c) = bulto.angulo.sin_cos();
                        let (x, y, _) = camara.a_pantalla([c * orbita, 0.0, s * orbita]);
                        x - visor.x - bulto.radio < leyenda.0 && alto - y - visor.y + bulto.radio > leyenda.1 + 0.5
                    };
                    tapaban += u32::from(pisa(QUIETA));
                    let aparte = Camara::aparte_por(alto, visor, Some(leyenda), QUIETA, bulto);
                    assert!(!pisa(Mirada { aparte, ..QUIETA }), "{visor:?}, órbita {orbita} a {grado}°: {aparte:?}");
                }
            }
        }
        for (alto, visor, leyenda) in VISORES {
            let al_fondo = Bulto { orbita: 9.0, angulo: -TAU / 4.0 - AZIMUT, radio: 48.0 };
            assert_eq!(Camara::aparte_por(alto, visor, Some(leyenda), QUIETA, al_fondo), (0.0, 0.0), "se mueve sin motivo");
        }
        assert!(tapaban > 20, "en ningún caso la tapaba: la prueba no distingue ({tapaban})");
    }

    #[test]
    fn baja_de_resolucion_solo_si_el_equipo_no_llega() {
        // Lo que dura de media un cuadro de pantalla, lo suyo, y dónde acaba la calidad tras 400.
        let tras = |segundos: f32, lo_suyo: f32| {
            let mut calidad = Calidad::nueva(1);
            (0..400).for_each(|_| _ = calidad.pasar(segundos, lo_suyo));
            calidad.parte
        };
        let (a_60, a_144) = (1.0 / 60.0, 1.0 / 144.0);
        assert_eq!(tras(a_60, a_60), 1.0);
        assert_eq!(tras(a_60 * 1.25, a_60), 1.0, "por perder uno de cada cuatro, no");
        assert_eq!(tras(a_60 * 1.5, a_60), 0.5, "uno de cada dos tarda el doble");
        assert_eq!(tras(a_144 * 1.5, a_144), 1.0, "en una pantalla rápida aún sobra");
        assert_eq!(tras(1.0 / 40.0, a_144), 0.5);
        assert_eq!(tras(1.0 / 24.0, 1.0 / 24.0), 1.0, "la pantalla es así de lenta");
        assert_eq!(tras(1.0, a_60), 1.0, "la ventana no se ve: no dice nada");
        // De golpe no: una medida, un paso. Y los primeros cuadros no cuentan.
        let mut calidad = Calidad::nueva(1);
        assert!((0..109).all(|_| !calidad.pasar(0.05, a_60)));
        assert!(calidad.pasar(0.05, a_60));
        assert_eq!(calidad.parte, 0.75);
        // Una medida mala entre buenas no cuenta. Al volver a verse, sube un paso, y no pasa de su tope.
        for segundos in [a_60, 0.05, a_60, 0.05] {
            assert!((0..40).all(|_| !calidad.pasar(segundos, a_60)));
        }
        calidad.volver();
        assert_eq!(calidad.parte, 1.0);
        calidad.volver();
        assert_eq!(calidad.parte, 1.0);
        assert_eq!(Calidad::nueva(2).parte, 0.75, "en una pantalla densa, vez y media");
    }

    fn hilos(cuales: &str, cuantas: u64) -> Vec<Hilo> {
        let una = |i| Hilo {
            id: format!("{cuales}-{i}"),
            sesion: format!("{cuales}-{i}"),
            titulo: format!("{cuales} {i}"),
            contexto: Some(20_000 + 5_000 * i),
            coste: Some(1.0),
            sesiones: 1,
        };
        (0..cuantas).map(una).collect()
    }

    fn sistema(proyecto: &str, cuantas: u64) -> Sistema {
        Sistema::nuevo(proyecto, &hilos(proyecto, cuantas), 150_000, &HashSet::new())
    }

    fn correr(sistema: &mut Sistema, segundos: f32) {
        (0..(segundos * 60.0) as u32).for_each(|_| sistema.pasar(1.0 / 60.0));
    }

    fn a_la_vista(sistema: &Sistema) -> usize {
        sistema.planetas.iter().filter(|planeta| planeta.se_ve()).count()
    }

    #[test]
    fn salen_todos_igual_de_pronto_sean_pocos_o_muchos() {
        for cuantas in [1, 9, 53] {
            let mut suyo = sistema("Faro", cuantas);
            correr(&mut suyo, 1.2);
            assert_eq!(a_la_vista(&suyo), cuantas as usize);
        }
    }

    #[test]
    fn al_cambiar_de_proyecto_no_se_mezclan_los_planetas() {
        // Al elegirlo se despide el de antes; volviendo de una sesión de otro proyecto, no ha dado tiempo.
        for despedido in [true, false] {
            let mut suyo = sistema("Faro", 53);
            correr(&mut suyo, 3.0);
            if despedido {
                suyo.despedir();
                assert_eq!(a_la_vista(&suyo), 0, "los de antes aún se pueden apuntar");
            }
            suyo.dar_paso(sistema("Marea", 9));
            for _ in 0..180 {
                suyo.pasar(1.0 / 60.0);
                let mayor = |de| suyo.planetas.iter().filter(|p| p.id.starts_with(de)).map(|p| p.escala).fold(0.0, f32::max);
                let (antes, ahora) = (mayor("Faro"), mayor("Marea"));
                assert!(antes < 0.03 || ahora < 0.03, "se ven a la vez: {antes} y {ahora}");
            }
            assert_eq!((suyo.planetas.len(), a_la_vista(&suyo)), (9, 9));
        }
    }

    #[test]
    fn al_refrescar_cada_planeta_sigue_donde_estaba_y_el_elegido_tambien() {
        let mut suyo = sistema("Faro", 5);
        correr(&mut suyo, 3.0);
        suyo.seleccionar(Some("Faro-2".into()));
        let antes: Vec<[f32; 3]> = suyo.planetas.iter().map(Planeta::sitio).collect();
        suyo.dar_paso(sistema("Faro", 6));
        assert_eq!(suyo.planetas[..5].iter().map(Planeta::sitio).collect::<Vec<_>>(), antes);
        assert_eq!((a_la_vista(&suyo), suyo.destacado()), (5, Some("Faro-2")), "la nueva sale después");
        suyo.dar_paso(sistema("Marea", 5));
        assert_eq!(suyo.destacado(), None);
    }

    #[test]
    fn tras_un_clear_el_planeta_es_el_mismo_con_el_contexto_nuevo() {
        let mut suyo = sistema("Faro", 5);
        correr(&mut suyo, 3.0);
        let antes = suyo.planetas[4].sitio();
        let mut nuevos = hilos("Faro", 5);
        (nuevos[4].sesion, nuevos[4].contexto, nuevos[4].sesiones) = ("otra".into(), None, 2);
        suyo.dar_paso(Sistema::nuevo("Faro", &nuevos, 150_000, &HashSet::new()));
        assert_eq!((suyo.planetas.len(), a_la_vista(&suyo), suyo.planetas[4].sitio()), (5, 5, antes));
        assert_eq!((suyo.planetas[4].contexto, suyo.planetas[4].sesiones), (None, 2));
    }

    #[test]
    fn se_apunta_al_planeta_mas_cercano_que_este_a_la_vista() {
        let camara = Camara::nueva(900.0, VISORES[0].1, Some(VISORES[0].2), QUIETA);
        let mut suyo = sistema("Faro", 9);
        let donde = |suyo: &Sistema, i: usize| camara.a_pantalla(suyo.planetas[i].sitio());
        let (x, y, _) = donde(&suyo, 3);
        assert!(suyo.en(&camara, x, y).is_none(), "aún no ha salido");
        correr(&mut suyo, 3.0);
        for i in 0..9 {
            let (x, y, _) = donde(&suyo, i);
            assert_eq!(suyo.en(&camara, x + 1.0, y - 1.0).map(|p| p.id.as_str()), Some(format!("Faro-{i}").as_str()));
        }
        assert!(suyo.en(&camara, 5.0, 5.0).is_none());
    }

    #[test]
    fn la_ficha_cabe_en_el_visor_y_no_tapa_la_leyenda_si_hay_otro_sitio() {
        let (ficha, visor, leyenda) = ((250.0, 80.0), (608.0, 412.0), (283.0, 325.0));
        for x in (0..=608).step_by(19) {
            // Más abajo no llega ningún planeta: el sistema sube para librar la leyenda.
            for y in (0..=300).step_by(19) {
                let (fx, fy) = sitio_de_la_ficha((x as f32, y as f32), 24.0, ficha, visor, Some(leyenda));
                assert!(fx >= 4.0 && fy >= 4.0 && fx + ficha.0 <= 604.0 && fy + ficha.1 <= 408.0, "{x},{y}: {fx},{fy}");
                assert!(fx >= leyenda.0 || fy + ficha.1 <= leyenda.1, "{x},{y}: tapa la leyenda en {fx},{fy}");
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
