// La bóveda celeste: el proyecto es un astro y sus sesiones son planetas que lo orbitan.
//   distancia al centro = contexto que arrastra la sesión (escala de raíz cuadrada)
//   cinturón dorado     = umbral a partir del cual conviene abrir una sesión nueva
//   tamaño              = coste de la sesión (las de más de 100 $ llevan anillos)
//   color               = tonos de mar si es ligera, de brasa si pasa del umbral
// Todo el relieve (astro, planetas, nebulosa) se genera con sombreadores: no hay imágenes.

import * as THREE from './vendor/three.module.js';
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

function texturaAro() {
  return textura((g, n) => {
    g.strokeStyle = '#fff';
    g.lineWidth = n * 0.03;
    g.beginPath();
    g.arc(n / 2, n / 2, n * 0.42, 0, TAU);
    g.stroke();
    // Cuatro muescas, como una mira.
    g.lineWidth = n * 0.045;
    for (let i = 0; i < 4; i += 1) {
      const angulo = (i * Math.PI) / 2;
      g.beginPath();
      g.moveTo(n / 2 + Math.cos(angulo) * n * 0.36, n / 2 + Math.sin(angulo) * n * 0.36);
      g.lineTo(n / 2 + Math.cos(angulo) * n * 0.48, n / 2 + Math.sin(angulo) * n * 0.48);
      g.stroke();
    }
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

const enMiles = (tokens) => (tokens < 10000 ? `${(tokens / 1000).toFixed(1).replace('.', ',')}k` : `${Math.round(tokens / 1000)}k`);
const enDolares = (coste) => `${coste.toLocaleString('es-ES', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} $`;

// ---------- La escena ----------

export function crearEscena({ lienzo, visor, capa, reducido = false }) {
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
  try {
    const destino = new THREE.WebGLRenderTarget(4, 4, { type: THREE.HalfFloatType, samples: 2 });
    compositor = new EffectComposer(renderer, destino);
    compositor.setPixelRatio(escalaPixel);
    compositor.addPass(new RenderPass(escena, camara));
    compositor.addPass(new UnrealBloomPass(new THREE.Vector2(4, 4), 0.5, 0.6, 1.0));
    compositor.addPass(new OutputPass());
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.0;
  } catch {
    compositor = null;
  }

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
  const marcador = new THREE.Sprite(new THREE.SpriteMaterial({
    map: texturaAro(), color: ORO, transparent: true, depthWrite: false, depthTest: false,
  }));
  marcador.material.color.multiplyScalar(1.6);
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

  function crearCuerpo(sesion, orden) {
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
      espera: reducido ? 0 : 0.5 + orden * 0.07,
      realce: 0,
      atenuado: 0,
      muere: false,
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
    cuerpo.cifra.remove();
  }

  const ficha = document.createElement('div');
  ficha.className = 'ficha-cuerpo';
  ficha.hidden = true;
  const fichaTitulo = document.createElement('strong');
  const fichaDatos = document.createElement('span');
  const fichaCoste = document.createElement('span');
  fichaCoste.className = 'coste';
  ficha.append(fichaTitulo, fichaDatos, fichaCoste);
  capa.append(ficha);

  // ----- Lo que se pide desde fuera -----
  api.mostrar = ({ proyecto, sesiones, umbral }) => {
    const cambiaProyecto = proyecto !== proyectoActual;
    proyectoActual = proyecto;
    aviso = umbral;
    maximo = Math.max(2 * umbral, ...sesiones.map((sesion) => sesion.contexto || 0));
    trazarGuias();
    colorAstroObjetivo.set(colorDeProyecto(proyecto));

    const vivos = cuerpos.filter((cuerpo) => !cuerpo.muere);
    const muriendo = cuerpos.filter((cuerpo) => cuerpo.muere);
    const porId = new Map(cambiaProyecto ? [] : vivos.map((cuerpo) => [cuerpo.id, cuerpo]));
    const siguientes = [];
    sesiones.forEach((sesion, orden) => {
      const existente = porId.get(sesion.id);
      // Si al refrescar cambia de tener anillos a no tenerlos (o al revés), se rehace.
      const mismaForma = existente && Boolean(existente.anillos) === ((sesion.coste || 0) >= COSTE_CON_ANILLOS);
      if (!mismaForma) {
        siguientes.push(crearCuerpo(sesion, orden));
        return;
      }
      porId.delete(sesion.id);
      existente.sesion = sesion;
      existente.radioObjetivo = radioDe(sesion.contexto);
      existente.tamano = tamanoDe(sesion.coste);
      existente.cifra.textContent = sesion.contexto == null ? '' : enMiles(sesion.contexto);
      vestir(existente);
      siguientes.push(existente);
    });
    const salientes = cambiaProyecto ? vivos : [...porId.values()];
    for (const cuerpo of salientes) {
      cuerpo.muere = true;
      cuerpo.escalaObjetivo = 0;
      cuerpo.cifra.remove();
    }
    cuerpos = [...siguientes, ...salientes, ...muriendo];
    if (cambiaProyecto) {
      elegida = null;
      sobre = null;
      resaltada = null;
      if (!reducido) azimutObjetivo += 1.1;
    }
  };
  api.resaltar = (id) => { resaltada = id; };
  api.seleccionar = (id) => { elegida = id; };
  api.filtrar = (ids) => { visibles = ids; };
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
    visor.setPointerCapture(suceso.pointerId);
    visor.classList.add('arrastrando');
  }

  function alSubir(suceso) {
    if (!arrastre) return;
    const movido = arrastre.movido;
    arrastre = null;
    visor.classList.remove('arrastrando');
    if (movido) return;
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

  visor.addEventListener('pointermove', alMover);
  visor.addEventListener('pointerdown', alBajar);
  visor.addEventListener('pointerup', alSubir);
  visor.addEventListener('pointercancel', () => { arrastre = null; visor.classList.remove('arrastrando'); });
  visor.addEventListener('pointerleave', alSalir);
  visor.addEventListener('dblclick', () => { azimutObjetivo = Math.round(azimutObjetivo / TAU) * TAU + 0.6; elevacionObjetivo = 0.5; });

  // ----- Encuadre: el sistema se centra en el hueco del visor, no en la ventana -----
  let ancho = 0;
  let alto = 0;
  const caja = { x: 0, y: 0, ancho: 1, alto: 1 };

  function encuadrar(dt) {
    const w = window.innerWidth;
    const al = window.innerHeight;
    if (w !== ancho || al !== alto) {
      ancho = w;
      alto = al;
      renderer.setSize(w, al, false);
      if (compositor) compositor.setSize(w, al);
      camara.aspect = w / al;
    }
    // Sin visor en pantalla (aún no hay proyecto), el astro se centra en la ventana.
    const r = visor.isConnected && visor.offsetWidth ? visor.getBoundingClientRect() : { left: 0, top: 0, width: w, height: al };
    caja.x = r.left;
    caja.y = r.top;
    caja.ancho = Math.max(1, r.width);
    caja.alto = Math.max(1, r.height);
    camara.setViewOffset(w, al, w / 2 - (r.left + r.width / 2), al / 2 - (r.top + r.height / 2), w, al);

    const borde = R_MAX + 2.2;
    const focal = al / (2 * Math.tan(THREE.MathUtils.degToRad(CAMPO) / 2));
    const necesaria = focal * Math.max(
      borde / (caja.ancho / 2),
      (borde * Math.sin(elevacion) + 2) / (caja.alto / 2));
    const objetivo = Math.min(150, Math.max(18, necesaria));
    distancia += (objetivo - distancia) * suavizado(dt, 5);
    entrada += (1 - entrada) * suavizado(dt, 1.5);
  }

  const v = new THREE.Vector3();
  function aPantalla(x, y, z) {
    v.set(x, y, z).project(camara);
    return { x: (v.x * 0.5 + 0.5) * ancho, y: (-v.y * 0.5 + 0.5) * alto, delante: v.z < 1 };
  }

  function colocar(nodo, x, y) {
    nodo.style.transform = `translate(${Math.round(x - caja.x)}px, ${Math.round(y - caja.y)}px)`;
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

    // Si el equipo no llega a unos 30 cuadros por segundo, se pinta a menos resolución.
    cuadrosTotales += 1;
    if (cuadrosTotales > 30 && real < 0.6) {
      cuadrosMedidos += 1;
      tiempoMedido += real;
      if (cuadrosMedidos >= 40) {
        if (tiempoMedido / cuadrosMedidos > 0.036 && calidad > 0.5) {
          calidad = Math.max(0.5, calidad * 0.75);
          renderer.setPixelRatio(calidad);
          if (compositor) compositor.setPixelRatio(calidad);
          estrellas.material.uniforms.uEscala.value = calidad;
          polvo.material.uniforms.uEscala.value = calidad;
        }
        cuadrosMedidos = 0;
        tiempoMedido = 0;
      }
    }
    if (!reducido) reloj.value += dt;
    const tiempo = reloj.value;

    // Cámara
    if (!arrastre && !reducido) azimutObjetivo += dt * 0.018;
    const desvioX = puntero.dentro && !arrastre && !reducido ? ((puntero.x - caja.x) / caja.ancho - 0.5) * 0.12 : 0;
    const desvioY = puntero.dentro && !arrastre && !reducido ? ((puntero.y - caja.y) / caja.alto - 0.5) * 0.08 : 0;
    azimut += (azimutObjetivo - desvioX - azimut) * suavizado(dt, 4);
    elevacion += (elevacionObjetivo + desvioY - elevacion) * suavizado(dt, 4);
    encuadrar(dt);
    const lejania = distancia * entrada;
    camara.position.set(
      lejania * Math.cos(elevacion) * Math.sin(azimut),
      lejania * Math.sin(elevacion),
      lejania * Math.cos(elevacion) * Math.cos(azimut));
    camara.lookAt(0, 0, 0);
    camara.updateMatrixWorld();

    // Cielo, estrella fugaz y astro
    estrellas.material.uniforms.uTiempo.value = tiempo;
    if (!reducido) {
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
      marca.x = p.x + 6;
      marca.y = p.y - 9;
      // Si dos rótulos se pisan (anillos muy juntos en esta vista), solo queda el más interior.
      const pisa = ultimaVisible && Math.abs(marca.x - ultimaVisible.x) < 42 && Math.abs(marca.y - ultimaVisible.y) < 14;
      marca.nodo.hidden = Boolean(pisa);
      if (!pisa) {
        ultimaVisible = marca;
        colocar(marca.nodo, marca.x, marca.y);
      }
    }

    // Planetas
    const focoId = sobre || resaltada;
    marcador.visible = false;
    for (const cuerpo of cuerpos) {
      if (cuerpo.espera > 0) cuerpo.espera -= dt;
      const objetivo = cuerpo.espera > 0 ? 0 : cuerpo.escalaObjetivo;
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
      cuerpo.orbita.material.opacity = (0.12 + 0.4 * cuerpo.realce) * cuerpo.escala * (1 - 0.7 * cuerpo.atenuado);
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
      if (!cuerpo.muere) {
        const cx = p.x + cuerpo.pantalla.radio * (cuerpo.anillos ? 2.2 : 1) + 7;
        const cy = p.y - 8;
        const pisa = marcas.some((marca) => !marca.nodo.hidden && Math.abs(marca.x - cx) < 44 && Math.abs(marca.y - cy) < 15);
        cuerpo.cifra.hidden = !cuerpo.pantalla.visible || destacado || pisa;
        if (!cuerpo.cifra.hidden) colocar(cuerpo.cifra, cx, cy);
      }
      if (cuerpo.id === elegida && !cuerpo.muere) {
        marcador.visible = true;
        marcador.position.set(x, 0, z);
        marcador.scale.setScalar(tamano * (cuerpo.anillos ? 6.4 : 3.6) + 0.5 + 0.08 * Math.sin(tiempo * 3));
        marcador.material.rotation = tiempo * 0.4;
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
      fichaTitulo.textContent = sesion.titulo || 'Sin título';
      fichaDatos.textContent = sesion.contexto == null ? 'Sin turnos' : `${enMiles(sesion.contexto)} de contexto${pesada ? ', pasa del umbral' : ''}`;
      fichaCoste.textContent = sesion.coste == null ? '' : enDolares(sesion.coste);
      ficha.classList.toggle('pesada', pesada);
      const aLaIzquierda = conFicha.pantalla.x - caja.x > caja.ancho * 0.62;
      ficha.classList.toggle('izquierda', aLaIzquierda);
      const separacion = conFicha.pantalla.radio * (conFicha.anillos ? 2.3 : 1) + 14;
      colocar(ficha, conFicha.pantalla.x + (aLaIzquierda ? -separacion : separacion), conFicha.pantalla.y);
    }

    if (compositor) compositor.render();
    else renderer.render(escena, camara);
  }
  requestAnimationFrame(cuadro);

  return api;
}
