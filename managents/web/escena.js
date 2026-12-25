// La bóveda celeste: el proyecto es un astro y sus sesiones son planetas que lo orbitan.
//   distancia al centro = contexto que arrastra la sesión (escala de raíz cuadrada)
//   cinturón dorado     = umbral a partir del cual conviene abrir una sesión nueva
//   tamaño              = coste de la sesión (las de más de 100 $ llevan anillos)
//   color               = tonos de mar si es ligera, de brasa si pasa del umbral
//   halo verde          = la sesión está abierta en el panel
//   fijación dorada     = la sesión elegida, en la escena o en la lista
// En el modo sesión la cámara vuela hasta el planeta de la sesión que se está viendo y lo demás
// se apaga: queda la órbita en vivo, dibujada como en la maqueta (fondo liso, formas planas).
//   aro                 = contexto del último turno, con la marca del umbral
//   lunas               = archivos que ha tocado (oro y delante, editado; azul y detrás, leído;
//                         late la que se toca ahora)
//   rombos              = skills que ha usado
// Todo el relieve (astro, planetas, nebulosa) se genera con sombreadores: no hay imágenes.

import * as THREE from './vendor/three.module.js';
import { ACCIONES, t, enMilesConDecimal as conDecimal, enDolares } from './idioma.js';
import { EffectComposer } from './vendor/addons/postprocessing/EffectComposer.js';
import { RenderPass } from './vendor/addons/postprocessing/RenderPass.js';
import { UnrealBloomPass } from './vendor/addons/postprocessing/UnrealBloomPass.js';
import { OutputPass } from './vendor/addons/postprocessing/OutputPass.js';

const ORO = 0xf2c14e;
// Todos los astros son soles: cada proyecto lleva un tono entre el amarillo y el naranja.
const ASTROS = ['#ffc24d', '#ffb03b', '#ff9f38', '#ffcc5e', '#ffa648'];
// Cada paleta: fondo, tono medio y luces.
const PALETAS = {
  ligera: [['#0b3a47', '#2fa39a', '#c4f7ea'], ['#0c3550', '#38a9c4', '#d0f4ff'], ['#0d4636', '#5cc8b8', '#e6fff5']],
  pesada: [['#4a1208', '#e2542f', '#ffc79e'], ['#45101f', '#e0456a', '#ffc0ad'], ['#4a2606', '#f0862e', '#ffe2a8']],
  vacia: [['#262b40', '#6c7594', '#c6ccdf']],
};

const R_MIN = 3.9;
const R_MAX = 13.5;
const TAU = Math.PI * 2;
const CAMPO = 42;
const COSTE_CON_ANILLOS = 100;
const RADIO_ASTRO = 1.2;
const LADO_CORONA = 8;

// Órbita en vivo. Las medidas salen de la maqueta: un hueco de 360 × 226 con el planeta, de
// radio 33, en el centro. Aquí van en radios del planeta.
const R_ARO = 45 / 33;
const GROSOR_ARO = 3 / 33;
const R_HALO = 62 / 33;
const R_LUNAS = 132 / 33;
const R_SKILLS = 152 / 33;
const MEDIO_ANCHO_VIVO = 180 / 33; // lo que tiene que caber en el hueco, a cada lado del planeta
const MEDIO_ALTO_VIVO = 113 / 33;
const CAMPO_VIVO = 12; // un campo estrecho: poca perspectiva, como el dibujo de la maqueta
const SUBIDA_VIVA = 0.16; // lo que sube el planeta sobre el centro del hueco
const ELEVACION_VIVA = 0.513; // con ella la órbita de las lunas se ve como una elipse de 132 × 64
const LUNAS = 12; // archivos a la vista: los más recientes
const ROMBOS = 6;
const ROTULOS_DE_LUNA = 6;
const UMBRAL_EN_EL_ARO = 0.75; // el aro lleno son 4/3 del umbral: la marca cae a las nueve
const TAMANO_LUNA = { editado: 0.128, leido: 0.118 }; // en pantalla, 4,6 y 3,6 de la maqueta: las de delante se ven mayores
const LUNA_DE_AHORA = 1.31; // lo que crece la que se toca ahora
const TAMANO_ROMBO = 0.148;
// Sitios de cada órbita, en grados sobre su plano: 0 a la derecha, 90 hacia la cámara. Los
// editados van delante y los leídos detrás; los primeros de cada lista son los de la maqueta.
const SITIOS = {
  delante: [40, 100, 150, 70, 125, 15, 55, 85, 112, 138, 165, 27],
  detras: [260, 215, 310, 237, 285, 335, 200, 248, 272, 298, 322, 226],
  skills: [20, 175, 340, 200, 0, 155],
};
// Las dos órbitas van ladeadas diez grados (la derecha, arriba), y la de las skills, algo más
// de cara: son las normales de sus planos con la cámara mirando desde +Z.
const NORMAL_DE_LUNAS = [-0.1519, 0.9884, 0];
const NORMAL_DE_SKILLS = [-0.1432, 0.9852, 0.0945];
// Colores de la maqueta, tal cual (sin pasar a lineal: en la órbita se pinta como en CSS).
const tinte = (hex) => new THREE.Color().setHex(hex, THREE.LinearSRGBColorSpace);

function semillaDe(texto) {
  let valor = 2166136261;
  for (let i = 0; i < texto.length; i += 1) valor = Math.imul(valor ^ texto.charCodeAt(i), 16777619);
  return valor >>> 0;
}

export function colorDeProyecto(nombre) {
  return ASTROS[semillaDe(nombre) % ASTROS.length];
}

// Generador con semilla: el cielo es el mismo en cada arranque.
function azar(semilla) {
  let s = semilla >>> 0;
  return () => {
    s = (s + 0x6d2b79f5) >>> 0;
    let t = s;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

// ---------- Sombreadores ----------

const RUIDO = `
  float hash(vec3 p) {
    p = fract(p * 0.3183099 + 0.1);
    p *= 17.0;
    return fract(p.x * p.y * p.z * (p.x + p.y + p.z));
  }
  float noise(vec3 x) {
    vec3 i = floor(x);
    vec3 f = fract(x);
    f = f * f * (3.0 - 2.0 * f);
    return mix(
      mix(mix(hash(i), hash(i + vec3(1.0, 0.0, 0.0)), f.x), mix(hash(i + vec3(0.0, 1.0, 0.0)), hash(i + vec3(1.0, 1.0, 0.0)), f.x), f.y),
      mix(mix(hash(i + vec3(0.0, 0.0, 1.0)), hash(i + vec3(1.0, 0.0, 1.0)), f.x), mix(hash(i + vec3(0.0, 1.0, 1.0)), hash(i + vec3(1.0, 1.0, 1.0)), f.x), f.y),
      f.z);
  }
  float fbm(vec3 p) {
    float amplitud = 0.5;
    float suma = 0.0;
    for (int i = 0; i < 5; i++) {
      suma += amplitud * noise(p);
      p = p * 2.03 + vec3(1.7, 9.2, 4.1);
      amplitud *= 0.5;
    }
    return suma;
  }
`;

// Nebulosa: se pinta una sola vez sobre una textura y luego solo se muestra.
const FRAGMENTO_NEBULOSA = `${RUIDO}
  varying vec2 vUv;
  void main() {
    float phi = vUv.x * 6.28318530718;
    float theta = (1.0 - vUv.y) * 3.14159265359;
    vec3 d = vec3(-cos(phi) * sin(theta), cos(theta), sin(phi) * sin(theta));

    float banda = exp(-d.y * d.y * 7.0);
    float nubes = fbm(d * 2.4 + 3.0);
    float detalle = fbm(d * 6.5 + 11.0);
    float densidad = smoothstep(0.42, 1.05, nubes * 0.8 + banda * 0.5 + detalle * 0.22);

    vec3 indigo = vec3(0.035, 0.06, 0.26);
    vec3 violeta = vec3(0.24, 0.07, 0.36);
    vec3 turquesa = vec3(0.02, 0.24, 0.3);
    vec3 rosa = vec3(0.36, 0.08, 0.2);
    vec3 color = mix(indigo, violeta, smoothstep(0.32, 0.68, fbm(d * 1.3 + 20.0)));
    color = mix(color, turquesa, smoothstep(0.5, 0.82, fbm(d * 1.8 - 7.0)) * 0.75);
    color = mix(color, rosa, smoothstep(0.62, 0.9, fbm(d * 2.2 + 40.0)) * 0.5 * banda);

    float polvo = smoothstep(0.48, 0.74, fbm(d * 4.6 + 60.0)) * banda;
    vec3 fondo = vec3(0.0015, 0.003, 0.011) + vec3(0.004, 0.006, 0.022) * banda;
    vec3 total = fondo + color * densidad * densidad * (0.34 + 0.62 * banda) * (1.0 - 0.7 * polvo);
    gl_FragColor = vec4(total, 1.0);
  }
`;

const ESTRELLAS = {
  vertexShader: `
    attribute vec3 aColor;
    attribute float aTam;
    attribute float aFase;
    uniform float uTiempo;
    uniform float uEscala;
    varying vec3 vColor;
    void main() {
      float parpadeo = 0.74 + 0.26 * sin(uTiempo * (0.5 + aFase * 1.9) + aFase * 43.0);
      vColor = aColor * parpadeo;
      gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      gl_PointSize = aTam * uEscala * (0.85 + 0.15 * parpadeo);
    }`,
  fragmentShader: `
    varying vec3 vColor;
    void main() {
      float r = length(gl_PointCoord - 0.5);
      float a = smoothstep(0.5, 0.0, r);
      gl_FragColor = vec4(vColor, a * a);
    }`,
};

const VERTICE_ASTRO = `
  varying vec3 vObj;
  varying vec3 vNormalV;
  varying vec3 vPosV;
  void main() {
    vObj = position;
    vec4 mv = modelViewMatrix * vec4(position, 1.0);
    vPosV = mv.xyz;
    vNormalV = normalize(normalMatrix * normal);
    gl_Position = projectionMatrix * mv;
  }
`;

// Superficie del astro: granulación en movimiento, de brasa en lo hondo a amarillo encendido
// en las crestas, y un borde que se oscurece hacia el naranja como el de un sol.
const FRAGMENTO_ASTRO = `${RUIDO}
  uniform float uTiempo;
  uniform vec3 uColor;
  varying vec3 vObj;
  varying vec3 vNormalV;
  varying vec3 vPosV;
  void main() {
    vec3 p = normalize(vObj);
    float t = uTiempo * 0.09;
    float grande = fbm(p * 3.0 + vec3(t, -t * 0.6, t * 0.4));
    float fino = fbm(p * 9.5 + vec3(-t * 1.6, t, 0.0));
    float celdas = smoothstep(0.3, 0.8, grande * 0.62 + fino * 0.5);
    float centro = max(dot(normalize(vNormalV), normalize(-vPosV)), 0.0);
    vec3 hondo = uColor * vec3(0.8, 0.42, 0.3);
    vec3 cresta = mix(uColor, vec3(1.0, 0.86, 0.34), 0.6);
    vec3 color = mix(hondo, cresta, celdas) * (0.8 + 0.75 * celdas);
    color *= mix(vec3(0.78, 0.52, 0.38), vec3(1.0), pow(centro, 0.55));
    gl_FragColor = vec4(color, 1.0);
  }
`;

// Corona: un plano que mira siempre a la cámara, con una capa fina y pareja de brillo pegada
// al limbo. vPlano va en unidades de la escena: el limbo queda a RADIO_ASTRO del centro.
const FRAGMENTO_CORONA = `
  uniform float uTiempo;
  uniform vec3 uColor;
  varying vec2 vPlano;
  void main() {
    float r = length(vPlano);
    float d = max(r - ${RADIO_ASTRO.toFixed(2)}, 0.0);
    // La capa, apretada contra el limbo, y debajo un velo muy tenue que la funde con el cielo.
    float brillo = 0.55 * exp(-d * 5.0) + 0.08 * exp(-d * 1.3);
    brillo *= 1.0 + 0.04 * sin(uTiempo * 0.8);
    brillo *= smoothstep(${(LADO_CORONA / 2).toFixed(2)}, ${(LADO_CORONA * 0.4).toFixed(2)}, r);
    vec3 color = mix(mix(uColor, vec3(1.0, 0.86, 0.34), 0.5), uColor, smoothstep(0.0, 0.5, d));
    gl_FragColor = vec4(color * brillo, 1.0);
  }
`;

// La fijación del planeta elegido, dibujada en píxeles para que se lea igual de bien a cualquier distancia:
// un aro con su resplandor, cuatro arcos gruesos con una punta que señala al planeta, un cerco de rayas que
// gira al revés y una onda que sale del aro. Por detrás, un velo oscuro la separa del cielo.
const LADO_FIJACION = 2.6; // medio lado del cartel, en radios del aro
const FRAGMENTO_FIJACION = `
  uniform float uAro;
  uniform float uGiro;
  uniform float uOnda;
  uniform float uFuerza;
  uniform float uDestello;
  uniform vec3 uColor;
  varying vec2 vPlano;
  float banda(float d, float medio) { return 1.0 - smoothstep(medio - 0.6, medio + 0.6, abs(d)); }
  void main() {
    vec2 p = vPlano * uAro;
    float r = length(p);
    float a = atan(p.y, p.x);
    // Distancia al centro del arco más cercano, en radianes: hay cuatro.
    float cuarto = ${(Math.PI / 2).toFixed(6)};
    float enArco = abs(mod(a - uGiro + cuarto * 0.5, cuarto) - cuarto * 0.5);
    float aro = banda(r - uAro, 1.0);
    float arcos = banda(r - uAro - 6.0, 2.4) * (1.0 - smoothstep(0.40, 0.44, enArco));
    float alto = r - (uAro - 9.0);
    float puntas = step(0.0, alto) * step(alto, 9.0) * (1.0 - smoothstep(-0.7, 0.7, enArco * r - alto * 0.55));
    float raya = ${(Math.PI / 24).toFixed(6)};
    float rayas = banda(r - uAro - 13.0, 0.8) * step(mod(a + uGiro * 0.6, raya * 2.0), raya) * 0.7;
    float onda = banda(r - uAro * (1.0 + uOnda * 1.3), 1.2) * (1.0 - uOnda) * step(0.001, uOnda);
    float brillo = 0.26 * exp(-abs(r - uAro - 3.0) / 6.0);
    float trazo = max(max(max(aro, arcos), max(puntas, rayas)), onda * 0.8);
    float velo = 0.5 * exp(-pow((r - uAro - 3.0) / 13.0, 2.0));
    float luz = max(trazo, brillo);
    vec3 color = mix(uColor, vec3(1.0, 0.95, 0.8), uDestello * 0.5) * (1.35 + 0.35 * uDestello) * luz;
    float alfa = max(luz, velo) * uFuerza;
    gl_FragColor = vec4(color * uFuerza, alfa);
  }
`;

const VERTICE_PLANETA = `
  varying vec3 vObj;
  varying vec3 vNormalM;
  varying vec3 vMundo;
  void main() {
    vObj = position;
    vec4 mundo = modelMatrix * vec4(position, 1.0);
    vMundo = mundo.xyz;
    vNormalM = normalize(mat3(modelMatrix) * normal);
    gl_Position = projectionMatrix * viewMatrix * mundo;
  }
`;

// Tres clases de planeta según uTipo: gaseoso con bandas, rocoso con mares y nubes, helado.
const FRAGMENTO_PLANETA = `${RUIDO}
  uniform vec3 uA;
  uniform vec3 uB;
  uniform vec3 uC;
  uniform vec3 uAstro;
  uniform float uSemilla;
  uniform float uTipo;
  uniform float uTiempo;
  uniform float uRealce;
  uniform float uAtenuado;
  varying vec3 vObj;
  varying vec3 vNormalM;
  varying vec3 vMundo;
  void main() {
    vec3 p = normalize(vObj);
    vec3 s = p + uSemilla;
    vec3 base;
    if (uTipo < 0.5) {
      float turbulencia = fbm(s * 2.2 + vec3(0.0, 0.0, uTiempo * 0.015));
      float bandas = sin(p.y * 10.0 + turbulencia * 5.0) * 0.5 + 0.5;
      float hilos = fbm(vec3(s.x * 2.6, s.y * 15.0, s.z * 2.6));
      float v = mix(bandas, hilos, 0.38);
      base = mix(uA, uB, smoothstep(0.15, 0.7, v));
      base = mix(base, uC, smoothstep(0.68, 0.95, v) * 0.85);
      float tormenta = smoothstep(0.3, 0.02, distance(p, normalize(vec3(0.62, -0.28, 0.73))));
      base = mix(base, uC, tormenta * 0.75);
    } else if (uTipo < 1.5) {
      float relieve = fbm(s * 2.5);
      float costa = smoothstep(0.47, 0.53, relieve);
      vec3 mar = mix(uA * 0.6, uA * 1.25, fbm(s * 7.0));
      vec3 tierra = mix(uB, uC, smoothstep(0.52, 0.8, relieve));
      base = mix(mar, tierra, costa);
      float nubes = smoothstep(0.52, 0.76, fbm(s * 3.6 + vec3(uTiempo * 0.02, 0.0, 0.0)));
      base = mix(base, vec3(0.96), nubes * 0.6);
    } else {
      float vetas = abs(fbm(s * 3.2) - 0.5) * 2.0;
      base = mix(uC, uB, smoothstep(0.0, 0.45, vetas));
      base = mix(base, uA, smoothstep(0.5, 0.85, fbm(s * 8.5)) * 0.65);
    }

    vec3 n = normalize(vNormalM);
    vec3 luz = normalize(-vMundo);
    vec3 vista = normalize(cameraPosition - vMundo);
    float dia = smoothstep(-0.2, 0.7, dot(n, luz));
    float limbo = pow(1.0 - max(dot(n, vista), 0.0), 2.6);
    vec3 color = base * (0.16 + 1.2 * dia) * mix(vec3(1.0), uAstro, 0.22);
    color += uB * limbo * (0.45 + 1.1 * dia);
    color += base * uRealce * 0.6;
    gl_FragColor = vec4(color * (1.0 - 0.82 * uAtenuado), 1.0);
  }
`;

// ----- Órbita en vivo -----
// Se pinta con los colores de la maqueta tal cual y se mezcla como en CSS: mientras dura, la
// escena no pasa a lineal ni lleva tono de película (ver `cuadro`).

// Fondo del hueco: el del panel, con el resplandor azul del centro.
const FONDO_VIVO = {
  vertexShader: 'varying vec2 vUv; void main() { vUv = uv; gl_Position = vec4(position.xy, 1.0, 1.0); }',
  fragmentShader: `
    uniform vec3 uBase;
    uniform vec3 uLuz;
    varying vec2 vUv;
    void main() {
      float d = length((vUv - 0.5) / vec2(0.6, 0.7));
      float a = 0.55 * clamp(1.0 - d / 0.75, 0.0, 1.0);
      // Un grano mínimo, para que un degradado tan oscuro no haga escalones.
      float grano = fract(sin(dot(gl_FragCoord.xy, vec2(12.9898, 78.233))) * 43758.5453) - 0.5;
      gl_FragColor = vec4(mix(uBase, uLuz, a) + grano / 255.0, 1.0);
    }`,
};

// Cartel: un plano que siempre da la cara a la cámara, del tamaño que diga la escala de su malla.
const CARTEL = `
  varying vec2 vPlano;
  void main() {
    vPlano = position.xy;
    vec4 centro = modelViewMatrix * vec4(0.0, 0.0, 0.0, 1.0);
    gl_Position = projectionMatrix * (centro + vec4(position.xy * length(modelMatrix[0].xyz), 0.0, 0.0));
  }
`;

// El planeta de la sesión con su halo y el aro del contexto, todo en un cartel y en radios del
// planeta. El aro se llena desde arriba, en el sentido de las agujas; la raya es el umbral.
const ASTRO_VIVO = {
  vertexShader: CARTEL,
  fragmentShader: `${RUIDO}
    uniform float uFraccion;
    uniform float uUmbral;
    uniform float uGiro;
    uniform mat3 uVista;
    uniform vec3 uLuces;
    uniform vec3 uMedio;
    uniform vec3 uFondo;
    uniform vec3 uHalo;
    uniform vec3 uPista;
    uniform vec3 uLleno;
    uniform vec3 uPasado;
    uniform vec3 uMarca;
    varying vec2 vPlano;
    const float TAU = 6.2831853;
    const float RADIO = ${R_ARO.toFixed(4)};
    const float MEDIO = ${(GROSOR_ARO / 2).toFixed(4)};

    // Una capa encima de lo que ya hay, con el color multiplicado por su opacidad.
    vec4 sobre(vec4 fondo, vec3 color, float alfa) {
      return vec4(color * alfa, alfa) + fondo * (1.0 - alfa);
    }
    float campana(float x) { return 1.0 / (1.0 + exp(-1.702 * x)); }

    void main() {
      vec2 p = vPlano;
      float r = length(p);
      float px = fwidth(p.x) + 0.00001;
      vec4 total = vec4(0.0);

      // Halo: nace en el borde del planeta y se apaga hacia fuera.
      total = sobre(total, uHalo, 0.35 * clamp((${R_HALO.toFixed(4)} - r) / ${(R_HALO * 0.45).toFixed(4)}, 0.0, 1.0));

      // Planeta: una esfera lisa con la luz arriba a la izquierda, como el degradado de la maqueta.
      float disco = clamp((1.0 - r) / px + 0.5, 0.0, 1.0);
      if (disco > 0.0) {
        float t = length(p - vec2(-0.32, 0.40)) / 1.6;
        vec3 color = t < 0.45 ? mix(uLuces, uMedio, t / 0.45) : mix(uMedio, uFondo, clamp((t - 0.45) / 0.55, 0.0, 1.0));
        // Velos muy tenues que giran con él: se nota que es una esfera y no un disco.
        vec3 n = uVista * vec3(p, sqrt(max(0.0, 1.0 - r * r)));
        float c = cos(uGiro);
        float s = sin(uGiro);
        vec3 q = vec3(n.x * c - n.z * s, n.y, n.x * s + n.z * c);
        float velos = fbm(vec3(q.x * 1.7, q.y * 5.5, q.z * 1.7) + 4.0);
        color *= 1.0 + 0.16 * (velos - 0.5);
        total = sobre(total, color, disco);
      }

      // Aro: la pista entera y, encima, lo lleno, con las puntas redondas y su resplandor.
      float a = atan(p.x, p.y) / TAU;
      if (a < 0.0) a += 1.0;
      float pista = clamp((MEDIO - abs(r - RADIO)) / px + 0.5, 0.0, 1.0);
      total = sobre(total, uPista, 0.2 * pista);
      if (uFraccion > 0.0005) {
        float fin = uFraccion * TAU;
        float alPrincipio = distance(p, vec2(0.0, RADIO));
        float alFinal = distance(p, RADIO * vec2(sin(fin), cos(fin)));
        float d = a <= uFraccion ? abs(r - RADIO) : min(alPrincipio, alFinal);
        // Lo que pasa del umbral va de otro color; cada punta redonda, del color de su extremo.
        float donde = a <= uFraccion ? a : (alPrincipio < alFinal ? 0.0 : uFraccion);
        vec3 color = mix(uLleno, uPasado, smoothstep(uUmbral - 0.004, uUmbral + 0.004, donde));
        // El mismo desenfoque que la sombra de la maqueta: una campana de un grosor de aro.
        float resplandor = 0.8 * (campana((d + MEDIO) / (2.0 * MEDIO)) - campana((d - MEDIO) / (2.0 * MEDIO)));
        total = sobre(total, color, resplandor);
        total = sobre(total, color, clamp((MEDIO - d) / px + 0.5, 0.0, 1.0));
      }

      // Marca del umbral: una raya corta que cruza el aro.
      float giro = uUmbral * TAU;
      vec2 hacia = vec2(sin(giro), cos(giro));
      float largo = abs(dot(p, hacia) - ${((40 + 51) / 2 / 33).toFixed(4)}) - ${((51 - 40) / 2 / 33).toFixed(4)};
      float ancho = abs(dot(p, vec2(hacia.y, -hacia.x))) - ${(0.8 / 33).toFixed(4)};
      total = sobre(total, uMarca, clamp(-max(largo, ancho) / px + 0.5, 0.0, 1.0));

      gl_FragColor = total;
    }`,
};

// Luna, rombo u onda (la que suelta la luna que se toca ahora), según uForma: 0, 1 o 2.
const SATELITE = {
  vertexShader: CARTEL,
  fragmentShader: `
    uniform vec3 uColor;
    uniform float uOpacidad;
    uniform float uForma;
    uniform float uGrosor;
    varying vec2 vPlano;
    void main() {
      vec2 p = vPlano;
      float px = fwidth(p.x) + 0.00001;
      float r = length(p);
      float alfa;
      vec3 color = uColor;
      if (uForma < 0.5) {
        alfa = clamp((1.0 - r) / px + 0.5, 0.0, 1.0);
        // Una pizca de volumen: la misma luz que el planeta.
        vec3 n = vec3(p, sqrt(max(0.0, 1.0 - r * r)));
        color *= 0.9 + 0.14 * max(0.0, dot(n, normalize(vec3(-0.45, 0.55, 0.7))));
      } else if (uForma < 1.5) {
        alfa = clamp((1.0 - abs(p.x) - abs(p.y)) / (px * 1.4142) + 0.5, 0.0, 1.0);
      } else {
        alfa = clamp((uGrosor * 0.5 - abs(r - 1.0)) / px + 0.5, 0.0, 1.0);
      }
      gl_FragColor = vec4(min(color, vec3(1.0)), alfa * uOpacidad);
    }`,
};

// Línea de puntos de una órbita: una corona ancha de la que solo se pinta un hilo de un píxel.
const HILO_DE_ORBITA = {
  vertexShader: 'varying vec2 vPlano; void main() { vPlano = position.xy; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
  fragmentShader: `
    uniform vec3 uColor;
    uniform float uOpacidad;
    uniform float uRadio;
    uniform float uRayas;
    varying vec2 vPlano;
    void main() {
      float r = length(vPlano);
      float px = fwidth(r) + 0.00001;
      float hilo = clamp((0.5 * px - abs(r - uRadio)) / px + 0.5, 0.0, 1.0);
      float tramo = fract(atan(vPlano.y, vPlano.x) / 6.2831853 * uRayas);
      float raya = smoothstep(0.0, 0.06, tramo) * smoothstep(0.42, 0.34, tramo);
      gl_FragColor = vec4(uColor, uOpacidad * hilo * raya);
    }`,
};

// Atmósfera: una cáscara vista por dentro que solo brilla pegada al borde del planeta.
const ATMOSFERA = {
  vertexShader: `
    varying vec3 vNormalV;
    varying vec3 vPosV;
    void main() {
      vec4 mv = modelViewMatrix * vec4(position, 1.0);
      vPosV = mv.xyz;
      vNormalV = normalize(normalMatrix * normal);
      gl_Position = projectionMatrix * mv;
    }`,
  fragmentShader: `
    uniform vec3 uColor;
    uniform float uFuerza;
    varying vec3 vNormalV;
    varying vec3 vPosV;
    void main() {
      float d = dot(normalize(vNormalV), normalize(-vPosV));
      float k = clamp(-d / 0.5, 0.0, 1.0);
      float a = pow(k, 2.2) * uFuerza;
      gl_FragColor = vec4(uColor * a * 1.5, a);
    }`,
};

const ANILLOS = {
  vertexShader: `
    varying float vRadio;
    void main() {
      vRadio = length(position.xy);
      gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
    }`,
  fragmentShader: `${RUIDO}
    uniform vec3 uB;
    uniform vec3 uC;
    uniform float uSemilla;
    uniform float uAtenuado;
    varying float vRadio;
    void main() {
      float t = (vRadio - 1.5) / 0.95;
      float bandas = 0.6 * noise(vec3(vRadio * 20.0, uSemilla, 0.0)) + 0.4 * noise(vec3(vRadio * 57.0, uSemilla * 2.0, 1.0));
      float hueco = smoothstep(0.025, 0.06, abs(t - 0.58));
      float borde = smoothstep(0.0, 0.07, t) * smoothstep(1.0, 0.9, t);
      float a = borde * hueco * (0.3 + 0.7 * bandas);
      vec3 color = mix(uB, uC, bandas) * (0.6 + 0.5 * bandas);
      gl_FragColor = vec4(color, a * 0.9 * (1.0 - 0.85 * uAtenuado));
    }`,
};

// Estela: una cinta que nace detrás del planeta y da siempre la cara a la cámara. Sale casi
// blanca, toma el color del planeta y se enfría hacia el violeta mientras se deshilacha.
// La geometría solo lleva el largo (x, 0 en el planeta) y el lado (y): el arco se traza aquí.
const ESTELA = {
  vertexShader: `
    uniform float uRadio;
    uniform float uArco;
    uniform float uAncho;
    varying vec2 vCinta;
    void main() {
      float t = position.x;
      float angulo = -t * uArco;
      vec3 centro = vec3(cos(angulo), 0.0, sin(angulo)) * uRadio;
      vec3 avance = vec3(-sin(angulo), 0.0, cos(angulo));
      vec4 mv = modelViewMatrix * vec4(centro, 1.0);
      vec3 lateral = cross(normalize(mat3(modelViewMatrix) * avance), normalize(mv.xyz));
      lateral /= max(length(lateral), 0.0001);
      mv.xyz += lateral * position.y * uAncho * 0.5 * pow(1.0 - t, 0.6);
      vCinta = vec2(t, position.y);
      gl_Position = projectionMatrix * mv;
    }`,
  fragmentShader: `${RUIDO}
    uniform vec3 uCabeza;
    uniform vec3 uCuerpo;
    uniform vec3 uCola;
    uniform float uTiempo;
    uniform float uSemilla;
    uniform float uInicio;
    uniform float uFuerza;
    varying vec2 vCinta;
    void main() {
      // uInicio es el tramo que queda dentro del planeta: la estela asoma justo al salir de él.
      float nace = smoothstep(uInicio * 0.75, uInicio * 1.2, vCinta.x);
      float s = clamp((vCinta.x - uInicio) / (1.0 - uInicio), 0.0, 1.0);
      float lado = abs(vCinta.y);

      // A lo ancho: un hilo encendido por el centro y un velo que se deshace hacia el borde.
      float velo = pow(1.0 - lado * lado, 2.0);
      float hilo = exp(-lado * lado * 30.0);
      // Hebras largas que se quedan atrás al paso del planeta; hacia la cola quedan cada vez menos.
      float hebras = noise(vec3(vCinta.y * 3.0 + uSemilla, s * 3.5 - uTiempo * 0.14, uSemilla * 1.7));
      float deshecho = smoothstep(s * 0.55 - 0.2, s * 0.55 + 0.45, hebras);
      float brillo = nace * pow(1.0 - s, 1.5) * (0.5 * velo * deshecho + 0.3 * hilo * (1.0 - s));

      vec3 color = mix(uCabeza, uCuerpo, smoothstep(0.0, 0.22, s));
      color = mix(color, uCola, smoothstep(0.2, 0.85, s));
      gl_FragColor = vec4(color * brillo * uFuerza, 1.0);
    }`,
};

// Polvo dorado del cinturón del umbral: la posición sale del ángulo, el radio y el tiempo.
const POLVO = {
  vertexShader: `
    attribute float aAngulo;
    attribute float aDesvio;
    attribute float aAltura;
    attribute float aTam;
    attribute float aFase;
    uniform float uRadio;
    uniform float uTiempo;
    uniform float uEscala;
    varying float vBrillo;
    void main() {
      float angulo = aAngulo + uTiempo * 0.018 * (0.6 + aFase);
      float radio = uRadio + aDesvio;
      vec4 mv = modelViewMatrix * vec4(cos(angulo) * radio, aAltura, sin(angulo) * radio, 1.0);
      gl_Position = projectionMatrix * mv;
      vBrillo = 0.55 + 0.45 * sin(uTiempo * (0.8 + aFase * 2.6) + aFase * 51.0);
      gl_PointSize = aTam * uEscala * (48.0 / max(-mv.z, 1.0));
    }`,
  fragmentShader: `
    uniform vec3 uColor;
    varying float vBrillo;
    void main() {
      float r = length(gl_PointCoord - 0.5);
      float a = smoothstep(0.5, 0.0, r);
      gl_FragColor = vec4(uColor * vBrillo * 0.5, a * a);
    }`,
};

// ---------- Texturas pintadas en un lienzo ----------

function textura(pintar, ancho, alto = ancho) {
  const lienzo = document.createElement('canvas');
  lienzo.width = ancho;
  lienzo.height = alto;
  pintar(lienzo.getContext('2d'), ancho, alto);
  const resultado = new THREE.CanvasTexture(lienzo);
  resultado.colorSpace = THREE.SRGBColorSpace;
  return resultado;
}

// Halo de una sesión abierta: un aro difuso, sin muescas.
function texturaHalo() {
  return textura((g, n) => {
    const degradado = g.createRadialGradient(n / 2, n / 2, n * 0.26, n / 2, n / 2, n / 2);
    degradado.addColorStop(0, 'rgba(255,255,255,0)');
    degradado.addColorStop(0.45, 'rgba(255,255,255,0.9)');
    degradado.addColorStop(0.62, 'rgba(255,255,255,0.25)');
    degradado.addColorStop(1, 'rgba(255,255,255,0)');
    g.fillStyle = degradado;
    g.fillRect(0, 0, n, n);
  }, 256);
}

// Estrella fugaz: una raya que se apaga hacia la cola (a la izquierda).
function texturaFugaz() {
  return textura((g, ancho, alto) => {
    const degradado = g.createLinearGradient(0, 0, ancho, 0);
    degradado.addColorStop(0, 'rgba(255,255,255,0)');
    degradado.addColorStop(0.85, 'rgba(200,220,255,0.75)');
    degradado.addColorStop(1, 'rgba(255,255,255,1)');
    g.fillStyle = degradado;
    g.beginPath();
    g.moveTo(0, alto / 2);
    g.lineTo(ancho, alto * 0.2);
    g.lineTo(ancho, alto * 0.8);
    g.closePath();
    g.fill();
  }, 256, 16);
}

// ---------- Piezas de la escena ----------

function crearNebulosa(renderer) {
  const destino = new THREE.WebGLRenderTarget(2048, 1024, { type: THREE.HalfFloatType, depthBuffer: false });
  const material = new THREE.ShaderMaterial({
    vertexShader: 'varying vec2 vUv; void main() { vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }',
    fragmentShader: FRAGMENTO_NEBULOSA,
    depthTest: false,
    depthWrite: false,
  });
  const plano = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), material);
  plano.frustumCulled = false;
  const escenaAuxiliar = new THREE.Scene();
  escenaAuxiliar.add(plano);
  renderer.setRenderTarget(destino);
  renderer.render(escenaAuxiliar, new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1));
  renderer.setRenderTarget(null);
  plano.geometry.dispose();
  material.dispose();

  const cupula = new THREE.Mesh(
    new THREE.SphereGeometry(900, 64, 32),
    new THREE.MeshBasicMaterial({ map: destino.texture, side: THREE.BackSide, depthTest: false, depthWrite: false }));
  cupula.renderOrder = -10;
  cupula.frustumCulled = false;
  return cupula;
}

function crearEstrellas(escalaPixel) {
  const rnd = azar(20261112);
  const sueltas = 9000;
  const enBanda = 17000;
  const n = sueltas + enBanda;
  const posicion = new Float32Array(n * 3);
  const color = new Float32Array(n * 3);
  const tam = new Float32Array(n);
  const fase = new Float32Array(n);
  const gauss = () => (rnd() + rnd() + rnd() + rnd() - 2) / 2;

  for (let i = 0; i < n; i += 1) {
    const banda = i >= sueltas;
    let x;
    let y;
    let z;
    if (banda) {
      // Una franja densa alrededor del ecuador de la cúpula: la vía láctea de la bóveda.
      const angulo = rnd() * TAU;
      const latitud = gauss() * 0.34;
      x = Math.cos(angulo) * Math.cos(latitud);
      y = Math.sin(latitud);
      z = Math.sin(angulo) * Math.cos(latitud);
    } else {
      const u = rnd() * 2 - 1;
      const angulo = rnd() * TAU;
      const s = Math.sqrt(1 - u * u);
      x = s * Math.cos(angulo);
      y = u;
      z = s * Math.sin(angulo);
    }
    const radio = 380 + rnd() * 160;
    posicion.set([x * radio, y * radio, z * radio], i * 3);

    const clase = rnd();
    // Las más brillantes pasan de 1: el posproceso las hace resplandecer.
    const brillo = banda ? 0.4 + rnd() * 0.4 : clase < 0.72 ? 0.65 + rnd() * 0.3 : clase < 0.96 ? 1.0 : 1.7;
    const tono = rnd();
    const tinte = tono < 0.55 ? [0.8, 0.87, 1] : tono < 0.85 ? [1, 0.97, 0.9] : [1, 0.82, 0.62];
    color.set(tinte.map((canal) => canal * brillo), i * 3);
    tam[i] = banda ? 1.4 + rnd() * 1.5 : clase < 0.72 ? 1.8 + rnd() * 1.5 : clase < 0.96 ? 3 + rnd() * 2 : 5.5 + rnd() * 3.5;
    fase[i] = rnd();
  }

  const geometria = new THREE.BufferGeometry();
  geometria.setAttribute('position', new THREE.BufferAttribute(posicion, 3));
  geometria.setAttribute('aColor', new THREE.BufferAttribute(color, 3));
  geometria.setAttribute('aTam', new THREE.BufferAttribute(tam, 1));
  geometria.setAttribute('aFase', new THREE.BufferAttribute(fase, 1));
  const estrellas = new THREE.Points(geometria, new THREE.ShaderMaterial({
    ...ESTRELLAS,
    uniforms: { uTiempo: { value: 0 }, uEscala: { value: escalaPixel } },
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
  }));
  estrellas.frustumCulled = false;
  return estrellas;
}

function crearPolvo(escalaPixel, reloj) {
  const rnd = azar(150000);
  const n = 2600;
  const gauss = () => (rnd() + rnd() + rnd() + rnd() - 2) / 2;
  const atributo = (llenar) => new THREE.BufferAttribute(Float32Array.from({ length: n }, llenar), 1);
  const geometria = new THREE.BufferGeometry();
  geometria.setAttribute('position', new THREE.BufferAttribute(new Float32Array(n * 3), 3));
  geometria.setAttribute('aAngulo', atributo(() => rnd() * TAU));
  geometria.setAttribute('aDesvio', atributo(() => gauss() * 0.42));
  geometria.setAttribute('aAltura', atributo(() => gauss() * 0.1));
  geometria.setAttribute('aTam', atributo(() => 0.4 + rnd() * rnd() * 1.7));
  geometria.setAttribute('aFase', atributo(() => rnd()));
  const polvo = new THREE.Points(geometria, new THREE.ShaderMaterial({
    ...POLVO,
    uniforms: { uRadio: { value: R_MAX / 2 }, uTiempo: reloj, uEscala: { value: escalaPixel }, uColor: { value: new THREE.Color(ORO) } },
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
  }));
  polvo.frustumCulled = false;
  return polvo;
}

function anillo(radio, grosor, color, opacidad, intensidad = 1) {
  const material = new THREE.MeshBasicMaterial({
    color, transparent: true, opacity: opacidad, side: THREE.DoubleSide,
    depthWrite: false, blending: THREE.AdditiveBlending,
  });
  material.color.multiplyScalar(intensidad);
  const malla = new THREE.Mesh(new THREE.RingGeometry(radio - grosor / 2, radio + grosor / 2, 192), material);
  malla.rotation.x = -Math.PI / 2;
  return malla;
}

// Cinta común a todas las estelas: x recorre el largo (0 en el planeta) e y cruza el ancho.
function geometriaCinta() {
  const pasos = 48;
  const posicion = new Float32Array((pasos + 1) * 6);
  const indices = [];
  for (let i = 0; i <= pasos; i += 1) {
    posicion.set([i / pasos, -1, 0, i / pasos, 1, 0], i * 6);
    if (i < pasos) indices.push(i * 2, i * 2 + 1, i * 2 + 2, i * 2 + 1, i * 2 + 3, i * 2 + 2);
  }
  const geometria = new THREE.BufferGeometry();
  geometria.setAttribute('position', new THREE.BufferAttribute(posicion, 3));
  geometria.setIndex(indices);
  geometria.compartida = true;
  return geometria;
}

// Color de la cola de una estela: el del planeta, un paso hacia el violeta y más saturado.
function colorDeCola(medio) {
  const hsl = new THREE.Color(medio).getHSL({}, THREE.SRGBColorSpace);
  const haciaVioleta = ((0.75 - hsl.h + 1.5) % 1) - 0.5;
  const tono = (hsl.h + Math.sign(haciaVioleta) * Math.min(Math.abs(haciaVioleta), 0.1) + 1) % 1;
  return new THREE.Color().setHSL(tono, Math.min(1, hsl.s * 1.15 + 0.1), 0.5, THREE.SRGBColorSpace);
}

function soltar(objeto) {
  objeto.traverse((nodo) => {
    // La geometría de los sprites, la de los planetas y la de las estelas son comunes: no se sueltan.
    if (nodo.isMesh && !nodo.geometry.compartida) nodo.geometry.dispose();
    if (nodo.material) nodo.material.dispose();
  });
  objeto.removeFromParent();
}

const enMiles = (tokens) => (tokens < 10000 ? conDecimal(tokens) : `${Math.round(tokens / 1000)}k`);
// La cifra del centro del aro lleva un decimal mientras quepa: «84,2k».
const enMilesConDecimal = (tokens) => (tokens < 100000 ? conDecimal(tokens) : `${Math.round(tokens / 1000)}k`);

// ---------- La escena ----------

// En algunos equipos WebGL animado a pantalla completa deja bandas de basura en toda la ventana
// (visto en Firefox y Epiphany con Intel UHD y Mesa 26.2; una página de prueba con un solo shader
// también falla, así que no es de la escena). `?escena=no` no la crea (queda el medidor plano),
// `?escena=plana` la pinta sin el posproceso y `?escena=si` la devuelve a lo normal. Se recuerda
// en este navegador y aplica a la escena que se cree a partir de ahí.
function pruebaDeEscena() {
  try {
    const pedido = new URLSearchParams(location.search).get('escena');
    if (pedido === 'no' || pedido === 'plana') localStorage.setItem('managents.escena', pedido);
    else if (pedido === 'si') localStorage.removeItem('managents.escena');
    return localStorage.getItem('managents.escena');
  } catch {
    return null;
  }
}

export function crearEscena({ lienzo, visor, capa, leyenda, reducido = false }) {
  const prueba = pruebaDeEscena();
  if (prueba === 'no') return null;
  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({ canvas: lienzo, antialias: false, alpha: false, powerPreference: 'high-performance' });
  } catch {
    return null;
  }
  const escalaPixel = Math.min(window.devicePixelRatio || 1, 1.5);
  renderer.setPixelRatio(escalaPixel);
  renderer.setClearColor(0x050816, 1);

  const escena = new THREE.Scene();
  const camara = new THREE.PerspectiveCamera(CAMPO, 1, 0.1, 2000);
  const reloj = { value: 0 };

  // Posproceso: el brillo que desborda de lo muy luminoso y un tono de película.
  let compositor = null;
  let brilloPosterior = null;
  try {
    if (prueba === 'plana') throw new Error('escena sin posproceso');
    const destino = new THREE.WebGLRenderTarget(4, 4, { type: THREE.HalfFloatType, samples: 2 });
    compositor = new EffectComposer(renderer, destino);
    compositor.setPixelRatio(escalaPixel);
    compositor.addPass(new RenderPass(escena, camara));
    brilloPosterior = new UnrealBloomPass(new THREE.Vector2(4, 4), 0.5, 0.6, 1.0);
    compositor.addPass(brilloPosterior);
    compositor.addPass(new OutputPass());
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.0;
  } catch {
    compositor = null;
    brilloPosterior = null;
  }
  const tonoDeCabina = renderer.toneMapping;

  // ----- Cielo -----
  const cielo = new THREE.Group();
  cielo.rotation.set(0.5, 0, 0.42);
  const estrellas = crearEstrellas(escalaPixel);
  cielo.add(crearNebulosa(renderer), estrellas);
  escena.add(cielo);

  const fugaz = new THREE.Sprite(new THREE.SpriteMaterial({
    map: texturaFugaz(), transparent: true, opacity: 0, blending: THREE.AdditiveBlending, depthWrite: false,
  }));
  fugaz.scale.set(64, 1.5, 1);
  fugaz.visible = false;
  escena.add(fugaz);
  const fugazRumbo = new THREE.Vector3();
  let fugazVida = 0;
  let fugazEspera = 5;

  // ----- El astro del proyecto -----
  const sistema = new THREE.Group();
  escena.add(sistema);
  const colorAstro = new THREE.Color(ASTROS[0]);
  const colorAstroObjetivo = new THREE.Color(ASTROS[0]);
  const uniformesAstro = { uTiempo: reloj, uColor: { value: colorAstro } };
  const nucleo = new THREE.Mesh(new THREE.SphereGeometry(RADIO_ASTRO, 64, 48), new THREE.ShaderMaterial({
    uniforms: uniformesAstro, vertexShader: VERTICE_ASTRO, fragmentShader: FRAGMENTO_ASTRO,
  }));
  const corona = new THREE.Mesh(new THREE.PlaneGeometry(LADO_CORONA, LADO_CORONA), new THREE.ShaderMaterial({
    uniforms: uniformesAstro,
    vertexShader: 'varying vec2 vPlano; void main() { vPlano = position.xy; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
    fragmentShader: FRAGMENTO_CORONA,
    transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
  }));
  sistema.add(nucleo, corona);

  const guias = new THREE.Group();
  const polvo = crearPolvo(escalaPixel, reloj);
  sistema.add(guias, polvo);

  const geometriaCuerpo = new THREE.SphereGeometry(1, 48, 32);
  geometriaCuerpo.compartida = true;
  const geometriaEstela = geometriaCinta();
  const marcador = new THREE.Mesh(new THREE.PlaneGeometry(2 * LADO_FIJACION, 2 * LADO_FIJACION), new THREE.ShaderMaterial({
    uniforms: {
      uAro: { value: 1 }, uGiro: { value: 0 }, uOnda: { value: 0 }, uFuerza: { value: 0 }, uDestello: { value: 0 },
      uColor: { value: new THREE.Color(ORO) },
    },
    vertexShader: 'varying vec2 vPlano; void main() { vPlano = position.xy; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
    fragmentShader: FRAGMENTO_FIJACION,
    transparent: true, premultipliedAlpha: true, depthWrite: false, depthTest: false,
  }));
  marcador.renderOrder = 5; // por delante del astro y de los demás planetas
  marcador.visible = false;
  sistema.add(marcador);

  // ----- Estado -----
  let cuerpos = [];
  let marcas = [];
  let proyectoActual = null;
  let aviso = 150000;
  let maximo = 300000;
  let sobre = null;
  let elegida = null;
  let fijada = null; // el planeta que lleva la fijación: tras soltarlo, hasta que se apaga
  let desdeLaFijacion = 0; // segundos
  let fuerzaDeFijacion = 0;
  let aroDeFijacion = 0; // su radio en píxeles; cero, si no se ve
  let resaltada = null;
  let visibles = null;
  let azimut = 0.6;
  let azimutObjetivo = 0.6;
  let elevacion = 0.5;
  let elevacionObjetivo = 0.5;
  let distancia = 44;
  let entrada = reducido ? 1 : 2.4;
  let arrastre = null;
  let puntero = { x: 0, y: 0, dentro: false };
  let anterior = performance.now();
  let vivo = true;
  let calidad = escalaPixel;
  let cuadrosMedidos = 0;
  let tiempoMedido = 0;
  let cuadrosTotales = 0;
  let abiertas = new Set(); // sesiones del proyecto que el panel tiene abiertas: llevan halo
  let orbita = null; // el modo sesión: hueco, rótulos y datos de la sesión que se está viendo
  const foco = new THREE.Vector3(); // a dónde mira la cámara: el astro o el planeta de la sesión
  const suavizado = (dt, ritmo) => (reducido ? 1 : 1 - Math.exp(-dt * ritmo));

  const api = { alSobrevolar: () => {}, alElegir: () => {} };

  const radioDe = (contexto) => (contexto == null
    ? R_MIN - 1
    : R_MIN + Math.sqrt(Math.min(contexto, maximo) / maximo) * (R_MAX - R_MIN));
  const tamanoDe = (coste) => 0.34 + 0.6 * Math.min(1, Math.log10(1 + (coste || 0)) / Math.log10(601));
  const claseDe = (sesion) => (sesion.contexto == null ? 'vacia' : sesion.contexto >= aviso ? 'pesada' : 'ligera');
  const paletaDe = (sesion) => {
    const paletas = PALETAS[claseDe(sesion)];
    return paletas[semillaDe(sesion.id) % paletas.length];
  };

  function etiqueta(clase, texto) {
    const nodo = document.createElement('span');
    nodo.className = clase;
    nodo.textContent = texto;
    capa.append(nodo);
    return nodo;
  }

  function trazarGuias() {
    for (const hijo of [...guias.children]) soltar(hijo);
    for (const marca of marcas) marca.nodo.remove();
    marcas = [];
    const radioUmbral = radioDe(aviso);
    polvo.material.uniforms.uRadio.value = radioUmbral;
    guias.add(anillo(radioUmbral, 0.045, ORO, 1, 1.5));
    guias.add(anillo(radioUmbral, 1.1, ORO, 0.03));
    guias.add(anillo((radioUmbral + R_MAX + 1.4) / 2, R_MAX + 1.4 - radioUmbral, 0xff6b4a, 0.018));
    marcas.push({ radio: radioUmbral, x: 0, y: 0, nodo: etiqueta('marca-anillo limite', enMiles(aviso)) });
    for (let multiplo = 2; multiplo * aviso <= maximo * 1.001; multiplo += 1) {
      const radio = radioDe(multiplo * aviso);
      guias.add(anillo(radio, 0.03, 0xaebcff, 0.22));
      marcas.push({ radio, x: 0, y: 0, nodo: etiqueta('marca-anillo', enMiles(multiplo * aviso)) });
    }
  }

  function vestir(cuerpo) {
    // Colores y clase de planeta según la sesión: se llama al crear y al refrescar.
    const { sesion } = cuerpo;
    const [fondo, medio, luces] = paletaDe(sesion);
    const u = cuerpo.malla.material.uniforms;
    u.uA.value.set(fondo);
    u.uB.value.set(medio);
    u.uC.value.set(luces);
    cuerpo.atmosfera.material.uniforms.uColor.value.set(medio);
    if (cuerpo.anillos) {
      cuerpo.anillos.material.uniforms.uB.value.set(medio);
      cuerpo.anillos.material.uniforms.uC.value.set(luces);
    }
    const estela = cuerpo.estela.material.uniforms;
    estela.uCabeza.value.set(luces).lerp(new THREE.Color(medio), 0.35);
    estela.uCuerpo.value.set(medio);
    estela.uCola.value.copy(colorDeCola(medio));
  }

  // Cuándo sale cada planeta: de uno en uno, pero todos en 0,6 s sean 5 o 50. Hasta que sale no se puede apuntar.
  const esperaDe = (orden, cuantos) => (reducido ? 0 : 0.35 + orden * Math.min(0.07, 0.6 / cuantos));

  function crearCuerpo(sesion, orden, cuantos) {
    const semilla = semillaDe(sesion.id);
    const conAnillos = (sesion.coste || 0) >= COSTE_CON_ANILLOS;
    const tipo = sesion.contexto == null ? 2 : conAnillos ? 0 : semilla % 3;

    const malla = new THREE.Mesh(geometriaCuerpo, new THREE.ShaderMaterial({
      uniforms: {
        uA: { value: new THREE.Color() }, uB: { value: new THREE.Color() }, uC: { value: new THREE.Color() },
        uAstro: { value: colorAstro }, uSemilla: { value: (semilla % 1000) / 10 }, uTipo: { value: tipo },
        uTiempo: reloj, uRealce: { value: 0 }, uAtenuado: { value: 0 },
      },
      vertexShader: VERTICE_PLANETA,
      fragmentShader: FRAGMENTO_PLANETA,
    }));
    const atmosfera = new THREE.Mesh(geometriaCuerpo, new THREE.ShaderMaterial({
      ...ATMOSFERA,
      uniforms: { uColor: { value: new THREE.Color() }, uFuerza: { value: 1 } },
      side: THREE.BackSide, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    }));
    atmosfera.scale.setScalar(1.17);

    const eje = new THREE.Group();
    eje.rotation.set(((semilla >>> 4) % 100) / 100 * 0.5 - 0.25, 0, ((semilla >>> 11) % 100) / 100 * 0.7 - 0.35);
    eje.add(malla);
    let anillos = null;
    if (conAnillos) {
      anillos = new THREE.Mesh(new THREE.RingGeometry(1.5, 2.45, 128, 1), new THREE.ShaderMaterial({
        ...ANILLOS,
        uniforms: { uB: { value: new THREE.Color() }, uC: { value: new THREE.Color() }, uSemilla: { value: (semilla % 97) / 9 }, uAtenuado: { value: 0 } },
        side: THREE.DoubleSide, transparent: true, depthWrite: false,
      }));
      anillos.rotation.x = Math.PI / 2;
      eje.add(anillos);
    }
    const grupo = new THREE.Group();
    grupo.add(eje, atmosfera);

    const radio = radioDe(sesion.contexto);
    const orbita = anillo(1, 0.028 / radio, 0xb6c2ff, 0.12);
    orbita.scale.setScalar(radio);
    const estela = new THREE.Mesh(geometriaEstela, new THREE.ShaderMaterial({
      ...ESTELA,
      uniforms: {
        uCabeza: { value: new THREE.Color() }, uCuerpo: { value: new THREE.Color() }, uCola: { value: new THREE.Color() },
        uRadio: { value: radio }, uArco: { value: 1 }, uAncho: { value: 0 }, uInicio: { value: 0 },
        uTiempo: reloj, uSemilla: { value: (semilla % 1000) / 10 }, uFuerza: { value: 0 },
      },
      side: THREE.DoubleSide, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    }));
    // El arco se traza en el sombreador: la caja de la geometría no sirve para descartarla.
    estela.frustumCulled = false;
    estela.visible = !reducido;
    sistema.add(grupo, orbita, estela);

    const cuerpo = {
      id: sesion.id,
      sesion,
      grupo,
      malla,
      atmosfera,
      anillos,
      orbita,
      estela,
      radio,
      radioObjetivo: radio,
      angulo: (semilla / 4294967296) * TAU,
      giro: 0.12 + ((semilla >>> 7) % 100) / 100 * 0.3,
      tamano: tamanoDe(sesion.coste),
      escala: 0,
      escalaObjetivo: 1,
      espera: esperaDe(orden, cuantos),
      realce: 0,
      atenuado: 0,
      muere: false,
      halo: null,
      rotulada: false,
      cifra: etiqueta('cifra-cuerpo', sesion.contexto == null ? '' : enMiles(sesion.contexto)),
      pantalla: { x: 0, y: 0, radio: 0, visible: false },
    };
    vestir(cuerpo);
    return cuerpo;
  }

  function retirar(cuerpo) {
    soltar(cuerpo.grupo);
    soltar(cuerpo.orbita);
    soltar(cuerpo.estela);
    if (cuerpo.halo) soltar(cuerpo.halo);
    cuerpo.cifra.remove();
  }

  const ficha = document.createElement('div');
  ficha.className = 'ficha-cuerpo';
  ficha.hidden = true;
  let topeDeFicha = '';
  const fichaTitulo = document.createElement('strong');
  const fichaDatos = document.createElement('span');
  const fichaCoste = document.createElement('span');
  fichaCoste.className = 'coste';
  ficha.append(fichaTitulo, fichaDatos, fichaCoste);
  capa.append(ficha);

  function matar(cuerpo) {
    cuerpo.muere = true;
    cuerpo.escalaObjetivo = 0;
    cuerpo.cifra.remove();
  }

  // ----- Lo que se pide desde fuera -----
  // Se ha elegido otro proyecto: el sistema de este se va ya, sin esperar a los datos del otro.
  api.despedir = () => {
    proyectoActual = null;
    cuerpos.forEach(matar);
  };
  // `planetas`: uno por hilo de sesiones; con `/clear` sigue siendo el mismo y cambia lo que enseña.
  api.mostrar = ({ proyecto, planetas, umbral }) => {
    const cambiaProyecto = proyecto !== proyectoActual;
    proyectoActual = proyecto;
    aviso = umbral;
    maximo = Math.max(2 * umbral, ...planetas.map((sesion) => sesion.contexto || 0));
    trazarGuias();
    colorAstroObjetivo.set(colorDeProyecto(proyecto));

    const vivos = cuerpos.filter((cuerpo) => !cuerpo.muere);
    const muriendo = cuerpos.filter((cuerpo) => cuerpo.muere);
    const porId = new Map(cambiaProyecto ? [] : vivos.map((cuerpo) => [cuerpo.id, cuerpo]));
    const siguientes = [];
    planetas.forEach((sesion, orden) => {
      const existente = porId.get(sesion.id);
      // Si al refrescar cambia de tener anillos a no tenerlos (o al revés), se rehace.
      const mismaForma = existente && Boolean(existente.anillos) === ((sesion.coste || 0) >= COSTE_CON_ANILLOS);
      if (!mismaForma) {
        siguientes.push(crearCuerpo(sesion, orden, planetas.length));
        return;
      }
      porId.delete(sesion.id);
      existente.sesion = sesion;
      existente.radioObjetivo = radioDe(sesion.contexto);
      existente.tamano = tamanoDe(sesion.coste);
      existente.cifra.textContent = sesion.contexto == null ? '' : enMiles(sesion.contexto);
      existente.rotulada = false; // el rótulo de «sesión abierta» se vuelve a poner en el próximo cuadro
      existente.cifra.classList.remove('abierta');
      vestir(existente);
      siguientes.push(existente);
    });
    const salientes = cambiaProyecto ? vivos : [...porId.values()];
    salientes.forEach(matar);
    cuerpos = [...siguientes, ...salientes, ...muriendo];
    if (cambiaProyecto) {
      elegida = null;
      sobre = null;
      resaltada = null;
      if (!reducido) azimutObjetivo += 1.1;
    }
  };
  api.resaltar = (id) => { resaltada = id; };
  api.seleccionar = (id) => {
    if (id && id !== elegida) {
      fijada = id;
      desdeLaFijacion = 0;
    }
    elegida = id;
  };
  api.filtrar = (ids) => { visibles = ids; };
  api.marcarAbiertas = (ids) => { abiertas = new Set(ids); };

  // ----- Órbita en vivo: el planeta de la sesión que se ve en el modo sesión -----
  // Va aparte del sistema: mientras se ve, el astro, los demás planetas y el cielo se apagan.
  const texturaDeHalo = texturaHalo();
  const geometriaCartel = new THREE.PlaneGeometry(2.4, 2.4);
  geometriaCartel.compartida = true;
  const orbital = new THREE.Group();
  orbital.visible = false;
  escena.add(orbital);

  const fondoVivo = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), new THREE.ShaderMaterial({
    ...FONDO_VIVO,
    uniforms: { uBase: { value: tinte(0x090e23) }, uLuz: { value: tinte(0x1b2360) } },
    depthTest: false, depthWrite: false,
  }));
  fondoVivo.frustumCulled = false;
  fondoVivo.renderOrder = -20;
  // Tapa de profundidad: lo que pasa por detrás del planeta no se pinta encima de él.
  const tapa = new THREE.Mesh(geometriaCartel, new THREE.ShaderMaterial({
    vertexShader: CARTEL,
    fragmentShader: 'varying vec2 vPlano; void main() { if (length(vPlano) > 0.98) discard; gl_FragColor = vec4(0.0); }',
    colorWrite: false,
  }));
  tapa.renderOrder = -10;
  const astroVivo = new THREE.Mesh(new THREE.PlaneGeometry(2 * R_HALO + 0.1, 2 * R_HALO + 0.1), new THREE.ShaderMaterial({
    ...ASTRO_VIVO,
    uniforms: {
      uFraccion: { value: 0 }, uUmbral: { value: UMBRAL_EN_EL_ARO }, uGiro: { value: 0 }, uVista: { value: new THREE.Matrix3() },
      uLuces: { value: tinte(0xc9fff4) }, uMedio: { value: tinte(0x3aa79b) }, uFondo: { value: tinte(0x06202a) },
      uHalo: { value: tinte(0x5cc8b8) }, uPista: { value: tinte(0xa8b8ff) }, uLleno: { value: tinte(ORO) },
      uPasado: { value: tinte(0xff6b4a) }, uMarca: { value: tinte(0xff6b4a) },
    },
    transparent: true, premultipliedAlpha: true, depthTest: false, depthWrite: false,
  }));

  function hiloDeOrbita(radio, color, opacidad) {
    const malla = new THREE.Mesh(new THREE.RingGeometry(radio - 0.22, radio + 0.22, 160, 1), new THREE.ShaderMaterial({
      ...HILO_DE_ORBITA,
      uniforms: {
        uColor: { value: tinte(color) }, uOpacidad: { value: opacidad }, uRadio: { value: radio },
        uRayas: { value: Math.round((TAU * radio) / (6 / 33)) }, // dos de raya y cuatro de hueco, como en la maqueta
      },
      side: THREE.DoubleSide, transparent: true, depthWrite: false,
    }));
    malla.rotation.x = Math.PI / 2;
    malla.renderOrder = 1;
    return malla;
  }
  const ARRIBA = new THREE.Vector3(0, 1, 0);
  const planoDeLunas = new THREE.Group();
  planoDeLunas.quaternion.setFromUnitVectors(ARRIBA, new THREE.Vector3(...NORMAL_DE_LUNAS).normalize());
  planoDeLunas.add(hiloDeOrbita(R_LUNAS, 0xa8b8ff, 0.25));
  const planoDeSkills = new THREE.Group();
  planoDeSkills.quaternion.setFromUnitVectors(ARRIBA, new THREE.Vector3(...NORMAL_DE_SKILLS).normalize());
  planoDeSkills.add(hiloDeOrbita(R_SKILLS, 0x9b8cff, 0.34));
  orbital.add(fondoVivo, tapa, astroVivo, planoDeLunas, planoDeSkills);

  let lunas = []; // { clave, malla, onda, rotulo, arco, casilla, angulo, escala, muere, ahora, estado, nombre, accion }
  let rombos = [];
  let fraccionDelAro = 0;
  let giroDelPlaneta = 0;
  let pintandoVivo = false;
  const rotulos = { contexto: null, cifra: null, pie: null, umbral: null };
  const mundo = new THREE.Vector3();

  function rotuloVivo(clase, texto = '') {
    const nodo = document.createElement('span');
    nodo.className = clase;
    nodo.textContent = texto;
    nodo.hidden = true;
    orbita.capa.append(nodo);
    return nodo;
  }

  // Luna (0), rombo (1) u onda (2): un cartel de un color.
  function cartel(forma, color, opacidad = 1) {
    const malla = new THREE.Mesh(geometriaCartel, new THREE.ShaderMaterial({
      ...SATELITE,
      uniforms: { uColor: { value: tinte(color) }, uOpacidad: { value: opacidad }, uForma: { value: forma }, uGrosor: { value: 1 / 6 } },
      transparent: true, depthWrite: false,
    }));
    malla.renderOrder = 2;
    return malla;
  }

  // El primer sitio de ese arco que no tenga ya otro satélite.
  function sitioLibre(lista, arco, propio) {
    const ocupados = new Set(lista.filter((cosa) => cosa !== propio && !cosa.muere && cosa.arco === arco).map((cosa) => cosa.casilla));
    const libre = SITIOS[arco].findIndex((_, casilla) => !ocupados.has(casilla));
    return Math.max(0, libre);
  }

  function crearLuna(archivo) {
    const malla = cartel(0, ORO);
    const onda = cartel(2, ORO, 0);
    onda.visible = false;
    planoDeLunas.add(malla, onda);
    return {
      clave: archivo.ruta, malla, onda, rotulo: rotuloVivo('rotulo-luna'), arco: '', casilla: 0, angulo: null,
      fase: (semillaDe(archivo.ruta) % 628) / 100, escala: 0, muere: false, ahora: false, estado: '', nombre: '', accion: '', orden: 0, pulso: 0,
    };
  }

  function crearRombo(skill) {
    const malla = cartel(1, 0x9b8cff);
    planoDeSkills.add(malla);
    const rombo = {
      clave: skill.nombre, malla, onda: null, rotulo: rotuloVivo('rotulo-skill'), arco: 'skills', casilla: 0, angulo: null,
      fase: (semillaDe(skill.nombre) % 628) / 100, escala: 0, muere: false, ahora: false, nombre: '', accion: '', orden: 0, pulso: 0,
    };
    rombo.casilla = sitioLibre(rombos, 'skills', rombo);
    return rombo;
  }

  function quitarSatelite(cosa) {
    soltar(cosa.malla);
    if (cosa.onda) soltar(cosa.onda);
    cosa.rotulo.remove();
  }

  function vaciarOrbita() {
    for (const cosa of [...lunas, ...rombos]) quitarSatelite(cosa);
    lunas = [];
    rombos = [];
  }

  // Pone al día una clase de satélites (lunas o rombos) con la lista que llega, sin rehacerlos.
  function ponerAlDia(lista, llegan, claveDe, crear, vestir) {
    const porClave = new Map(lista.filter((cosa) => !cosa.muere).map((cosa) => [cosa.clave, cosa]));
    llegan.forEach((dato, orden) => {
      let cosa = porClave.get(claveDe(dato));
      if (cosa) porClave.delete(cosa.clave);
      else {
        cosa = crear(dato);
        lista.push(cosa);
      }
      cosa.orden = orden;
      cosa.ahora = Boolean(dato.ahora);
      vestir(cosa, dato);
    });
    for (const cosa of porClave.values()) cosa.muere = true;
  }

  function vestirLuna(luna, archivo) {
    const estado = archivo.estado === 'leido' ? 'leido' : 'editado';
    if (estado !== luna.estado) {
      // Al pasar de leído a editado cambia de color y viaja por la órbita hasta un sitio de delante.
      luna.estado = estado;
      luna.arco = estado === 'leido' ? 'detras' : 'delante';
      luna.casilla = sitioLibre(lunas, luna.arco, luna);
      const u = luna.malla.material.uniforms;
      u.uColor.value.copy(tinte(estado === 'leido' ? 0xa9c4ff : ORO));
      u.uOpacidad.value = estado === 'leido' ? 0.8 : 1;
    }
    luna.nombre = archivo.ruta.split('/').pop();
    luna.accion = archivo.ahora && archivo.accion ? `${ACCIONES[archivo.accion] || archivo.accion}…` : '';
  }

  function vestirRombo(rombo, skill) {
    rombo.nombre = skill.nombre.split(':').pop();
  }

  function pintarOrbita(datos) {
    const pesada = datos.contexto != null && datos.contexto >= datos.aviso;
    rotulos.cifra.textContent = datos.contexto == null ? '—' : enMilesConDecimal(datos.contexto);
    rotulos.pie.textContent = datos.contexto == null ? t('sin turnos') : t('contexto');
    rotulos.contexto.classList.toggle('pesada', pesada);
    rotulos.umbral.textContent = enMiles(datos.aviso);

    ponerAlDia(lunas, datos.archivos.slice(0, LUNAS), (archivo) => archivo.ruta, crearLuna, vestirLuna);
    ponerAlDia(rombos, datos.skills.slice(0, ROMBOS), (skill) => skill.nombre, crearRombo, vestirRombo);
  }

  // `donde` es { ancla, capa }: el hueco de la columna «En vivo» y la capa de sus rótulos.
  // `datos`: { id, contexto, aviso, archivos: [{ ruta, estado, ahora, accion }], skills: [{ nombre, ahora }] }.
  // Sin `donde`, la escena vuelve a la cabina.
  api.orbitar = (donde, datos) => {
    if (!donde) {
      if (!orbita) return;
      soltarAncla(orbita.ancla);
      vaciarOrbita();
      for (const nodo of Object.values(rotulos)) if (nodo) nodo.remove();
      // La cabina se reencuentra como se dejó: la cámara vuelve desde el planeta.
      azimutObjetivo = orbita.azimutDeCabina;
      azimut = azimutObjetivo - (reducido ? 0 : 0.5);
      elevacionObjetivo = 0.5;
      orbita = null;
      orbital.visible = false;
      for (const propiedad of ['inset', 'left', 'top', 'width', 'height', 'borderRadius', 'visibility']) lienzo.style[propiedad] = '';
      ancho = 0; // el próximo cuadro vuelve a medir la ventana
      return;
    }
    const otraSesion = !orbita || orbita.datos.id !== datos.id;
    if (!orbita || orbita.ancla !== donde.ancla) {
      const azimutDeCabina = orbita ? orbita.azimutDeCabina : azimutObjetivo;
      if (orbita) soltarAncla(orbita.ancla);
      orbita = { ancla: donde.ancla, capa: donde.capa, datos, visible: false, azimutDeCabina };
      tomarAncla(donde.ancla);
      for (const nodo of Object.values(rotulos)) if (nodo) nodo.remove();
      rotulos.contexto = rotuloVivo('rotulo-contexto');
      rotulos.cifra = document.createElement('strong');
      rotulos.pie = document.createElement('small');
      rotulos.contexto.append(rotulos.cifra, rotulos.pie);
      rotulos.umbral = rotuloVivo('rotulo-umbral');
      ancho = 0;
    }
    orbita.datos = datos;
    if (otraSesion) {
      // Otro planeta: los satélites del anterior no son suyos. La órbita se pinta donde está su
      // planeta en la cabina, y la cámara llega de lejos y de lado hasta quedarse de frente.
      vaciarOrbita();
      const propio = cuerpos.find((cuerpo) => cuerpo.id === datos.id && !cuerpo.muere);
      const angulo = propio ? propio.angulo : (semillaDe(datos.id) / 4294967296) * TAU;
      const radio = propio ? propio.radio : radioDe(datos.contexto);
      orbital.position.set(Math.cos(angulo) * radio, 0, Math.sin(angulo) * radio);
      foco.copy(orbital.position);
      fraccionDelAro = 0;
      azimutObjetivo = 0;
      elevacionObjetivo = ELEVACION_VIVA;
      azimut = reducido ? 0 : -0.8;
      elevacion = ELEVACION_VIVA + (reducido ? 0 : 0.22);
      entrada = reducido ? 1 : 2.1;
      orbita.llegando = true;
    }
    orbital.visible = true;
    pintarOrbita(datos);
  };
  api.destruir = () => {
    vivo = false;
    renderer.dispose();
  };

  // ----- Puntero -----
  function bajoElPuntero(x, y) {
    let mejor = null;
    let distanciaMejor = Infinity;
    for (const cuerpo of cuerpos) {
      if (cuerpo.muere || !cuerpo.pantalla.visible) continue;
      const d = Math.hypot(cuerpo.pantalla.x - x, cuerpo.pantalla.y - y);
      if (d < Math.max(16, cuerpo.pantalla.radio * 1.5) && d < distanciaMejor) {
        mejor = cuerpo;
        distanciaMejor = d;
      }
    }
    return mejor;
  }

  function alMover(suceso) {
    puntero = { x: suceso.clientX, y: suceso.clientY, dentro: true };
    if (arrastre) {
      const dx = suceso.clientX - arrastre.x;
      const dy = suceso.clientY - arrastre.y;
      if (Math.abs(dx) + Math.abs(dy) > 4) arrastre.movido = true;
      azimutObjetivo = arrastre.azimut - dx * 0.006;
      elevacionObjetivo = Math.min(1.35, Math.max(0.16, arrastre.elevacion + dy * 0.005));
      return;
    }
    if (orbita) return; // en la órbita solo se gira: los planetas de la cabina no se eligen desde aquí
    const cuerpo = bajoElPuntero(suceso.clientX, suceso.clientY);
    const id = cuerpo ? cuerpo.id : null;
    if (id !== sobre) {
      sobre = id;
      visor.classList.toggle('sobre-cuerpo', Boolean(id));
      api.alSobrevolar(id);
    }
  }

  function alBajar(suceso) {
    if (suceso.button !== 0) return;
    arrastre = { x: suceso.clientX, y: suceso.clientY, azimut: azimutObjetivo, elevacion: elevacionObjetivo, movido: false };
    suceso.currentTarget.setPointerCapture(suceso.pointerId);
    suceso.currentTarget.classList.add('arrastrando');
  }

  function alSubir(suceso) {
    if (!arrastre) return;
    const movido = arrastre.movido;
    arrastre = null;
    suceso.currentTarget.classList.remove('arrastrando');
    if (movido || orbita) return;
    const cuerpo = bajoElPuntero(suceso.clientX, suceso.clientY);
    api.alElegir(cuerpo ? cuerpo.id : null);
  }

  function alSalir() {
    puntero.dentro = false;
    if (sobre) {
      sobre = null;
      visor.classList.remove('sobre-cuerpo');
      api.alSobrevolar(null);
    }
  }

  function alCancelar(suceso) {
    arrastre = null;
    suceso.currentTarget.classList.remove('arrastrando');
  }

  visor.addEventListener('pointermove', alMover);
  visor.addEventListener('pointerdown', alBajar);
  visor.addEventListener('pointerup', alSubir);
  visor.addEventListener('pointercancel', alCancelar);
  visor.addEventListener('pointerleave', alSalir);
  // Doble clic: la vista vuelve a su sitio (en la órbita, de frente, como en la maqueta).
  function alRecolocar() {
    azimutObjetivo = Math.round(azimutObjetivo / TAU) * TAU + (orbita ? 0 : 0.6);
    elevacionObjetivo = orbita ? ELEVACION_VIVA : 0.5;
  }
  visor.addEventListener('dblclick', alRecolocar);

  // El hueco de la órbita se gira arrastrando, igual que el visor.
  const DEL_ANCLA = [['pointermove', alMover], ['pointerdown', alBajar], ['pointerup', alSubir], ['pointercancel', alCancelar], ['pointerleave', alSalir], ['dblclick', alRecolocar]];
  function tomarAncla(ancla) {
    for (const [suceso, funcion] of DEL_ANCLA) ancla.addEventListener(suceso, funcion);
  }
  function soltarAncla(ancla) {
    for (const [suceso, funcion] of DEL_ANCLA) ancla.removeEventListener(suceso, funcion);
    ancla.classList.remove('arrastrando');
    arrastre = null;
    puntero.dentro = false;
  }

  // ----- Encuadre: el sistema se centra en el hueco del visor, no en la ventana -----
  let ancho = 0;
  let alto = 0;
  const caja = { x: 0, y: 0, ancho: 1, alto: 1 };
  let subida = 0; // lo que sube el sistema para que la leyenda no lo tape, en píxeles

  function medir(w, al) {
    if (w === ancho && al === alto) return;
    ancho = w;
    alto = al;
    renderer.setSize(w, al, false);
    if (compositor) compositor.setSize(w, al);
    camara.aspect = w / al;
    ajustarPuntos();
  }

  function ajustarPuntos() {
    estrellas.material.uniforms.uEscala.value = calidad;
    polvo.material.uniforms.uEscala.value = calidad;
  }

  // La cabina se pinta a la resolución que el equipo aguante (`calidad`); la órbita, que son
  // cuatro formas en un hueco pequeño, siempre a la de la pantalla: borrosa no se lee.
  function ponerResolucion() {
    const escala = orbita ? escalaPixel : calidad;
    renderer.setPixelRatio(escala);
    if (compositor) compositor.setPixelRatio(escala);
    ajustarPuntos();
  }

  // En el modo sesión el lienzo se encoge al hueco de la órbita: no se pinta la ventana entera
  // detrás de la terminal. Devuelve falso si el hueco no está a la vista (no hay nada que pintar).
  function encuadrarOrbita(dt) {
    const r = orbita.ancla.getBoundingClientRect();
    orbita.visible = r.width >= 2 && r.height >= 2 && r.bottom > 0 && r.top < window.innerHeight;
    lienzo.style.visibility = orbita.visible ? '' : 'hidden';
    if (!orbita.visible) return false;
    const w = Math.round(r.width);
    const al = Math.round(r.height);
    const sitio = `${r.left},${r.top},${w},${al}`;
    if (sitio !== orbita.sitio) {
      orbita.sitio = sitio;
      lienzo.style.inset = 'auto';
      lienzo.style.left = `${r.left}px`;
      lienzo.style.top = `${r.top}px`;
      lienzo.style.width = `${w}px`;
      lienzo.style.height = `${al}px`;
      lienzo.style.borderRadius = getComputedStyle(orbita.ancla).borderRadius;
    }
    camara.fov = CAMPO_VIVO;
    medir(w, al);
    caja.x = r.left;
    caja.y = r.top;
    caja.ancho = w;
    caja.alto = al;

    // El planeta en el centro y, a cada lado, lo mismo que en la maqueta. Por la perspectiva,
    // las órbitas caen algo más por delante que por detrás: la vista sube un poco para repartirlo.
    const tangente = Math.tan(THREE.MathUtils.degToRad(CAMPO_VIVO) / 2);
    const necesaria = Math.max(MEDIO_ALTO_VIVO / tangente, MEDIO_ANCHO_VIVO / (tangente * (w / al)));
    camara.setViewOffset(w, al, 0, Math.round(SUBIDA_VIVA * al / (2 * tangente * necesaria)), w, al);
    distancia = orbita.llegando ? necesaria : distancia + (necesaria - distancia) * suavizado(dt, 6);
    orbita.llegando = false;
    entrada += (1 - entrada) * suavizado(dt, 2.2);
    return true;
  }

  // La leyenda va en la esquina de abajo a la izquierda. Si la órbita más ancha pasa por debajo, el
  // sistema sube lo justo para librarla; si arriba no queda tanto sitio, además se aleja. La fijación del
  // planeta elegido abulta más que él: se mira aparte, donde esté en ese momento.
  function librarLaLeyenda(focal, cerca) {
    if (!leyenda.offsetWidth || !marcas.length) return { lejos: cerca, sube: 0 };
    const medio = caja.alto / 2;
    const derecha = leyenda.offsetLeft + leyenda.offsetWidth + 8;
    const bajoElRotulo = Math.max(6, marcas[0].nodo.offsetHeight - 8) + 2; // el rótulo empieza 8 px sobre su planeta
    const borde = R_MAX + 0.9; // la órbita y medio planeta
    const alto = borde * Math.sin(elevacion);
    const fondo = borde * Math.cos(elevacion);
    const elegido = aroDeFijacion && elegida ? cuerpos.find((cuerpo) => cuerpo.id === elegida && !cuerpo.muere) : null;
    // Lo que tiene que subir: se mira el cuarto de órbita de delante a la izquierda.
    const falta = (lejos) => {
      let sube = 0;
      for (let i = 0; i <= 24; i += 1) {
        const angulo = (i / 24) * (Math.PI / 2);
        const escala = focal / (lejos - fondo * Math.cos(angulo));
        if (caja.ancho / 2 - borde * Math.sin(angulo) * escala < derecha) {
          sube = Math.max(sube, medio + alto * Math.cos(angulo) * escala + bajoElRotulo - leyenda.offsetTop);
        }
      }
      if (elegido) {
        const frente = elegido.radio * Math.sin(elegido.angulo + azimut);
        const escala = focal / (lejos - frente * Math.cos(elevacion));
        const abulta = aroDeFijacion + 16; // hasta el cerco de rayas
        if (caja.ancho / 2 + elegido.radio * Math.cos(elegido.angulo + azimut) * escala - abulta < derecha) {
          sube = Math.max(sube, medio + frente * Math.sin(elevacion) * escala + abulta - leyenda.offsetTop);
        }
      }
      return sube;
    };
    // Lo que puede subir: por la perspectiva, la órbita ocupa menos por detrás (arriba) que por delante.
    // El margen crece con la letra: arriba está «Arrastra para girar».
    const margen = 1.2 * marcas[0].nodo.offsetHeight;
    const sobra = (lejos) => Math.max(0, medio - alto * focal / (lejos + fondo) - margen);
    if (falta(cerca) <= sobra(cerca)) return { lejos: cerca, sube: falta(cerca) };
    let corto = cerca;
    let largo = 220;
    for (let i = 0; i < 10; i += 1) {
      const lejos = (corto + largo) / 2;
      if (falta(lejos) > sobra(lejos)) corto = lejos; else largo = lejos;
    }
    return { lejos: largo, sube: falta(largo) };
  }

  function encuadrar(dt) {
    const w = window.innerWidth;
    const al = window.innerHeight;
    camara.fov = CAMPO;
    medir(w, al);
    // Sin visor en pantalla (aún no hay proyecto), el astro se centra en la ventana.
    const r = visor.isConnected && visor.offsetWidth ? visor.getBoundingClientRect() : { left: 0, top: 0, width: w, height: al };
    caja.x = r.left;
    caja.y = r.top;
    caja.ancho = Math.max(1, r.width);
    caja.alto = Math.max(1, r.height);

    const focal = al / (2 * Math.tan(THREE.MathUtils.degToRad(CAMPO) / 2));
    const borde = R_MAX + 2.2;
    const necesaria = focal * Math.max(
      borde / (caja.ancho / 2),
      (borde * Math.sin(elevacion) + 2) / (caja.alto / 2));
    const { lejos, sube } = librarLaLeyenda(focal, Math.min(150, Math.max(18, necesaria)));
    subida += (sube - subida) * suavizado(dt, 5);
    camara.setViewOffset(w, al, w / 2 - (r.left + r.width / 2), al / 2 - (r.top + r.height / 2 - subida), w, al);
    distancia += (lejos - distancia) * suavizado(dt, 5);
    entrada += (1 - entrada) * suavizado(dt, 1.5);
  }

  // Satélites y rótulos de la órbita en vivo, cuadro a cuadro.
  const arribaDeCamara = new THREE.Vector3();
  const frenteDeCamara = new THREE.Vector3();
  function animarOrbita(dt, tiempo) {
    const { datos } = orbita;
    orbital.updateMatrixWorld(true);
    if (!reducido) giroDelPlaneta += dt * 0.1;
    const lleno = datos.contexto == null ? 0 : Math.min(1, (datos.contexto / datos.aviso) * UMBRAL_EN_EL_ARO);
    fraccionDelAro += (lleno - fraccionDelAro) * suavizado(dt, 3);
    const delAstro = astroVivo.material.uniforms;
    delAstro.uFraccion.value = fraccionDelAro;
    delAstro.uGiro.value = giroDelPlaneta;
    delAstro.uVista.value.setFromMatrix4(camara.matrixWorld);

    const centro = aPantalla(orbital.position.x, orbital.position.y, orbital.position.z);
    arribaDeCamara.setFromMatrixColumn(camara.matrixWorld, 1).add(orbital.position);
    const lado = aPantalla(arribaDeCamara.x, arribaDeCamara.y, arribaDeCamara.z);
    const radioPx = Math.hypot(lado.x - centro.x, lado.y - centro.y); // un radio del planeta, en píxeles
    frenteDeCamara.setFromMatrixColumn(camara.matrixWorld, 2).negate();
    const hondura = (punto) => (punto.x - camara.position.x) * frenteDeCamara.x + (punto.y - camara.position.y) * frenteDeCamara.y + (punto.z - camara.position.z) * frenteDeCamara.z;
    const honduraDelPlaneta = hondura(orbital.position);
    const letra = Math.max(12, Math.min(14, ancho * 0.032)); // la de los rótulos: la misma cuenta que en la hoja de estilos
    // A píxeles enteros, pero quitando antes el ruido de las cuentas: en un hueco de lado impar el
    // centro del planeta cae justo en medio píxel y, con la cámara meciéndose, salía unas veces
    // 196,49999… y otras 196,50000…1, y sus rótulos temblaban un píxel de un cuadro a otro.
    const entero = (n) => Math.round(Math.round(n * 1000) / 1000);
    const poner = (nodo, x, y) => { nodo.style.transform = `translate(${entero(x)}px, ${entero(y)}px)`; };
    // Mientras la cámara llega, los rótulos de los satélites esperan: de lejos se pisarían.
    orbita.capa.classList.toggle('llegando', entrada > 1.12);
    rotulos.contexto.hidden = false;
    poner(rotulos.contexto, centro.x, centro.y);
    rotulos.umbral.hidden = false;
    poner(rotulos.umbral, centro.x - radioPx * (54 / 33), centro.y);

    // Lo que un rótulo no puede pisar: el planeta con su aro, el rótulo del umbral, los rótulos
    // ya colocados (centro, borde de arriba, ancho y alto) y los satélites de los demás.
    const zona = radioPx * (R_ARO + GROSOR_ARO);
    const anchoDelUmbral = letra * 0.6 * rotulos.umbral.textContent.length + 4;
    const ocupadas = [{ x: centro.x - radioPx * (54 / 33) - anchoDelUmbral / 2, y: centro.y - letra * 0.6, ancho: anchoDelUmbral, alto: letra * 1.2 }];
    const discos = [];
    const cabe = (x, y, anchoPx, altoPx, propio) => {
      if (y < 2 || y + altoPx > alto - 2) return false;
      const cerca = (px, py) => Math.hypot(px - Math.max(x - anchoPx / 2, Math.min(px, x + anchoPx / 2)), py - Math.max(y, Math.min(py, y + altoPx)));
      if (cerca(centro.x, centro.y) < zona) return false;
      if (discos.some((disco) => disco.de !== propio && cerca(disco.x, disco.y) < disco.radio + 1)) return false;
      return !ocupadas.some((o) => Math.abs(o.x - x) < (o.ancho + anchoPx) / 2 + 3 && y < o.y + o.alto && o.y < y + altoPx);
    };

    const mover = (lista, radio, grupo, tamanoDe) => {
      for (const cosa of lista) {
        cosa.escala += ((cosa.muere ? 0 : 1) - cosa.escala) * suavizado(dt, cosa.muere ? 10 : 5);
        cosa.pulso += ((cosa.ahora ? 1 : 0) - cosa.pulso) * suavizado(dt, 8);
        // Va a su sitio por el camino corto de la órbita y, una vez en él, solo se mece.
        const destino = THREE.MathUtils.degToRad(SITIOS[cosa.arco][cosa.casilla]);
        if (cosa.angulo == null) cosa.angulo = destino;
        cosa.angulo += Math.atan2(Math.sin(destino - cosa.angulo), Math.cos(destino - cosa.angulo)) * suavizado(dt, 2.4);
        const angulo = cosa.angulo + (reducido ? 0 : 0.035 * Math.sin(tiempo * 0.45 + cosa.fase));
        const tamano = tamanoDe(cosa) * cosa.escala;
        cosa.malla.position.set(Math.cos(angulo) * radio, 0, Math.sin(angulo) * radio);
        cosa.malla.scale.setScalar(Math.max(0.0001, tamano));
        mundo.copy(cosa.malla.position);
        grupo.localToWorld(mundo);
        cosa.pantalla = aPantalla(mundo.x, mundo.y, mundo.z);
        const fondo = hondura(mundo);
        cosa.radioPx = radioPx * tamano * (honduraDelPlaneta / Math.max(0.1, fondo));
        cosa.tamano = tamano;
        cosa.tapada = fondo > honduraDelPlaneta && Math.hypot(cosa.pantalla.x - centro.x, cosa.pantalla.y - centro.y) < radioPx;
        if (!cosa.muere && !cosa.tapada) discos.push({ de: cosa, x: cosa.pantalla.x, y: cosa.pantalla.y, radio: cosa.radioPx });
      }
    };
    const rotular = (lista, conRotulo, sitioDelRotulo) => {
      // Los que se tocan ahora y los más recientes eligen sitio primero.
      const porOrden = lista.filter((cosa) => !cosa.muere).sort((a, b) => a.orden - b.orden);
      porOrden.forEach((cosa, lugar) => {
        let visible = conRotulo(cosa, lugar) && cosa.escala > 0.6 && cosa.pantalla.delante && !cosa.tapada;
        const texto = cosa.accion ? `${cosa.nombre}\n${cosa.accion}` : cosa.nombre;
        const anchoPx = Math.min(ancho * 0.45, letra * 0.6 * Math.max(cosa.nombre.length, cosa.accion.length) + 6);
        const altoPx = letra * 1.2 * (cosa.accion ? 2 : 1);
        const sitio = sitioDelRotulo(cosa, anchoPx, altoPx);
        // Junto a un borde, el rótulo se arrima hacia dentro. Si en su lado no cabe, al otro.
        const izquierda = Math.max(3, Math.min(ancho - anchoPx - 3, sitio.izquierda));
        const x = izquierda + anchoPx / 2;
        let y = sitio.y;
        if (visible && !cabe(x, y, anchoPx, altoPx, cosa)) {
          y = sitio.otra;
          visible = cabe(x, y, anchoPx, altoPx, cosa);
        }
        cosa.rotulo.hidden = !visible;
        if (!visible) return;
        ocupadas.push({ x, y, ancho: anchoPx, alto: altoPx });
        if (cosa.rotulo.textContent !== texto) cosa.rotulo.textContent = texto;
        cosa.rotulo.classList.toggle('ahora', cosa.ahora);
        cosa.rotulo.classList.toggle('termina', sitio.ancla === 1);
        poner(cosa.rotulo, izquierda + anchoPx * sitio.ancla, y);
      });
    };

    // Lunas: la que se toca ahora crece y suelta ondas. Rombos: el más reciente, entero; los
    // demás, algo apagados.
    mover(lunas, R_LUNAS, planoDeLunas, (luna) => TAMANO_LUNA[luna.estado] * (1 + (LUNA_DE_AHORA - 1) * luna.pulso));
    mover(rombos, R_SKILLS, planoDeSkills,
      (rombo) => TAMANO_ROMBO * (rombo.orden === 0 ? 1.1 : 1) * (1 + (reducido ? 0 : 0.1 * rombo.pulso * Math.sin(tiempo * 5))));
    for (const luna of lunas) {
      const viva = luna.pulso > 0.02 && !luna.muere;
      luna.onda.visible = viva;
      if (!viva) continue;
      // Como la onda de la maqueta: crece de 1 a 2,6 veces la luna mientras se apaga, cada 1,6 s.
      const paso = reducido ? 0.25 : ((tiempo + luna.fase) / 1.6) % 1;
      const suave = 1 - (1 - paso) * (1 - paso);
      luna.onda.position.copy(luna.malla.position);
      luna.onda.scale.setScalar(Math.max(0.0001, luna.tamano * (1 + 1.6 * suave)));
      luna.onda.material.uniforms.uOpacidad.value = 0.9 * (1 - suave) * luna.pulso;
    }
    for (const rombo of rombos) rombo.malla.material.uniforms.uOpacidad.value = 0.7 + 0.3 * (rombo.orden === 0 ? 1 : rombo.pulso);

    // El rótulo de una luna va centrado: debajo en las de delante (más abajo que el planeta) y
    // encima en las de detrás. El de un rombo va encima, desde el rombo hacia el centro del hueco.
    const hueco = 2 + radioPx * 0.04;
    rotular(lunas, (luna, lugar) => luna.ahora || lugar < ROTULOS_DE_LUNA, (luna, anchoPx, altoPx) => {
      const abajo = luna.pantalla.y + luna.radioPx + hueco;
      const arriba = luna.pantalla.y - luna.radioPx - hueco - altoPx;
      const delante = luna.pantalla.y >= centro.y;
      return { izquierda: luna.pantalla.x - anchoPx / 2, ancla: 0.5, y: delante ? abajo : arriba, otra: delante ? arriba : abajo };
    });
    rotular(rombos, () => true, (rombo, anchoPx, altoPx) => {
      const aLaDerecha = rombo.pantalla.x > centro.x;
      return {
        izquierda: aLaDerecha ? rombo.pantalla.x - rombo.radioPx - 2 - anchoPx : rombo.pantalla.x - rombo.radioPx,
        ancla: aLaDerecha ? 1 : 0,
        y: rombo.pantalla.y - rombo.radioPx - hueco - altoPx,
        otra: rombo.pantalla.y + rombo.radioPx + hueco,
      };
    });

    const idos = [...lunas, ...rombos].filter((cosa) => cosa.muere && cosa.escala < 0.03);
    if (idos.length) {
      idos.forEach(quitarSatelite);
      lunas = lunas.filter((luna) => !idos.includes(luna));
      rombos = rombos.filter((rombo) => !idos.includes(rombo));
    }
  }

  const ORIGEN = new THREE.Vector3();
  let tiempoDeOrbita = 0;
  const v = new THREE.Vector3();
  function aPantalla(x, y, z) {
    v.set(x, y, z).project(camara);
    return { x: (v.x * 0.5 + 0.5) * ancho, y: (-v.y * 0.5 + 0.5) * alto, delante: v.z < 1 };
  }

  function colocar(nodo, x, y) {
    nodo.style.transform = `translate(${Math.round(x - caja.x)}px, ${Math.round(y - caja.y)}px)`;
  }

  // El ancho de un rótulo, que solo cambia con su texto y con la letra de la página (la leyenda crece con ella).
  const anchos = new WeakMap();
  function anchoDe(nodo) {
    const clave = `${leyenda.offsetWidth} ${nodo.textContent}`;
    const sabido = anchos.get(nodo);
    if (sabido && sabido.clave === clave) return sabido.ancho;
    nodo.hidden = false; // escondido mide cero
    const medido = nodo.offsetWidth;
    anchos.set(nodo, { clave, ancho: medido });
    return medido;
  }

  function lanzarFugaz() {
    const tangente = Math.tan(THREE.MathUtils.degToRad(CAMPO) / 2);
    const lejos = 330;
    fugaz.position
      .set((Math.random() * 1.5 - 0.75) * tangente * camara.aspect * lejos, (0.15 + Math.random() * 0.75) * tangente * lejos, -lejos)
      .applyQuaternion(camara.quaternion)
      .add(camara.position);
    const caida = 0.25 + Math.random() * 0.6;
    const sentido = Math.random() < 0.5 ? 1 : -1;
    fugazRumbo.set(sentido * Math.cos(caida), -Math.sin(caida), 0);
    fugaz.material.rotation = Math.atan2(fugazRumbo.y, fugazRumbo.x);
    fugazRumbo.applyQuaternion(camara.quaternion);
    fugazVida = 0.0001;
    fugaz.visible = true;
  }

  function cuadro(ahora) {
    if (!vivo) return;
    requestAnimationFrame(cuadro);
    const real = (ahora - anterior) / 1000;
    const dt = Math.min(0.05, real);
    anterior = ahora;

    // Si el equipo no llega a unos 30 cuadros por segundo, se pinta a menos resolución. Solo
    // cuenta la cabina: la órbita es barata y va siempre entera (ver `ponerResolucion`).
    const enVivo = Boolean(orbita);
    cuadrosTotales += 1;
    if (!enVivo && cuadrosTotales > 30 && real < 0.6) {
      cuadrosMedidos += 1;
      tiempoMedido += real;
      if (cuadrosMedidos >= 40) {
        if (tiempoMedido / cuadrosMedidos > 0.036 && calidad > 0.5) {
          calidad = Math.max(0.5, calidad * 0.75);
          ponerResolucion();
        }
        cuadrosMedidos = 0;
        tiempoMedido = 0;
      }
    }
    if (!reducido) reloj.value += dt;
    const tiempo = reloj.value;

    // En la órbita solo se ve la órbita, y con los colores tal cual: sin pasar a lineal, sin
    // tono de película y sin el brillo que desborda (todo eso es de la cabina).
    if (enVivo !== pintandoVivo) {
      pintandoVivo = enVivo;
      cuadrosMedidos = 0;
      tiempoMedido = 0;
      ponerResolucion();
      renderer.outputColorSpace = enVivo ? THREE.LinearSRGBColorSpace : THREE.SRGBColorSpace;
      renderer.toneMapping = enVivo ? THREE.NoToneMapping : tonoDeCabina;
      if (brilloPosterior) brilloPosterior.enabled = !enVivo;
      sistema.visible = !enVivo;
      cielo.visible = !enVivo;
      if (enVivo) {
        fugaz.visible = false;
        fugazVida = 0;
      }
    }

    // Cámara: gira despacio alrededor del astro; en el modo sesión se queda de frente al planeta
    // de la sesión y solo se mece.
    if (!arrastre && !reducido && !orbita) azimutObjetivo += dt * 0.018;
    const vaiven = orbita && !arrastre && !reducido ? 0.1 * Math.sin(tiempoDeOrbita += dt * 0.2) : 0;
    const desvioX = puntero.dentro && !arrastre && !reducido ? ((puntero.x - caja.x) / caja.ancho - 0.5) * 0.12 : 0;
    const desvioY = puntero.dentro && !arrastre && !reducido ? ((puntero.y - caja.y) / caja.alto - 0.5) * 0.08 : 0;
    azimut += (azimutObjetivo + vaiven - desvioX - azimut) * suavizado(dt, 4);
    elevacion += (elevacionObjetivo + desvioY - elevacion) * suavizado(dt, 4);
    if (orbita) {
      // Con el hueco de la órbita fuera de la vista no se pinta nada: todo para la terminal.
      if (!encuadrarOrbita(dt)) return;
      foco.lerp(orbital.position, suavizado(dt, 3.2));
    } else {
      encuadrar(dt);
      foco.lerp(ORIGEN, suavizado(dt, 3.2));
    }
    const lejania = distancia * entrada;
    camara.position.set(
      foco.x + lejania * Math.cos(elevacion) * Math.sin(azimut),
      foco.y + lejania * Math.sin(elevacion),
      foco.z + lejania * Math.cos(elevacion) * Math.cos(azimut));
    camara.lookAt(foco);
    camara.updateMatrixWorld();

    // Cielo, estrella fugaz y astro
    estrellas.material.uniforms.uTiempo.value = tiempo;
    if (!reducido && !enVivo) {
      cielo.rotation.y += dt * 0.003;
      if (fugazVida > 0) {
        fugazVida += dt;
        fugaz.position.addScaledVector(fugazRumbo, dt * 250);
        fugaz.material.opacity = Math.sin(Math.min(1, fugazVida / 0.9) * Math.PI) * 0.9;
        if (fugazVida >= 0.9) {
          fugazVida = 0;
          fugaz.visible = false;
          fugazEspera = 7 + Math.random() * 14;
        }
      } else {
        fugazEspera -= dt;
        if (fugazEspera <= 0) lanzarFugaz();
      }
    }
    colorAstro.lerp(colorAstroObjetivo, suavizado(dt, 3));
    corona.quaternion.copy(camara.quaternion);
    nucleo.rotation.y = tiempo * 0.03;

    // Rótulos de los anillos: en el extremo derecho de cada elipse, vista desde la cámara.
    const derechaX = Math.cos(azimut);
    const derechaZ = -Math.sin(azimut);
    let ultimaVisible = null;
    for (const marca of marcas) {
      const p = aPantalla(derechaX * marca.radio, 0, derechaZ * marca.radio);
      marca.x = Math.min(p.x + 6, caja.x + caja.ancho - anchoDe(marca.nodo) - 2); // sin salirse del visor
      marca.y = p.y - 9;
      // Si dos rótulos se pisan (anillos muy juntos en esta vista), solo queda el más interior.
      const pisa = ultimaVisible && Math.abs(marca.x - ultimaVisible.x) < 48 && Math.abs(marca.y - ultimaVisible.y) < 17;
      marca.nodo.hidden = Boolean(pisa);
      if (!pisa) {
        ultimaVisible = marca;
        colocar(marca.nodo, marca.x, marca.y);
      }
    }

    // Planetas
    const focoId = sobre || resaltada;
    marcador.visible = false;
    aroDeFijacion = 0;
    desdeLaFijacion += dt;
    fuerzaDeFijacion += ((elegida ? 1 : 0) - fuerzaDeFijacion) * suavizado(dt, 12);
    for (const cuerpo of cuerpos) {
      if (cuerpo.espera > 0) cuerpo.espera -= dt;
      // El planeta de la sesión que se ve en la órbita ya está allí, en grande: aquí se esconde.
      const enOrbita = Boolean(orbita) && cuerpo.id === orbita.datos.id;
      const objetivo = cuerpo.espera > 0 || enOrbita ? 0 : cuerpo.escalaObjetivo;
      cuerpo.escala += (objetivo - cuerpo.escala) * suavizado(dt, cuerpo.muere ? 12 : 6);
      cuerpo.radio += (cuerpo.radioObjetivo - cuerpo.radio) * suavizado(dt, 4);
      const destacado = cuerpo.id === focoId || cuerpo.id === elegida;
      cuerpo.realce += ((destacado ? 1 : 0) - cuerpo.realce) * suavizado(dt, 12);
      const fuera = Boolean(visibles) && !visibles.has(cuerpo.id);
      cuerpo.atenuado += ((fuera ? 1 : 0) - cuerpo.atenuado) * suavizado(dt, 10);
      if (!reducido) {
        cuerpo.angulo += dt * 0.07 * (R_MIN / cuerpo.radio) ** 1.5;
        cuerpo.malla.rotation.y += dt * cuerpo.giro;
      }

      const x = Math.cos(cuerpo.angulo) * cuerpo.radio;
      const z = Math.sin(cuerpo.angulo) * cuerpo.radio;
      const tamano = cuerpo.tamano * cuerpo.escala * (1 + 0.3 * cuerpo.realce);
      cuerpo.grupo.position.set(x, 0, z);
      cuerpo.grupo.scale.setScalar(Math.max(0.0001, tamano));
      cuerpo.malla.material.uniforms.uRealce.value = cuerpo.realce;
      cuerpo.malla.material.uniforms.uAtenuado.value = cuerpo.atenuado;
      cuerpo.atmosfera.material.uniforms.uFuerza.value = (0.85 + 0.9 * cuerpo.realce) * (1 - 0.85 * cuerpo.atenuado);
      if (cuerpo.anillos) cuerpo.anillos.material.uniforms.uAtenuado.value = cuerpo.atenuado;
      cuerpo.orbita.scale.setScalar(cuerpo.radio);
      cuerpo.orbita.material.opacity = (0.12 + (cuerpo.id === elegida ? 0.75 : 0.4) * cuerpo.realce) * cuerpo.escala * (1 - 0.7 * cuerpo.atenuado);
      // Estela: tan ancha como el planeta al nacer y de largo parecido en todas las órbitas.
      const arco = Math.min(1.7, 7 / cuerpo.radio);
      const estela = cuerpo.estela.material.uniforms;
      estela.uRadio.value = cuerpo.radio;
      estela.uArco.value = arco;
      estela.uAncho.value = tamano * 2;
      estela.uInicio.value = Math.min(0.5, tamano / (arco * cuerpo.radio));
      estela.uFuerza.value = cuerpo.escala * (1 - 0.85 * cuerpo.atenuado) * (1 + 0.5 * cuerpo.realce);
      cuerpo.estela.rotation.y = -cuerpo.angulo;

      const p = aPantalla(x, 0, z);
      const borde = aPantalla(x, tamano, z);
      cuerpo.pantalla = {
        x: p.x, y: p.y, radio: Math.abs(borde.y - p.y),
        visible: p.delante && cuerpo.escala > 0.4 && !fuera,
      };
      // Halo y rótulo de las sesiones que el panel tiene abiertas.
      const abierta = abiertas.has(cuerpo.id) && !cuerpo.muere;
      if (abierta && !cuerpo.halo) {
        cuerpo.halo = new THREE.Sprite(new THREE.SpriteMaterial({
          map: texturaDeHalo, color: 0x5cc8b8, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
        }));
        cuerpo.halo.material.color.multiplyScalar(1.5);
        sistema.add(cuerpo.halo);
      }
      if (cuerpo.halo) {
        cuerpo.halo.visible = abierta && cuerpo.escala > 0.3;
        cuerpo.halo.position.set(x, 0, z);
        cuerpo.halo.scale.setScalar(tamano * (cuerpo.anillos ? 7.4 : 4.6) * (1 + (reducido ? 0 : 0.06 * Math.sin(tiempo * 2.4))));
        cuerpo.halo.material.opacity = cuerpo.escala * (1 - 0.8 * cuerpo.atenuado);
      }
      if (abierta !== cuerpo.rotulada && !cuerpo.muere) {
        cuerpo.rotulada = abierta;
        const cifra = cuerpo.sesion.contexto == null ? '' : enMiles(cuerpo.sesion.contexto);
        cuerpo.cifra.textContent = abierta ? [cifra, t('sesión abierta')].filter(Boolean).join(' · ') : cifra;
        cuerpo.cifra.classList.toggle('abierta', abierta);
      }
      if (!cuerpo.muere) {
        const separacion = cuerpo.pantalla.radio * (abierta ? (cuerpo.anillos ? 3.9 : 2.5) : cuerpo.anillos ? 2.2 : 1) + 7;
        const anchoDeCifra = anchoDe(cuerpo.cifra);
        // A la derecha del planeta; a la izquierda, si por la derecha se sale del visor.
        const cabe = p.x + separacion + anchoDeCifra <= caja.x + caja.ancho;
        const cx = cabe ? p.x + separacion : p.x - separacion - anchoDeCifra;
        const cy = p.y - 8;
        const pisa = marcas.some((marca) => !marca.nodo.hidden && Math.abs(marca.x - cx) < 44 && Math.abs(marca.y - cy) < 15);
        cuerpo.cifra.hidden = !cuerpo.pantalla.visible || destacado || pisa;
        if (!cuerpo.cifra.hidden) colocar(cuerpo.cifra, cx, cy);
      }
      if (cuerpo.id === fijada && !cuerpo.muere && fuerzaDeFijacion > 0.02 && cuerpo.escala > 0.3) {
        // Llega de fuera, se pasa un poco y se cierra sobre el planeta; después late y suelta una onda de vez en cuando.
        const paso = reducido ? 1 : Math.min(1, desdeLaFijacion / 0.5) - 1;
        const cierre = reducido ? 1 : 1 + 2.7 * paso ** 3 + 1.7 * paso ** 2;
        const pixeles = alto / (2 * Math.tan(THREE.MathUtils.degToRad(camara.fov) / 2))
          / -v.set(x, 0, z).applyMatrix4(camara.matrixWorldInverse).z; // los de una unidad, a la distancia del planeta
        const aro = Math.max(24, tamano * pixeles * (cuerpo.anillos ? 2.6 : 1.5) + 12) + (reducido ? 0 : 1.2 * Math.sin(tiempo * 3));
        const abierto = aro * (1 + 1.8 * (1 - cierre));
        const u = marcador.material.uniforms;
        u.uAro.value = abierto;
        u.uGiro.value = Math.PI / 4 + (reducido ? 0 : tiempo * 0.5 + 2 * (1 - cierre));
        u.uOnda.value = reducido || desdeLaFijacion < 0.4 ? 0 : Math.min(1, ((desdeLaFijacion - 0.4) % 2.6) / 1.3) % 1;
        u.uFuerza.value = fuerzaDeFijacion;
        u.uDestello.value = reducido ? 0 : Math.exp(-(((desdeLaFijacion - 0.42) / 0.2) ** 2));
        marcador.visible = true;
        marcador.position.set(x, 0, z);
        marcador.quaternion.copy(camara.quaternion);
        marcador.scale.setScalar(abierto / pixeles);
        aroDeFijacion = aro;
      }
    }
    const muertos = cuerpos.filter((cuerpo) => cuerpo.muere && cuerpo.escala < 0.02);
    if (muertos.length) {
      muertos.forEach(retirar);
      cuerpos = cuerpos.filter((cuerpo) => !muertos.includes(cuerpo));
    }

    // Ficha del planeta bajo el puntero, o del elegido.
    const conFicha = cuerpos.find((cuerpo) => cuerpo.id === (focoId || elegida) && !cuerpo.muere && cuerpo.pantalla.visible);
    ficha.hidden = !conFicha;
    if (conFicha) {
      const { sesion } = conFicha;
      const pesada = sesion.contexto != null && sesion.contexto >= aviso;
      fichaTitulo.textContent = sesion.titulo || t('Sin título');
      fichaDatos.textContent = sesion.contexto == null ? t('Sin turnos') : pesada
        ? t('{tokens} de contexto, pasa del umbral', { tokens: enMiles(sesion.contexto) })
        : t('{tokens} de contexto', { tokens: enMiles(sesion.contexto) });
      fichaCoste.textContent = [
        sesion.coste != null && enDolares(sesion.coste),
        sesion.sesiones > 1 && t('{n} sesiones con /clear', { n: sesion.sesiones }),
      ].filter(Boolean).join(' · ');
      ficha.classList.toggle('pesada', pesada);
      const separacion = conFicha.id === fijada && aroDeFijacion
        ? aroDeFijacion + 22
        : conFicha.pantalla.radio * (conFicha.anillos ? 2.3 : 1) + 14;
      // Con la letra grande y poco ancho, los 21rem no caben en el visor.
      const tope = `min(21rem, ${Math.floor(caja.ancho) - 8}px)`;
      if (tope !== topeDeFicha) ficha.style.maxWidth = topeDeFicha = tope;
      // A la derecha del planeta, a la izquierda, debajo o encima: el primer sitio donde quepa entera sin pisar
      // la leyenda; si no lo hay, el primero donde quepa. Nunca fuera del visor.
      const { offsetWidth: anchoDeFicha, offsetHeight: altoDeFicha } = ficha;
      const px = conFicha.pantalla.x - caja.x;
      const py = conFicha.pantalla.y - caja.y;
      const sitios = [
        [px + separacion, py - 26], [px - separacion - anchoDeFicha, py - 26],
        [px - anchoDeFicha / 2, py + separacion], [px - anchoDeFicha / 2, py - separacion - altoDeFicha],
      ].map(([fx, fy], i) => (i < 2 // al lado se puede correr en vertical, y arriba o abajo, en horizontal
        ? [fx, Math.max(4, Math.min(fy, caja.alto - altoDeFicha - 4))]
        : [Math.max(4, Math.min(fx, caja.ancho - anchoDeFicha - 4)), fy]));
      const caben = sitios.filter(([fx, fy]) => fx >= 4 && fy >= 4 && fx + anchoDeFicha <= caja.ancho - 4 && fy + altoDeFicha <= caja.alto - 4);
      const pisaLaLeyenda = ([fx, fy]) => fx < leyenda.offsetLeft + leyenda.offsetWidth && fy + altoDeFicha > leyenda.offsetTop;
      const [fx, fy] = caben.find((sitio) => !pisaLaLeyenda(sitio)) || caben[0]
        || [Math.max(4, Math.min(sitios[0][0], caja.ancho - anchoDeFicha - 4)), sitios[0][1]];
      colocar(ficha, caja.x + fx, caja.y + fy);
    }

    if (orbita) animarOrbita(dt, tiempo);

    if (compositor) compositor.render();
    else renderer.render(escena, camara);
  }
  requestAnimationFrame(cuadro);

  return api;
}
