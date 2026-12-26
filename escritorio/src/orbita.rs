//! La órbita en vivo de una sesión: el planeta con el aro de su contexto, una luna por archivo y un rombo por skill. La
//! dibuja GTK, sin sombreadores propios: son cuatro formas en un hueco pequeño.
//!
//! Medidas, sitios, ritmos y cámara son los de `managents/web/escena.js` · «Órbita en vivo». Todo va en radios del planeta.

use std::cell::{Cell, RefCell};
use std::collections::HashMap;
use std::f32::consts::TAU;
use std::rc::Rc;

use gtk::prelude::*;
use gtk::{cairo, gdk, glib, graphene, gsk, pango};

use crate::datos::Vivo;
use crate::escena::{semilla, Camara, Mirada};
use crate::idioma::{cifra, en_miles, en_miles_con_decimal, t, t_con};
use crate::piezas::{color, con_alfa, con_movimiento, dar_cuerda, Lienzo, CORAL, ENLACE, NIEBLA, ORO, TINTA_2, VERDE, VIOLETA};
use crate::vivo::accion_de;

/// A la vista, los más recientes.
const LUNAS: usize = 12;
const ROMBOS: usize = 6;
const LUNAS_CON_ROTULO: usize = 6;
const R_ARO: f32 = 45.0 / 33.0;
const GROSOR_DEL_ARO: f32 = 3.0 / 33.0;
const R_HALO: f32 = 62.0 / 33.0;
const R_LUNAS: f32 = 132.0 / 33.0;
const R_SKILLS: f32 = 152.0 / 33.0;
/// Lo que tiene que caber a cada lado del planeta.
const MEDIO_ANCHO: f32 = 180.0 / 33.0;
const MEDIO_ALTO: f32 = 113.0 / 33.0;
/// Un campo estrecho: poca perspectiva, como un dibujo.
const CAMPO: f32 = 12.0;
const SUBIDA: f32 = 0.16;
const ELEVACION: f32 = 0.513;
/// El aro lleno son cuatro tercios del umbral: su marca cae a las nueve.
const UMBRAL: f32 = 0.75;
/// Las dos órbitas van ladeadas diez grados, y la de las skills, algo más de cara: son las normales de sus planos.
const PLANO_DE_LUNAS: [f32; 3] = [-0.1519, 0.9884, 0.0];
const PLANO_DE_SKILLS: [f32; 3] = [-0.1432, 0.9852, 0.0945];

/// En qué parte de su órbita va: los archivos editados, delante; los leídos, detrás.
#[derive(Clone, Copy, Debug, PartialEq)]
enum Arco {
    Delante,
    Detras,
    Skills,
}

impl Arco {
    /// En grados: 0 a la derecha, 90 hacia quien mira.
    fn sitios(self) -> &'static [f32] {
        match self {
            Arco::Delante => &[40.0, 100.0, 150.0, 70.0, 125.0, 15.0, 55.0, 85.0, 112.0, 138.0, 165.0, 27.0],
            Arco::Detras => &[260.0, 215.0, 310.0, 237.0, 285.0, 335.0, 200.0, 248.0, 272.0, 298.0, 322.0, 226.0],
            Arco::Skills => &[20.0, 175.0, 340.0, 200.0, 0.0, 155.0],
        }
    }
}

/// Lo que llega de una luna o de un rombo.
struct Llega {
    clave: String,
    nombre: String,
    /// Lo que se le está haciendo.
    accion: Option<String>,
    ahora: bool,
    arco: Arco,
}

/// Una luna o un rombo.
struct Satelite {
    clave: String,
    nombre: String,
    accion: Option<String>,
    ahora: bool,
    arco: Arco,
    casilla: usize,
    /// Cuántos hay más recientes.
    orden: usize,
    angulo: f32,
    fase: f32,
    escala: f32,
    /// De 0 a 1, según empieza o deja de tocarse.
    pulso: f32,
    se_va: bool,
}

impl Satelite {
    fn destino(&self) -> f32 {
        self.arco.sitios()[self.casilla].to_radians()
    }

    fn radio(&self, tiempo: f32, meneo: f32) -> f32 {
        let entero = match self.arco {
            Arco::Delante => 0.128 * (1.0 + 0.31 * self.pulso),
            Arco::Detras => 0.118 * (1.0 + 0.31 * self.pulso),
            Arco::Skills => {
                let late = 1.0 + 0.1 * meneo * self.pulso * (tiempo * 5.0).sin();
                0.148 * if self.orden == 0 { 1.1 } else { 1.0 } * late
            }
        };
        entero * self.escala
    }
}

/// El primer sitio de ese arco donde no hay otro.
fn libre(lista: &[Satelite], arco: Arco) -> usize {
    let ocupado = |casilla: &usize| lista.iter().any(|otro| !otro.se_va && otro.arco == arco && otro.casilla == *casilla);
    (0..arco.sitios().len()).find(|casilla| !ocupado(casilla)).unwrap_or(0)
}

/// Los que siguen no se rehacen: se quedan en su sitio o, si cambian de arco, viajan al suyo nuevo.
fn poner_al_dia(lista: &mut Vec<Satelite>, llegan: Vec<Llega>) {
    // Los que se van dejan ya su sitio a los que llegan.
    for suyo in lista.iter_mut() {
        suyo.se_va |= !llegan.iter().any(|llega| llega.clave == suyo.clave);
    }
    for (orden, Llega { clave, nombre, accion, ahora, arco }) in llegan.into_iter().enumerate() {
        let puesto = lista.iter().position(|suyo| !suyo.se_va && suyo.clave == clave);
        let casilla = puesto.filter(|i| lista[*i].arco == arco).map_or_else(|| libre(lista, arco), |i| lista[i].casilla);
        if let Some(suyo) = puesto.map(|i| &mut lista[i]) {
            (suyo.nombre, suyo.accion, suyo.ahora) = (nombre, accion, ahora);
            (suyo.arco, suyo.casilla, suyo.orden) = (arco, casilla, orden);
            continue;
        }
        let (fase, angulo) = ((semilla(&clave) % 628) as f32 / 100.0, arco.sitios()[casilla].to_radians());
        let (escala, pulso, se_va) = (0.0, 0.0, false);
        lista.push(Satelite { clave, nombre, accion, ahora, arco, casilla, orden, angulo, fase, escala, pulso, se_va });
    }
}

/// El mismo giro que lleva la vertical a esa normal, aplicado a la derecha y a lo que viene hacia quien mira.
fn ejes([a, b, c]: [f32; 3]) -> [[f32; 3]; 2] {
    let k = 1.0 / (1.0 + b);
    [[1.0 - a * a * k, -a, -a * c * k], [-a * c * k, -c, 1.0 - c * c * k]]
}

fn en_el_plano(normal: [f32; 3], radio: f32, angulo: f32) -> [f32; 3] {
    let ([derecha, delante], (s, c)) = (ejes(normal), angulo.sin_cos());
    std::array::from_fn(|i| radio * (c * derecha[i] + s * delante[i]))
}

/// Dónde se ve algo: en píxeles, desde arriba a la izquierda.
#[derive(Clone, Copy, Debug)]
struct Visto {
    x: f32,
    y: f32,
    radio: f32,
    /// Más lejos que el planeta.
    detras: bool,
}

struct Estado {
    contexto: Option<u64>,
    aviso: u64,
    lunas: Vec<Satelite>,
    rombos: Vec<Satelite>,
    /// La parte del aro que se ve llena.
    lleno: f32,
    tiempo: f32,
    /// 1 si las cosas se mecen; 0 con «reducir movimiento».
    meneo: f32,
    mirada: Mirada,
    azimut: f32,
    elevacion: f32,
    /// Azimut y elevación al empezar a arrastrar.
    arrastre: Option<(f32, f32)>,
    puntero: Option<(f32, f32)>,
    /// Lo que se ven los rótulos: mientras la cámara llega, de lejos, se pisarían.
    rotulos: f32,
}

impl Estado {
    /// Otra sesión, otro planeta: la cámara llega de lejos y de lado hasta quedarse de frente.
    fn nuevo() -> Estado {
        Estado {
            contexto: None,
            aviso: 150_000,
            lunas: Vec::new(),
            rombos: Vec::new(),
            lleno: 0.0,
            tiempo: 0.0,
            meneo: 1.0,
            mirada: Mirada { azimut: -0.8, elevacion: ELEVACION + 0.22, entrada: 2.1, aparte: (0.0, 0.0) },
            azimut: 0.0,
            elevacion: ELEVACION,
            arrastre: None,
            puntero: None,
            rotulos: 0.0,
        }
    }

    fn poner(&mut self, vivo: Option<&Vivo>) {
        (self.contexto, self.aviso) = vivo.map_or((None, self.aviso), |vivo| (vivo.contexto, vivo.aviso.max(1)));
        let archivos = vivo.map_or(&[][..], |vivo| &vivo.archivos.lista).iter().take(LUNAS);
        let lunas = archivos.map(|archivo| Llega {
            clave: archivo.ruta.clone(),
            nombre: archivo.ruta.rsplit('/').next().unwrap_or(&archivo.ruta).into(),
            accion: archivo.ahora.then(|| accion_de(archivo)),
            ahora: archivo.ahora,
            arco: if archivo.estado == "leido" { Arco::Detras } else { Arco::Delante },
        });
        poner_al_dia(&mut self.lunas, lunas.collect());
        let skills = vivo.and_then(|vivo| vivo.skills.as_ref()).map_or(&[][..], |skills| &skills.usadas);
        let rombos = skills.iter().take(ROMBOS).map(|skill| Llega {
            clave: skill.nombre.clone(),
            nombre: skill.nombre.rsplit(':').next().unwrap_or(&skill.nombre).into(),
            accion: None,
            ahora: skill.ahora,
            arco: Arco::Skills,
        });
        poner_al_dia(&mut self.rombos, rombos.collect());
    }

    fn pasar(&mut self, dt: f32) {
        let suave = |ritmo: f32| 1.0 - (-dt * ritmo).exp();
        (self.tiempo, self.meneo) = (self.tiempo + dt, 1.0);
        let lleno = self.contexto.map_or(0.0, |n| (n as f32 / self.aviso as f32 * UMBRAL).min(1.0));
        self.lleno += (lleno - self.lleno) * suave(3.0);
        for suyo in self.lunas.iter_mut().chain(&mut self.rombos) {
            suyo.escala += (if suyo.se_va { 0.0 } else { 1.0 } - suyo.escala) * suave(if suyo.se_va { 10.0 } else { 5.0 });
            suyo.pulso += (if suyo.ahora { 1.0 } else { 0.0 } - suyo.pulso) * suave(8.0);
            // A su sitio, por el camino corto.
            let falta = suyo.destino() - suyo.angulo;
            suyo.angulo += falta.sin().atan2(falta.cos()) * suave(2.4);
        }
        for lista in [&mut self.lunas, &mut self.rombos] {
            lista.retain(|suyo| !suyo.se_va || suyo.escala > 0.03);
        }
        let quieta = self.arrastre.is_some();
        let vaiven = if quieta { 0.0 } else { 0.1 * (self.tiempo * 0.2).sin() };
        let (dx, dy) = self.puntero.filter(|_| !quieta).unwrap_or_default();
        self.mirada.azimut += (self.azimut + vaiven - 0.12 * dx - self.mirada.azimut) * suave(4.0);
        self.mirada.elevacion += (self.elevacion + 0.08 * dy - self.mirada.elevacion) * suave(4.0);
        self.mirada.entrada += (1.0 - self.mirada.entrada) * suave(2.2);
        self.rotulos += (if self.mirada.entrada > 1.12 { 0.0 } else { 1.0 } - self.rotulos) * suave(8.0);
    }

    /// Nada viaja, crece ni se toca: solo se mece, y tan despacio que con menos cuadros se ve igual.
    fn en_calma(&self) -> bool {
        let quieto = |suyo: &Satelite| {
            let falta = suyo.destino() - suyo.angulo;
            !suyo.se_va && suyo.escala > 0.99 && suyo.pulso < 0.02 && !suyo.ahora && falta.sin().abs() < 0.01 && falta.cos() > 0.0
        };
        let lleno = self.contexto.map_or(0.0, |n| (n as f32 / self.aviso as f32 * UMBRAL).min(1.0));
        self.arrastre.is_none()
            && self.puntero.is_none()
            && self.mirada.entrada < 1.005
            && (self.mirada.azimut - self.azimut).abs() < 0.12
            && (self.mirada.elevacion - self.elevacion).abs() < 0.01
            && (self.lleno - lleno).abs() < 0.002
            && self.lunas.iter().chain(&self.rombos).all(quieto)
    }

    /// Sin movimiento, todo está ya en su sitio.
    fn asentar(&mut self) {
        for lista in [&mut self.lunas, &mut self.rombos] {
            lista.retain(|suyo| !suyo.se_va);
        }
        let tiempo = self.tiempo;
        self.pasar(60.0);
        (self.tiempo, self.meneo, self.rotulos) = (tiempo, 0.0, 1.0);
        self.mirada = Mirada { azimut: self.azimut, elevacion: self.elevacion, entrada: 1.0, aparte: (0.0, 0.0) };
    }

    fn recolocar(&mut self) {
        (self.azimut, self.elevacion) = ((self.azimut / TAU).round() * TAU, ELEVACION);
    }

    fn camara(&self, ancho: f32, alto: f32) -> Camara {
        let tangente = (CAMPO.to_radians() / 2.0).tan();
        let foco = alto / 2.0 / tangente;
        let distancia = (MEDIO_ALTO / tangente).max(MEDIO_ANCHO / (tangente * ancho / alto));
        // Por la perspectiva, las órbitas caen algo más por delante que por detrás: la vista sube un poco.
        let centro = (ancho / 2.0, alto / 2.0 + (SUBIDA * foco / distancia).round());
        Camara::alrededor(self.mirada.azimut, self.mirada.elevacion, distancia * self.mirada.entrada, foco, centro)
    }

    fn ver(&self, camara: &Camara, alto: f32, suyo: &Satelite) -> Visto {
        let angulo = suyo.angulo + 0.035 * self.meneo * (self.tiempo * 0.45 + suyo.fase).sin();
        let (normal, radio) = if suyo.arco == Arco::Skills { (PLANO_DE_SKILLS, R_SKILLS) } else { (PLANO_DE_LUNAS, R_LUNAS) };
        let (x, y, escala) = camara.a_pantalla(en_el_plano(normal, radio, angulo));
        let detras = escala < camara.a_pantalla([0.0; 3]).2;
        Visto { x, y: alto - y, radio: suyo.radio(self.tiempo, self.meneo) * escala, detras }
    }
}

// ---------- Rótulos ----------

/// Un rótulo ya colocado: de qué satélite es y su esquina de arriba a la izquierda, su ancho y su alto.
#[derive(Clone, Copy, Debug)]
struct Rotulo {
    skill: bool,
    cual: usize,
    caja: [f32; 4],
}

/// Lo que un rótulo no puede pisar.
struct Ocupado {
    ancho: f32,
    alto: f32,
    planeta: (f32, f32),
    /// Lo que abulta el planeta con su aro.
    zona: f32,
    /// De quién es cada uno: una luna o un rombo no estorba a su propio rótulo.
    discos: Vec<(bool, usize, Visto)>,
    cajas: Vec<[f32; 4]>,
}

impl Ocupado {
    fn cabe(&self, skill: bool, cual: usize, [x, y, ancho, alto]: [f32; 4]) -> bool {
        let cerca = |px: f32, py: f32| (px - px.clamp(x, x + ancho)).hypot(py - py.clamp(y, y + alto));
        y >= 2.0
            && y + alto <= self.alto - 2.0
            && cerca(self.planeta.0, self.planeta.1) >= self.zona
            && self.discos.iter().all(|(de, n, d)| (*de, *n) == (skill, cual) || cerca(d.x, d.y) >= d.radio + 1.0)
            && self
                .cajas
                .iter()
                .all(|[ox, oy, w, h]| x >= ox + w + 3.0 || *ox >= x + ancho + 3.0 || y >= oy + h || *oy >= y + alto)
    }
}

/// Dónde va el rótulo de cada satélite. El que no cabe ni a un lado ni al otro no se pone: está también en las listas de
/// abajo. `mide`, el ancho y el alto del rótulo de uno. Los más recientes eligen antes, y las lunas antes que los rombos.
fn rotular(
    estado: &Estado,
    mut ocupado: Ocupado,
    vistos: &[(bool, usize, Visto)],
    mide: impl Fn(&Satelite) -> (f32, f32),
) -> Vec<Rotulo> {
    let unidad = ocupado.zona / (R_ARO + GROSOR_DEL_ARO);
    let hueco = 2.0 + 0.04 * unidad;
    let mut por_orden: Vec<(bool, usize, &Satelite, Visto)> = vistos
        .iter()
        .map(|(skill, cual, visto)| (*skill, *cual, &if *skill { &estado.rombos } else { &estado.lunas }[*cual], *visto))
        .filter(|(skill, _, suyo, _)| *skill || suyo.ahora || suyo.orden < LUNAS_CON_ROTULO)
        .filter(|(_, _, suyo, _)| !suyo.se_va && suyo.escala > 0.6)
        .collect();
    por_orden.sort_by_key(|(skill, _, suyo, _)| (*skill, suyo.orden));
    let mut puestos = Vec::new();
    for (skill, cual, suyo, visto) in por_orden {
        // Detrás del planeta no se ve.
        if visto.detras && (visto.x - ocupado.planeta.0).hypot(visto.y - ocupado.planeta.1) < unidad {
            continue;
        }
        let (ancho, alto) = mide(suyo);
        let (abajo, arriba) = (visto.y + visto.radio + hueco, visto.y - visto.radio - hueco - alto);
        // El de una luna, centrado; el de un rombo, de él hacia el centro.
        let x = if !skill {
            visto.x - ancho / 2.0
        } else if visto.x > ocupado.planeta.0 {
            visto.x - visto.radio - 2.0 - ancho
        } else {
            visto.x - visto.radio
        };
        let x = x.min(ocupado.ancho - ancho - 3.0).max(3.0);
        let debajo = !skill && visto.y >= ocupado.planeta.1;
        let sitios = if debajo { [abajo, arriba] } else { [arriba, abajo] };
        let caja = sitios.into_iter().map(|y| [x, y, ancho, alto]).find(|caja| ocupado.cabe(skill, cual, *caja));
        if let Some(caja) = caja {
            ocupado.cajas.push(caja);
            puestos.push(Rotulo { skill, cual, caja });
        }
    }
    puestos
}

// ---------- Dibujo ----------

/// Quitar antes el ruido de las cuentas: el centro de un hueco impar cae en medio píxel, y al mecerse la cámara el rótulo
/// saltaría de uno a otro.
fn a_pixel(n: f32) -> f32 {
    ((n * 100.0).round() / 100.0).round()
}

/// Lo que no hace falta rehacer en cada cuadro.
#[derive(Default)]
struct Guardado {
    /// El planeta con su aro, con las medidas para las que se dibujó.
    planeta: Option<([f32; 5], gdk::Texture)>,
    letras: HashMap<(String, i32, bool), pango::Layout>,
}

impl Guardado {
    fn letra(&mut self, este: &gtk::Widget, texto: &str, tamano: f32, gorda: bool) -> pango::Layout {
        let tamano = (tamano * pango::SCALE as f32).round() as i32;
        if self.letras.len() > 80 {
            self.letras.clear(); // de otros tamaños, o de archivos que ya no se ven
        }
        let hacer = || {
            let hecha = este.create_pango_layout(Some(texto));
            let mut fuente = este.pango_context().font_description().unwrap_or_default();
            fuente.set_absolute_size(tamano as f64);
            fuente.set_weight(if gorda { pango::Weight::Semibold } else { pango::Weight::Medium });
            hecha.set_font_description(Some(&fuente));
            hecha
        };
        self.letras.entry((texto.into(), tamano, gorda)).or_insert_with(hacer).clone()
    }

    /// El planeta y dónde va su esquina, en píxeles enteros. `escala`: los de la pantalla por cada uno de la ventana.
    fn planeta(&mut self, lleno: f32, (cx, cy, unidad): (f32, f32, f32), escala: f32) -> Option<(gdk::Texture, graphene::Rect)> {
        let medio = (unidad * R_HALO).ceil() + 1.0;
        let (x, y) = ((cx - medio).floor(), (cy - medio).floor());
        let lado = ((2.0 * medio + 1.0) * escala).ceil() as i32;
        let clave = [cx - x, cy - y, unidad, (lleno * 2000.0).round() / 2000.0, escala];
        let igual = |suyo: &[f32; 5]| suyo.iter().zip(&clave).all(|(a, b)| (a - b).abs() < 1e-3 / 8.0);
        if self.planeta.as_ref().is_none_or(|(suya, _)| !igual(suya)) {
            let mut lienzo = cairo::ImageSurface::create(cairo::Format::ARgb32, lado, lado).ok()?;
            let c = cairo::Context::new(&lienzo).ok()?;
            c.scale(escala as f64, escala as f64);
            pintar_planeta(&c, lleno, (cx - x, cy - y, unidad));
            drop(c);
            let ancho = lienzo.stride() as usize;
            let bytes = glib::Bytes::from(&lienzo.data().ok()?[..]);
            // El formato de cairo es un entero por píxel, en el orden de bytes de la máquina.
            let formato = if cfg!(target_endian = "little") {
                gdk::MemoryFormat::B8g8r8a8Premultiplied
            } else {
                gdk::MemoryFormat::A8r8g8b8Premultiplied
            };
            self.planeta = Some((clave, gdk::MemoryTexture::new(lado, lado, formato, &bytes, ancho).upcast()));
        }
        let lado = lado as f32 / escala;
        self.planeta.as_ref().map(|(_, textura)| (textura.clone(), graphene::Rect::new(x, y, lado, lado)))
    }
}

fn pintar(estado: &Estado, guardado: &mut Guardado, este: &gtk::Widget, foto: &gtk::Snapshot, ancho: f32, alto: f32) {
    let camara = estado.camara(ancho, alto);
    let (cx, cy, unidad) = camara.a_pantalla([0.0; 3]);
    let cy = alto - cy;

    // El fondo, con su luz en medio.
    let todo = graphene::Rect::new(0.0, 0.0, ancho, alto);
    foto.append_color(&color("#090e23"), &todo);
    let luz =
        [gsk::ColorStop::new(0.0, con_alfa(&color("#1b2360"), 0.55)), gsk::ColorStop::new(1.0, con_alfa(&color("#1b2360"), 0.0))];
    let medio = graphene::Point::new(ancho / 2.0, alto / 2.0);
    foto.append_radial_gradient(&todo, &medio, 0.45 * ancho, 0.525 * alto, 0.0, 1.0, &luz);

    let lunas = estado.lunas.iter().enumerate().map(|(i, suyo)| (false, i, estado.ver(&camara, alto, suyo)));
    let rombos = estado.rombos.iter().enumerate().map(|(i, suyo)| (true, i, estado.ver(&camara, alto, suyo)));
    let vistos: Vec<(bool, usize, Visto)> = lunas.chain(rombos).collect();
    // Primero lo que pasa por detrás del planeta y después lo que pasa por delante.
    for detras in [true, false] {
        pintar_orbitas(foto, &camara, alto, unidad, detras);
        for (skill, cual, visto) in vistos.iter().filter(|(_, _, visto)| visto.detras == detras) {
            let suyo = &if *skill { &estado.rombos } else { &estado.lunas }[*cual];
            pintar_satelite(foto, estado, suyo, visto);
        }
        if detras {
            let escala = este.native().and_then(|native| native.surface()).map_or(1.0, |pantalla| pantalla.scale() as f32);
            if let Some((textura, donde)) = guardado.planeta(estado.lleno, (cx, cy, unidad), escala) {
                foto.append_texture(&textura, &donde);
            }
        }
    }
    pintar_letras(estado, guardado, este, foto, (ancho, alto), (cx, cy, unidad), &vistos);
}

fn tinta(c: &cairo::Context, hex: &str, alfa: f32) {
    let k = color(hex);
    c.set_source_rgba(k.red() as f64, k.green() as f64, k.blue() as f64, alfa as f64);
}

fn pintar_planeta(c: &cairo::Context, lleno: f32, (cx, cy, unidad): (f32, f32, f32)) {
    let (cx, cy, unidad, vuelta) = (cx as f64, cy as f64, unidad as f64, std::f64::consts::TAU);
    let parada = |luz: &cairo::RadialGradient, donde: f64, hex: &str, alfa: f64| {
        let k = color(hex);
        luz.add_color_stop_rgba(donde, k.red() as f64, k.green() as f64, k.blue() as f64, alfa);
    };
    let del_halo = unidad * R_HALO as f64;
    let halo = cairo::RadialGradient::new(cx, cy, unidad, cx, cy, del_halo);
    parada(&halo, 0.0, VERDE, 0.35);
    parada(&halo, 1.0, VERDE, 0.0);
    let _ = c.set_source(&halo);
    c.arc(cx, cy, del_halo, 0.0, vuelta);
    let _ = c.fill();
    let (lx, ly) = (cx - 0.32 * unidad, cy - 0.40 * unidad);
    let cuerpo = cairo::RadialGradient::new(lx, ly, 0.0, lx, ly, 1.6 * unidad);
    for (donde, hex) in [(0.0, "#c9fff4"), (0.45, "#3aa79b"), (1.0, "#06202a")] {
        parada(&cuerpo, donde, hex, 1.0);
    }
    let _ = c.set_source(&cuerpo);
    c.arc(cx, cy, unidad, 0.0, vuelta);
    let _ = c.fill();

    // El aro del contexto: la pista entera y, encima, lo lleno con su resplandor; lo que pasa del umbral, de otro color.
    let (del_aro, grueso) = (unidad * R_ARO as f64, unidad * GROSOR_DEL_ARO as f64);
    c.set_line_width(grueso);
    tinta(c, NIEBLA, 0.2);
    c.arc(cx, cy, del_aro, 0.0, vuelta);
    let _ = c.stroke();
    let (umbral, lleno) = (UMBRAL as f64, lleno as f64);
    c.set_line_cap(cairo::LineCap::Round);
    for (desde, hasta, tono) in [(0.0, lleno.min(umbral), ORO), (umbral, lleno, CORAL)] {
        if hasta - desde > 0.0005 {
            for (veces, alfa) in [(7.0 / 3.0, 0.14), (5.0 / 3.0, 0.2), (1.0, 1.0)] {
                tinta(c, tono, alfa);
                c.set_line_width(grueso * veces);
                c.arc(cx, cy, del_aro, vuelta * (desde - 0.25), vuelta * (hasta - 0.25));
                let _ = c.stroke();
            }
        }
    }
    c.set_line_cap(cairo::LineCap::Butt);
    tinta(c, CORAL, 1.0);
    c.set_line_width(unidad * 1.6 / 33.0);
    c.move_to(cx - unidad * 40.0 / 33.0, cy);
    c.line_to(cx - unidad * 51.0 / 33.0, cy);
    let _ = c.stroke();
}

/// Las dos líneas de puntos: la mitad de detrás o la de delante. Cada punto está en un sitio fijo de su órbita y gira con ella.
fn pintar_orbitas(foto: &gtk::Snapshot, camara: &Camara, alto: f32, unidad: f32, detras: bool) {
    for (normal, radio, hex, alfa) in [(PLANO_DE_LUNAS, R_LUNAS, NIEBLA, 0.25), (PLANO_DE_SKILLS, R_SKILLS, VIOLETA, 0.34)] {
        let (tono, puntos) = (con_alfa(&color(hex), alfa * 1.15), (TAU * radio / (6.0 / 33.0)).round());
        for i in 0..puntos as usize {
            let (x, y, escala) = camara.a_pantalla(en_el_plano(normal, radio, i as f32 / puntos * TAU));
            if (escala < unidad) == detras {
                foto.append_color(&tono, &graphene::Rect::new(x - 0.75, alto - y - 0.6, 1.5, 1.2));
            }
        }
    }
}

fn redondel(x: f32, y: f32, radio: f32) -> gsk::RoundedRect {
    gsk::RoundedRect::from_rect(graphene::Rect::new(x - radio, y - radio, 2.0 * radio, 2.0 * radio), radio)
}

fn pintar_satelite(foto: &gtk::Snapshot, estado: &Estado, suyo: &Satelite, visto: &Visto) {
    let Visto { x, y, radio, .. } = *visto;
    if suyo.arco == Arco::Skills {
        let lado = radio * std::f32::consts::SQRT_2;
        foto.save();
        foto.translate(&graphene::Point::new(x, y));
        foto.rotate(45.0);
        let tono = con_alfa(&color(VIOLETA), 0.7 + 0.3 * if suyo.orden == 0 { 1.0 } else { suyo.pulso });
        foto.append_color(&tono, &graphene::Rect::new(-lado / 2.0, -lado / 2.0, lado, lado));
        foto.restore();
        return;
    }
    let leido = suyo.arco == Arco::Detras;
    let forma = redondel(x, y, radio);
    foto.push_rounded_clip(&forma);
    foto.append_color(&con_alfa(&color(if leido { ENLACE } else { ORO }), if leido { 0.8 } else { 1.0 }), forma.bounds());
    foto.pop();
    if suyo.pulso > 0.02 && !suyo.se_va {
        // La que se toca ahora suelta una onda cada 1,6 s, que crece mientras se apaga.
        let paso = if estado.meneo > 0.0 { ((estado.tiempo + suyo.fase) / 1.6) % 1.0 } else { 0.25 };
        let suave = 1.0 - (1.0 - paso).powi(2);
        let onda = radio * (1.0 + 1.6 * suave);
        let tono = con_alfa(&color(ORO), 0.9 * (1.0 - suave) * suyo.pulso);
        foto.append_border(&redondel(x, y, onda * 13.0 / 12.0), &[onda / 6.0; 4], &[tono; 4]);
    }
}

fn pintar_letras(
    estado: &Estado,
    guardado: &mut Guardado,
    este: &gtk::Widget,
    foto: &gtk::Snapshot,
    (ancho, alto): (f32, f32),
    (cx, cy, unidad): (f32, f32, f32),
    vistos: &[(bool, usize, Visto)],
) {
    let poner = |letra: &pango::Layout, x: f32, y: f32, tono: &str, alfa: f32| {
        foto.save();
        foto.translate(&graphene::Point::new(a_pixel(x), a_pixel(y)));
        foto.append_layout(letra, &con_alfa(&color(tono), alfa));
        foto.restore();
    };
    let del_rotulo = (ancho * 0.032).clamp(12.0, 14.0) * 1.08;
    let pesada = estado.contexto.is_some_and(|n| n >= estado.aviso);
    let dentro = estado.contexto.map_or("—".into(), en_miles_con_decimal);
    let que = if estado.contexto.is_some() { t("contexto") } else { t("sin turnos") };
    let del_pie = if pesada { "#ffe1d6" } else { "#d9fff8" };
    for (texto, tamano, gorda, tono, dy) in [
        (dentro, (ancho * 0.042).clamp(15.0, 22.0) * 1.08, true, "#ffffff", -8.0 / 33.0),
        (que, del_rotulo, false, del_pie, 9.0 / 33.0),
    ] {
        let suya = guardado.letra(este, &texto, tamano, gorda);
        let (w, h) = suya.pixel_size();
        poner(&suya, cx - w as f32 / 2.0, cy + dy * unidad - h as f32 / 2.0, tono, 1.0);
    }
    if estado.rotulos < 0.02 {
        return;
    }
    let umbral = guardado.letra(este, &en_miles(estado.aviso), del_rotulo, false);
    let (w, h) = umbral.pixel_size();
    let suya = [cx - 54.0 / 33.0 * unidad - w as f32, cy - h as f32 / 2.0, w as f32, h as f32];
    poner(&umbral, suya[0], suya[1], CORAL, estado.rotulos);

    let renglon = (del_rotulo * 1.12).round();
    let guardado = RefCell::new(guardado);
    let lineas = |suyo: &Satelite| -> Vec<pango::Layout> {
        let textos = [Some(&suyo.nombre), suyo.accion.as_ref()].into_iter().flatten();
        let hacer = |texto: &String| {
            let linea = guardado.borrow_mut().letra(este, texto, del_rotulo, false);
            let tope = (ancho * 0.45) as i32 * pango::SCALE;
            if linea.width() != tope && linea.size().0 > tope {
                linea.set_width(tope);
                linea.set_ellipsize(pango::EllipsizeMode::Middle);
            }
            linea
        };
        textos.map(hacer).collect()
    };
    let mide = |suyo: &Satelite| {
        let suyas = lineas(suyo);
        let mayor = suyas.iter().map(|linea| linea.pixel_size().0).max().unwrap_or(0);
        (mayor as f32, renglon * suyas.len() as f32)
    };
    let zona = unidad * (R_ARO + GROSOR_DEL_ARO);
    let ocupado = Ocupado { ancho, alto, planeta: (cx, cy), zona, discos: vistos.to_vec(), cajas: vec![suya] };
    for Rotulo { skill, cual, caja: [x, y, mayor, _] } in rotular(estado, ocupado, vistos, mide) {
        let suyo = &if skill { &estado.rombos } else { &estado.lunas }[cual];
        for (i, linea) in lineas(suyo).iter().enumerate() {
            let tono = match (skill, i) {
                (true, _) => "#c3baff",
                (false, 0) if suyo.ahora => ORO,
                _ => TINTA_2,
            };
            let aparte = (mayor - linea.pixel_size().0 as f32) / 2.0;
            poner(linea, x + aparte, y + i as f32 * renglon, tono, estado.rotulos);
        }
    }
}

// ---------- El widget ----------

pub struct Orbita {
    pub nodo: Lienzo,
    estado: Rc<RefCell<Estado>>,
}

impl Orbita {
    pub fn nueva() -> Orbita {
        let estado = Rc::new(RefCell::new(Estado::nuevo()));
        let (suyo, guardado) = (estado.clone(), RefCell::new(Guardado::default()));
        let nodo = Lienzo::nuevo(320, 232, move |este, foto, ancho, alto| {
            pintar(&suyo.borrow(), &mut guardado.borrow_mut(), este, foto, ancho.max(1.0), alto.max(1.0))
        });
        nodo.set_hexpand(true);
        nodo.set_can_target(true);
        nodo.set_cursor_from_name(Some("grab"));
        nodo.set_accessible_role(gtk::AccessibleRole::Img);
        // Unas 30 veces por segundo, vaya a lo que vaya la pantalla, o 12 en calma: lo que cuesta no es dibujar esto, sino
        // que GTK repinte la ventana.
        let (suyo, este, desde) = (estado.clone(), nodo.downgrade(), Cell::new(0.0));
        dar_cuerda(&nodo, move |paso| {
            let Some(este) = este.upgrade() else { return };
            match paso {
                Some(paso) => suyo.borrow_mut().pasar(paso.min(0.1)),
                None => suyo.borrow_mut().asentar(),
            }
            desde.set(desde.get() + paso.unwrap_or(1.0));
            if desde.get() > if suyo.borrow().en_calma() { 0.080 } else { 0.030 } {
                desde.set(0.0);
                este.queue_draw();
            }
        });
        let orbita = Orbita { nodo, estado };
        orbita.dejar_girar();
        orbita
    }

    /// Pide un cuadro; con «reducir movimiento», con todo ya en su sitio.
    fn repintar(nodo: &Lienzo, estado: &RefCell<Estado>) {
        if !con_movimiento(nodo) {
            estado.borrow_mut().asentar();
        }
        nodo.queue_draw();
    }

    /// Arrastrar la gira; con doble clic vuelve a verse de frente.
    fn dejar_girar(&self) {
        let al_girar = gtk::GestureDrag::new();
        let (suyo, este) = (self.estado.clone(), self.nodo.downgrade());
        al_girar.connect_drag_begin(move |_, _, _| {
            let mut estado = suyo.borrow_mut();
            estado.arrastre = Some((estado.azimut, estado.elevacion));
            este.upgrade().iter().for_each(|este| este.set_cursor_from_name(Some("grabbing")));
        });
        let (suyo, este) = (self.estado.clone(), self.nodo.downgrade());
        al_girar.connect_drag_update(move |_, dx, dy| {
            {
                let mut estado = suyo.borrow_mut();
                let Some((azimut, elevacion)) = estado.arrastre else { return };
                estado.azimut = azimut - dx as f32 * 0.006;
                estado.elevacion = (elevacion + dy as f32 * 0.005).clamp(0.16, 1.35);
            }
            este.upgrade().iter().for_each(|este| Self::repintar(este, &suyo));
        });
        let (suyo, este) = (self.estado.clone(), self.nodo.downgrade());
        al_girar.connect_drag_end(move |_, _, _| {
            suyo.borrow_mut().arrastre = None;
            este.upgrade().iter().for_each(|este| este.set_cursor_from_name(Some("grab")));
        });
        self.nodo.add_controller(al_girar);

        let dos_veces = gtk::GestureClick::new();
        let (suyo, este) = (self.estado.clone(), self.nodo.downgrade());
        dos_veces.connect_pressed(move |_, veces, _, _| {
            if veces == 2 {
                suyo.borrow_mut().recolocar();
                este.upgrade().iter().for_each(|este| Self::repintar(este, &suyo));
            }
        });
        self.nodo.add_controller(dos_veces);

        // La cámara se asoma un poco hacia el puntero.
        let encima = gtk::EventControllerMotion::new();
        let (suyo, este) = (self.estado.clone(), self.nodo.downgrade());
        encima.connect_motion(move |_, x, y| {
            let Some(este) = este.upgrade() else { return };
            let parte = |lugar: f64, lado: i32| (lugar / lado.max(1) as f64 - 0.5) as f32;
            suyo.borrow_mut().puntero = Some((parte(x, este.width()), parte(y, este.height())));
        });
        let suyo = self.estado.clone();
        encima.connect_leave(move |_| suyo.borrow_mut().puntero = None);
        self.nodo.add_controller(encima);
    }

    pub fn poner(&self, vivo: Option<&Vivo>, otra_sesion: bool) {
        if otra_sesion {
            self.estado.replace(Estado::nuevo());
        }
        self.estado.borrow_mut().poner(vivo);
        Self::repintar(&self.nodo, &self.estado);
        let contexto = vivo.and_then(|vivo| vivo.contexto.map(|contexto| (contexto, vivo.aviso)));
        let partes = contexto.map_or_else(
            || t("Sesión sin turnos todavía"),
            |(contexto, aviso)| {
                let tiene = t_con("{n} tokens de contexto", &[("n", &cifra(contexto))]);
                format!("{tiene}, {}", t_con("aviso a los {tokens}", &[("tokens", &en_miles(aviso))]))
            },
        );
        let dicho = t_con(
            "Órbita en vivo. {partes}. El aro es el contexto, las lunas son los archivos y los rombos, las skills.",
            &[("partes", &partes)],
        );
        self.nodo.update_property(&[gtk::accessible::Property::Label(&dicho)]);
    }
}

#[cfg(test)]
mod pruebas {
    use super::*;
    use serde_json::json;

    const HUECO: (f32, f32) = (360.0, 226.0); // el de la maqueta

    fn vivo(contexto: u64, archivos: &[(&str, &str, bool)], skills: &[&str]) -> Vivo {
        let archivos: Vec<_> = archivos
            .iter()
            .map(|(ruta, estado, ahora)| json!({ "ruta": ruta, "estado": estado, "veces": 1, "ahora": ahora, "accion": "editando", "ultimo": 1.0 }))
            .collect();
        let usadas: Vec<_> =
            skills.iter().map(|nombre| json!({ "nombre": nombre, "veces": 1, "ahora": false, "ultimo": 1.0 })).collect();
        serde_json::from_value(json!({
            "sesion": "s", "trabajando": true, "contexto": contexto, "aviso": 150_000, "aumento": null, "modelo": null, "rama": null,
            "skills": { "usadas": usadas, "otras": [], "cargadas": 0 },
            "archivos": { "lista": archivos, "editados": 0, "leidos": 0 },
        }))
        .unwrap()
    }

    fn correr(estado: &mut Estado, segundos: f32) {
        (0..(segundos * 30.0) as usize).for_each(|_| estado.pasar(1.0 / 30.0));
    }

    fn de_frente(vivo: &Vivo) -> Estado {
        let mut estado = Estado::nuevo();
        estado.poner(Some(vivo));
        estado.asentar();
        estado
    }

    fn luna<'a>(estado: &'a Estado, clave: &str) -> &'a Satelite {
        estado.lunas.iter().find(|luna| luna.clave == clave && !luna.se_va).unwrap()
    }

    #[test]
    fn de_frente_se_ve_como_la_maqueta() {
        let estado = de_frente(&vivo(75_000, &[("a.rs", "editado", false), ("b.rs", "leido", false)], &["x"]));
        let (ancho, alto) = HUECO;
        let camara = estado.camara(ancho, alto);
        let (cx, cy, unidad) = camara.a_pantalla([0.0; 3]);
        assert!((cx - 180.0).abs() < 0.01 && (cy - 118.0).abs() < 0.6, "{cx},{cy}");
        assert!((unidad - 33.0).abs() < 0.01, "{unidad}");
        // La órbita de las lunas, una elipse de 132 × 64 ladeada diez grados: la derecha, arriba.
        let en = |grados: f32| {
            let (x, y, _) = camara.a_pantalla(en_el_plano(PLANO_DE_LUNAS, R_LUNAS, grados.to_radians()));
            (x - cx, y - cy)
        };
        let (derecha, delante, detras) = (en(0.0), en(90.0), en(270.0));
        assert!((derecha.0.hypot(derecha.1) - 132.0).abs() < 2.5, "{derecha:?}");
        assert!((derecha.1.atan2(derecha.0).to_degrees() - 9.0).abs() < 2.0, "{derecha:?}");
        let medio = (detras.1 - delante.1) / 2.0;
        assert!((medio - 64.0).abs() < 2.5, "{medio}");
        // Lo editado, delante y más abajo que el planeta; lo leído, detrás.
        let (a, b) = (estado.ver(&camara, alto, luna(&estado, "a.rs")), estado.ver(&camara, alto, luna(&estado, "b.rs")));
        assert!(!a.detras && a.y > alto - cy && b.detras && b.y < alto - cy, "{a:?} {b:?}");
        assert!((4.2..5.0).contains(&a.radio) && (3.4..3.9).contains(&b.radio), "{a:?} {b:?}");
        assert!((estado.lleno - 0.375).abs() < 1e-3); // medio umbral
    }

    #[test]
    fn una_luna_que_pasa_a_editada_viaja_a_su_sitio_sin_rehacerse() {
        let mut estado = de_frente(&vivo(1, &[("a.rs", "editado", false), ("b.rs", "leido", false)], &[]));
        let antes = luna(&estado, "b.rs").angulo;
        estado.poner(Some(&vivo(1, &[("b.rs", "editado", true), ("a.rs", "editado", false)], &[])));
        assert_eq!((estado.lunas.len(), luna(&estado, "b.rs").angulo), (2, antes));
        assert_eq!(luna(&estado, "b.rs").casilla, 1, "en el sitio de la otra");
        correr(&mut estado, 0.2);
        let camino = luna(&estado, "b.rs").angulo;
        assert!(camino != antes && (camino - luna(&estado, "b.rs").destino()).abs() > 0.3, "ha saltado");
        correr(&mut estado, 5.0);
        let suya = luna(&estado, "b.rs");
        assert!(((suya.angulo - suya.destino()) / TAU).fract().abs() < 0.01, "{} {}", suya.angulo, suya.destino());
        assert!(suya.pulso > 0.99 && suya.escala > 0.99);
    }

    #[test]
    fn el_que_llega_no_se_pone_encima_de_otro_aunque_esten_todos_los_sitios() {
        let mut estado = de_frente(&vivo(1, &[], &["a", "b", "c", "d", "e", "f"]));
        estado.poner(Some(&vivo(1, &[], &["g", "a", "b", "c", "d", "e"])));
        let quedan: Vec<_> = estado.rombos.iter().filter(|rombo| !rombo.se_va).collect();
        let mut casillas: Vec<_> = quedan.iter().map(|rombo| rombo.casilla).collect();
        casillas.sort();
        assert_eq!(casillas, [0, 1, 2, 3, 4, 5]);
        assert_eq!(estado.rombos.len(), 7, "el que se va, se apaga antes");
        correr(&mut estado, 2.0);
        assert_eq!(estado.rombos.len(), 6);
    }

    #[test]
    fn no_hay_mas_de_doce_lunas_ni_de_seis_rombos() {
        let rutas: Vec<String> = (0..20).map(|n| format!("src/{n}.rs")).collect();
        let archivos: Vec<_> = rutas.iter().map(|ruta| (ruta.as_str(), "editado", false)).collect();
        let skills: Vec<_> = rutas.iter().map(String::as_str).collect();
        let estado = de_frente(&vivo(1, &archivos, &skills));
        assert_eq!((estado.lunas.len(), estado.rombos.len()), (12, 6));
        let mut casillas: Vec<_> = estado.lunas.iter().map(|luna| luna.casilla).collect();
        casillas.sort();
        assert_eq!(casillas, (0..12).collect::<Vec<_>>());
    }

    #[test]
    fn la_camara_llega_de_lejos_y_los_rotulos_esperan() {
        let mut estado = Estado::nuevo();
        estado.poner(Some(&vivo(300_000, &[("a.rs", "editado", false)], &[])));
        correr(&mut estado, 0.4);
        assert!(estado.mirada.entrada > 1.3 && estado.rotulos < 0.02);
        correr(&mut estado, 4.0);
        assert!(estado.mirada.entrada < 1.01 && estado.rotulos > 0.99);
        assert!(estado.lleno > 0.99 && estado.lleno <= 1.0, "pasa del aro: {}", estado.lleno);
    }

    #[test]
    fn esta_en_calma_cuando_ya_no_pasa_nada() {
        let mut estado = Estado::nuevo();
        estado.poner(Some(&vivo(75_000, &[("a.rs", "editado", false), ("b.rs", "leido", false)], &["x"])));
        correr(&mut estado, 0.5);
        assert!(!estado.en_calma(), "aún está llegando");
        // Y lo sigue estando en cualquier punto del vaivén.
        correr(&mut estado, 6.0);
        (0..400).for_each(|n| {
            estado.pasar(0.1);
            assert!(estado.en_calma(), "{n}: {}", estado.mirada.azimut);
        });
        for (archivos, contexto) in [
            ([("a.rs", "editado", true), ("b.rs", "leido", false)], 75_000), // se toca
            ([("a.rs", "editado", false), ("b.rs", "editado", false)], 75_000), // viaja
            ([("a.rs", "editado", false), ("c.rs", "leido", false)], 75_000), // llega una y se va otra
            ([("a.rs", "editado", false), ("b.rs", "leido", false)], 90_000), // crece el contexto
        ] {
            let mut otro = de_frente(&vivo(75_000, &[("a.rs", "editado", false), ("b.rs", "leido", false)], &["x"]));
            assert!(otro.en_calma());
            otro.poner(Some(&vivo(contexto, &archivos, &["x"])));
            assert!(!otro.en_calma(), "{archivos:?} {contexto}");
        }
        estado.arrastre = Some((0.0, 0.0));
        assert!(!estado.en_calma());
    }

    #[test]
    fn con_reducir_movimiento_no_cambia_nada_entre_dos_cuadros() {
        let suyo = vivo(75_000, &[("a.rs", "editado", true), ("b.rs", "leido", false)], &["x"]);
        let mut estado = Estado::nuevo();
        estado.poner(Some(&suyo));
        estado.asentar();
        let foto = |estado: &Estado| {
            let camara = estado.camara(HUECO.0, HUECO.1);
            let vistos = estado.lunas.iter().chain(&estado.rombos).map(|suyo| estado.ver(&camara, HUECO.1, suyo));
            format!("{:?} {} {}", vistos.collect::<Vec<_>>(), estado.lleno, estado.rotulos)
        };
        let antes = foto(&estado);
        estado.asentar();
        assert_eq!(foto(&estado), antes);
        assert!(estado.lunas[0].escala > 0.999 && estado.rotulos == 1.0, "no está en su sitio");
        // Y con movimiento sí se mecen.
        correr(&mut estado, 1.0);
        assert_ne!(foto(&estado), antes);
    }

    #[test]
    fn ningun_rotulo_pisa_al_planeta_ni_a_otro_ni_a_un_satelite_ajeno() {
        let rutas: Vec<String> = (0..12).map(|n| format!("src/un-nombre-{n}.rs")).collect();
        let estados = ["editado", "leido", "creado"];
        let archivos: Vec<_> = rutas.iter().enumerate().map(|(n, ruta)| (ruta.as_str(), estados[n % 3], n < 2)).collect();
        let mut estado = de_frente(&vivo(1, &archivos, &["una", "otra:skill", "tres", "cuatro"]));
        let (ancho, alto) = HUECO;
        let mut puestos = 0;
        for paso in 0..80 {
            (estado.azimut, estado.elevacion) = (paso as f32 * 0.4, 0.16 + (paso % 9) as f32 * 0.14);
            estado.asentar();
            let camara = estado.camara(ancho, alto);
            let (cx, cy, unidad) = camara.a_pantalla([0.0; 3]);
            let (cy, zona) = (alto - cy, unidad * (R_ARO + GROSOR_DEL_ARO));
            let lunas = estado.lunas.iter().enumerate().map(|(i, suyo)| (false, i, estado.ver(&camara, alto, suyo)));
            let rombos = estado.rombos.iter().enumerate().map(|(i, suyo)| (true, i, estado.ver(&camara, alto, suyo)));
            let vistos: Vec<_> = lunas.chain(rombos).collect();
            let ocupado = Ocupado { ancho, alto, planeta: (cx, cy), zona, discos: vistos.clone(), cajas: vec![] };
            let hechos = rotular(&estado, ocupado, &vistos, |suyo| (6.5 * suyo.nombre.len() as f32, 14.0));
            puestos += hechos.len();
            for (i, Rotulo { skill, cual, caja: [x, y, w, h] }) in hechos.iter().enumerate() {
                assert!(*x >= 0.0 && *y >= 0.0 && x + w <= ancho && y + h <= alto, "{paso}: se sale");
                let cerca = |px: f32, py: f32| (px - px.clamp(*x, x + w)).hypot(py - py.clamp(*y, y + h));
                assert!(cerca(cx, cy) >= zona, "{paso}: pisa el planeta");
                for (de, n, d) in vistos.iter().filter(|(de, n, _)| (de, n) != (skill, cual)) {
                    assert!(cerca(d.x, d.y) >= d.radio, "{paso}: pisa a {de} {n}");
                }
                for Rotulo { caja: [ox, oy, ow, oh], .. } in &hechos[..i] {
                    assert!(x + w <= *ox || ox + ow <= *x || y + h <= *oy || oy + oh <= *y, "{paso}: se pisan");
                }
            }
        }
        assert!(puestos > 80 * 3, "casi no se pone ninguno: {puestos}");
    }
}
