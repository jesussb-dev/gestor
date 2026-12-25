//! La escena de un proyecto: su astro y sus sesiones, que lo orbitan. Todo lo pinta un sombreador (`escena.glsl`) en un
//! `GtkGLArea`; los rótulos van encima, como texto de GTK, puestos con la misma cámara.
//!
//!   distancia al centro = contexto · tamaño = coste · color = ligera o pesada · anillo dorado = umbral de aviso

use std::cell::{Cell, RefCell};
use std::collections::HashSet;
use std::rc::Rc;

use glow::HasContext;
use gtk::prelude::*;
use gtk::{glib, graphene, pango};

use crate::datos::Sesion;
use crate::idioma::en_miles;
use crate::piezas::{color, Lienzo, ORO, TINTA_2};

const R_MIN: f32 = 3.9;
const R_MAX: f32 = 13.5;
const CAMPO: f32 = 42.0;
const ELEVACION: f32 = 0.52;
const MAXIMOS: usize = 16; // los que admite el sombreador
const ASTROS: [&str; 5] = ["#ffc24d", "#ffb03b", "#ff9f38", "#ffcc5e", "#ffa648"];
type Paleta = [&'static str; 3];
const LIGERAS: [Paleta; 3] =
    [["#0b3a47", "#2fa39a", "#c4f7ea"], ["#0c3550", "#38a9c4", "#d0f4ff"], ["#0d4636", "#5cc8b8", "#e6fff5"]];
const PESADAS: [Paleta; 3] =
    [["#4a1208", "#e2542f", "#ffc79e"], ["#45101f", "#e0456a", "#ffc0ad"], ["#4a2606", "#f0862e", "#ffe2a8"]];
const VACIA: Paleta = ["#262b40", "#6c7594", "#c6ccdf"];

const RUIDO: &str = include_str!("ruido.glsl");
const VERTICES: &str = "out vec2 vUv; void main() { vec2 q = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2); vUv = q; gl_Position = vec4(q * 2.0 - 1.0, 0.0, 1.0); }";

/// La misma semilla que en la web: cada proyecto y cada sesión conservan su aspecto.
fn semilla(texto: &str) -> u32 {
    texto.encode_utf16().fold(2166136261, |valor, unidad| (valor ^ unidad as u32).wrapping_mul(16777619))
}

pub fn color_de_proyecto(nombre: &str) -> &'static str {
    ASTROS[semilla(nombre) as usize % ASTROS.len()]
}

fn lineal(hex: &str) -> [f32; 3] {
    let c = color(hex);
    [c.red(), c.green(), c.blue()].map(|canal| canal.powf(2.2))
}

struct Planeta {
    paleta: Paleta,
    tipo: f32,
    semilla: f32,
    orbita: f32,
    radio: f32,
    angulo: f32,
    abierta: bool,
    rotulo: String,
}

#[derive(Default)]
struct Sistema {
    astro: [f32; 3],
    planetas: Vec<Planeta>,
    umbral: f32,
    rotulo_del_umbral: String,
}

impl Sistema {
    fn nuevo(proyecto: &str, sesiones: &[Sesion], aviso: u64, abiertas: &HashSet<String>) -> Sistema {
        let maximo = sesiones.iter().filter_map(|s| s.contexto).fold(2 * aviso, u64::max) as f32;
        let radio_de = |contexto: u64| R_MIN + (contexto as f32 / maximo).min(1.0).sqrt() * (R_MAX - R_MIN);
        let planetas = sesiones.iter().take(MAXIMOS).enumerate().map(|(orden, sesion)| {
            let suya = semilla(&sesion.id);
            let paleta = match sesion.contexto {
                None => VACIA,
                Some(n) if n >= aviso => PESADAS[suya as usize % 3],
                Some(_) => LIGERAS[suya as usize % 3],
            };
            let coste = sesion.coste.unwrap_or(0.0) as f32;
            Planeta {
                paleta,
                tipo: (suya >> 4 & 0xff) as f32 % 3.0,
                semilla: (suya % 97) as f32,
                orbita: sesion.contexto.map_or(R_MIN - 1.0, radio_de),
                radio: 0.62 + 0.85 * ((1.0 + coste).log10() / 601f32.log10()).min(1.0),
                // El ángulo áureo los reparte sin que dos seguidas queden juntas.
                angulo: 0.9 + orden as f32 * 2.399963,
                abierta: abiertas.contains(&sesion.id),
                rotulo: sesion.contexto.map(en_miles).unwrap_or_default(),
            }
        });
        Sistema {
            astro: lineal(color_de_proyecto(proyecto)),
            planetas: planetas.collect(),
            umbral: radio_de(aviso),
            rotulo_del_umbral: en_miles(aviso),
        }
    }

    /// Dónde está un planeta en ese momento: los de dentro van más deprisa.
    fn angulo(planeta: &Planeta, tiempo: f32) -> f32 {
        planeta.angulo + tiempo * 0.12 * (R_MIN / planeta.orbita).powf(1.5)
    }

    fn sitio(planeta: &Planeta, tiempo: f32) -> [f32; 3] {
        let angulo = Self::angulo(planeta, tiempo);
        [angulo.cos() * planeta.orbita, 0.0, angulo.sin() * planeta.orbita]
    }
}

/// La cámara: el astro cae siempre en `centro` (en píxeles, desde abajo a la izquierda).
struct Camara {
    ojo: [f32; 3],
    frente: [f32; 3],
    derecha: [f32; 3],
    arriba: [f32; 3],
    foco: f32,
    centro: (f32, f32),
}

impl Camara {
    fn nueva(ancho: f32, alto: f32, azimut: f32) -> Camara {
        let foco = alto / 2.0 / (CAMPO.to_radians() / 2.0).tan();
        // El sistema va a la derecha: a la izquierda está el nombre del proyecto. Que quepa a lo ancho y a lo alto.
        let hueco = (ancho * 0.52).min(ancho - 380.0).max(ancho * 0.4);
        // Lo que está más cerca que el astro se ve mayor: por eso se suma lo que el sistema se acerca a la cámara.
        let radio = R_MAX + 0.4;
        let a_lo_ancho = foco * radio * 2.0 / hueco;
        let a_lo_alto = foco * radio * ELEVACION.sin() / (alto * 0.5);
        let distancia = a_lo_ancho.max(a_lo_alto) + radio * ELEVACION.cos();
        let (sa, ca) = azimut.sin_cos();
        let (se, ce) = ELEVACION.sin_cos();
        let derecha = [ca, 0.0, -sa];
        let arriba = [-se * sa, ce, -se * ca];
        let frente = [-ce * sa, -se, -ce * ca];
        Camara {
            ojo: frente.map(|n| -n * distancia),
            frente,
            derecha,
            arriba,
            foco,
            centro: (ancho - hueco / 2.0 - 12.0, alto * 0.54),
        }
    }

    fn a_pantalla(&self, punto: [f32; 3]) -> (f32, f32, f32) {
        let v = [punto[0] - self.ojo[0], punto[1] - self.ojo[1], punto[2] - self.ojo[2]];
        let por = |eje: &[f32; 3]| v[0] * eje[0] + v[1] * eje[1] + v[2] * eje[2];
        let fondo = por(&self.frente);
        (
            self.centro.0 + self.foco * por(&self.derecha) / fondo,
            self.centro.1 + self.foco * por(&self.arriba) / fondo,
            self.foco / fondo,
        )
    }
}

struct Pintor {
    gl: glow::Context,
    escena: glow::Program,
    cielo: glow::Program,
    textura: glow::Texture,
    lienzo: glow::Framebuffer,
    vacio: glow::VertexArray,
    del_cielo: Cell<(i32, i32)>,
}

#[link(name = "EGL")]
extern "C" {
    fn eglGetProcAddress(nombre: *const std::ffi::c_char) -> *const std::ffi::c_void;
}

impl Pintor {
    fn nuevo() -> Result<Pintor, String> {
        unsafe {
            let gl = glow::Context::from_loader_function_cstr(|nombre| eglGetProcAddress(nombre.as_ptr()));
            let de_moviles = gl.get_parameter_string(glow::VERSION).contains("ES");
            let cabecera = if de_moviles { "#version 300 es\nprecision highp float;\n" } else { "#version 330 core\n" };
            let montar = |fragmento: &str| -> Result<glow::Program, String> {
                let programa = gl.create_program()?;
                for (clase, fuente) in
                    [(glow::VERTEX_SHADER, VERTICES.to_string()), (glow::FRAGMENT_SHADER, format!("{RUIDO}\n{fragmento}"))]
                {
                    let trozo = gl.create_shader(clase)?;
                    gl.shader_source(trozo, &format!("{cabecera}{fuente}"));
                    gl.compile_shader(trozo);
                    if !gl.get_shader_compile_status(trozo) {
                        return Err(gl.get_shader_info_log(trozo));
                    }
                    gl.attach_shader(programa, trozo);
                    gl.delete_shader(trozo);
                }
                gl.link_program(programa);
                if gl.get_program_link_status(programa) {
                    Ok(programa)
                } else {
                    Err(gl.get_program_info_log(programa))
                }
            };
            let (escena, cielo) = (montar(include_str!("escena.glsl"))?, montar(include_str!("cielo.glsl"))?);
            let (textura, lienzo, vacio) = (gl.create_texture()?, gl.create_framebuffer()?, gl.create_vertex_array()?);
            Ok(Pintor { gl, escena, cielo, textura, lienzo, vacio, del_cielo: Cell::new((0, 0)) })
        }
    }

    /// Devuelve si ha tocado el lienzo: quien llama tiene que volver a poner el suyo.
    fn pintar_cielo(&self, ancho: i32, alto: i32) -> bool {
        if self.del_cielo.replace((ancho, alto)) == (ancho, alto) {
            return false;
        }
        let gl = &self.gl;
        unsafe {
            gl.bind_texture(glow::TEXTURE_2D, Some(self.textura));
            let sin_datos = glow::PixelUnpackData::Slice(None);
            gl.tex_image_2d(glow::TEXTURE_2D, 0, glow::RGBA8 as i32, ancho, alto, 0, glow::RGBA, glow::UNSIGNED_BYTE, sin_datos);
            for (clave, valor) in [
                (glow::TEXTURE_MIN_FILTER, glow::LINEAR),
                (glow::TEXTURE_MAG_FILTER, glow::LINEAR),
                (glow::TEXTURE_WRAP_S, glow::CLAMP_TO_EDGE),
                (glow::TEXTURE_WRAP_T, glow::CLAMP_TO_EDGE),
            ] {
                gl.tex_parameter_i32(glow::TEXTURE_2D, clave, valor as i32);
            }
            gl.bind_framebuffer(glow::FRAMEBUFFER, Some(self.lienzo));
            gl.framebuffer_texture_2d(glow::FRAMEBUFFER, glow::COLOR_ATTACHMENT0, glow::TEXTURE_2D, Some(self.textura), 0);
            gl.viewport(0, 0, ancho, alto);
            gl.use_program(Some(self.cielo));
            gl.uniform_2_f32(gl.get_uniform_location(self.cielo, "uTam").as_ref(), ancho as f32, alto as f32);
            gl.bind_vertex_array(Some(self.vacio));
            gl.draw_arrays(glow::TRIANGLES, 0, 3);
        }
        true
    }

    fn pintar(&self, sistema: &Sistema, camara: &Camara, tiempo: f32, ancho: i32, alto: i32) {
        let gl = &self.gl;
        let ps = &sistema.planetas;
        let junta = |valor: &dyn Fn(&Planeta) -> [f32; 4]| ps.iter().flat_map(valor).collect::<Vec<f32>>();
        let sitios = junta(&|p| {
            let [x, y, z] = Sistema::sitio(p, tiempo);
            [x, y, z, p.radio]
        });
        let rastros = junta(&|p| [Sistema::angulo(p, tiempo), p.orbita, 1.15, 0.0]);
        let clases = junta(&|p| [p.tipo.floor(), p.semilla, if p.abierta { 1.0 } else { 0.0 }, 0.0]);
        let tonos = |cual: usize| ps.iter().flat_map(|p| lineal(p.paleta[cual])).collect::<Vec<f32>>();
        unsafe {
            gl.viewport(0, 0, ancho, alto);
            gl.disable(glow::BLEND);
            gl.disable(glow::DEPTH_TEST);
            gl.use_program(Some(self.escena));
            let u = |nombre: &str| gl.get_uniform_location(self.escena, nombre);
            let vec3 = |nombre: &str, v: [f32; 3]| gl.uniform_3_f32_slice(u(nombre).as_ref(), &v);
            gl.uniform_2_f32(u("uTam").as_ref(), ancho as f32, alto as f32);
            gl.uniform_2_f32(u("uCentro").as_ref(), camara.centro.0, camara.centro.1);
            gl.uniform_1_f32(u("uFoco").as_ref(), camara.foco);
            vec3("uOjo", camara.ojo);
            vec3("uFrente", camara.frente);
            vec3("uDerecha", camara.derecha);
            vec3("uArriba", camara.arriba);
            vec3("uAstro", sistema.astro);
            vec3("uFondo", FONDO);
            gl.uniform_1_f32(u("uTiempo").as_ref(), tiempo);
            gl.uniform_1_f32(u("uUmbral").as_ref(), sistema.umbral);
            gl.uniform_1_i32(u("uCuantos").as_ref(), ps.len() as i32);
            if !ps.is_empty() {
                gl.uniform_4_f32_slice(u("uSitio[0]").as_ref(), &sitios);
                gl.uniform_4_f32_slice(u("uRastro[0]").as_ref(), &rastros);
                gl.uniform_4_f32_slice(u("uClase[0]").as_ref(), &clases);
                gl.uniform_3_f32_slice(u("uA[0]").as_ref(), &tonos(0));
                gl.uniform_3_f32_slice(u("uB[0]").as_ref(), &tonos(1));
                gl.uniform_3_f32_slice(u("uC[0]").as_ref(), &tonos(2));
            }
            gl.active_texture(glow::TEXTURE0);
            gl.bind_texture(glow::TEXTURE_2D, Some(self.textura));
            gl.uniform_1_i32(u("uCielo").as_ref(), 0);
            gl.bind_vertex_array(Some(self.vacio));
            gl.draw_arrays(glow::TRIANGLES, 0, 3);
        }
    }
}

/// El de la ventana (`estilo.css`), al que se funde el cielo por abajo.
const FONDO: [f32; 3] = [5.0 / 255.0, 8.0 / 255.0, 22.0 / 255.0];

pub struct Escena {
    pub nodo: gtk::Overlay,
    sistema: Rc<RefCell<Sistema>>,
    area: gtk::GLArea,
}

impl Escena {
    pub fn nueva() -> Escena {
        let area = gtk::GLArea::builder().hexpand(true).vexpand(true).build();
        let sistema: Rc<RefCell<Sistema>> = Rc::default();
        let tiempo = Rc::new(Cell::new(20.0f32));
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

        let (suyo, suya, ahora) = (pintor, sistema.clone(), tiempo.clone());
        area.connect_render(move |area, _| {
            if let Some(pintor) = suyo.borrow().as_ref() {
                let escala = area.scale_factor();
                let (ancho, alto) = (area.width() * escala, area.height() * escala);
                if pintor.pintar_cielo(ancho, alto) {
                    area.attach_buffers();
                }
                pintor.pintar(&suya.borrow(), &Camara::nueva(ancho as f32, alto as f32, 0.6), ahora.get(), ancho, alto);
            }
            glib::Propagation::Stop
        });

        let (suya, ahora) = (sistema.clone(), tiempo.clone());
        let rotulos = Lienzo::nuevo(0, 0, move |este, foto, ancho, alto| {
            let (sistema, tiempo) = (suya.borrow(), ahora.get());
            let camara = Camara::nueva(ancho, alto, 0.6);
            let escribir = |texto: &str, x: f32, y: f32, tono: &str, negrita: bool| {
                let letra = este.create_pango_layout(Some(texto));
                let mut fuente = este.pango_context().font_description().unwrap_or_default();
                fuente.set_absolute_size(14.0 * pango::SCALE as f64);
                fuente.set_weight(if negrita { pango::Weight::Bold } else { pango::Weight::Medium });
                letra.set_font_description(Some(&fuente));
                foto.save();
                foto.translate(&graphene::Point::new(x.round(), (alto - y).round() - letra.pixel_size().1 as f32 / 2.0));
                foto.append_layout(&letra, &color(tono));
                foto.restore();
            };
            for planeta in &sistema.planetas {
                let (x, y, escala) = camara.a_pantalla(Sistema::sitio(planeta, tiempo));
                escribir(&planeta.rotulo, x + planeta.radio * escala + 8.0, y, TINTA_2, false);
            }
            // El rótulo del umbral, en el extremo derecho de su anillo.
            let (sa, ca) = 0.6f32.sin_cos();
            let (x, y, _) = camara.a_pantalla([ca * sistema.umbral, 0.0, -sa * sistema.umbral]);
            escribir(&sistema.rotulo_del_umbral, x + 8.0, y, ORO, true);
        });
        rotulos.set_hexpand(true);
        rotulos.set_vexpand(true);
        nodo.add_overlay(&rotulos);

        // A la mitad de los cuadros de la pantalla: es un fondo que se mueve despacio. Solo mientras se ve, y con
        // «reducir movimiento», quieto.
        let reloj: Rc<RefCell<Option<gtk::TickCallbackId>>> = Rc::default();
        let suyo = reloj.clone();
        area.connect_map(move |area| {
            let (tiempo, rotulos, toca, antes) = (tiempo.clone(), rotulos.clone(), Cell::new(false), Cell::new(None::<i64>));
            let tic = area.add_tick_callback(move |area, reloj| {
                let va = reloj.frame_time();
                let paso = antes.replace(Some(va)).map_or(0.0, |previo| (va - previo) as f32 / 1e6);
                if area.settings().is_gtk_enable_animations() {
                    tiempo.set(tiempo.get() + paso.min(0.1));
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
        Escena { nodo, sistema, area }
    }

    pub fn poner(&self, proyecto: &str, sesiones: &[Sesion], aviso: u64, abiertas: &HashSet<String>) {
        self.sistema.replace(Sistema::nuevo(proyecto, sesiones, aviso, abiertas));
        self.area.queue_render();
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

    const FARO: &str = "#ffcc5e";
    const MAREA: &str = "#ffa648";
    const NANDU: &str = "#ffc24d";

    #[test]
    fn el_astro_cae_en_su_sitio_y_el_sistema_cabe() {
        for (ancho, alto) in [(900.0, 300.0), (1300.0, 340.0), (560.0, 280.0)] {
            let camara = Camara::nueva(ancho, alto, 0.6);
            let (x, y, _) = camara.a_pantalla([0.0; 3]);
            assert!((x - camara.centro.0).abs() < 0.01 && (y - camara.centro.1).abs() < 0.01);
            for grado in 0..360 {
                let (s, c) = (grado as f32).to_radians().sin_cos();
                let (x, y, _) = camara.a_pantalla([c * R_MAX, 0.0, s * R_MAX]);
                assert!((0.0..=ancho).contains(&x) && (0.0..=alto).contains(&y), "{ancho}×{alto}: {x},{y}");
            }
        }
    }
}
