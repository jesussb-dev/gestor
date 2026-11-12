// La bóveda celeste: el proyecto es un astro y sus sesiones lo orbitan.
//   distancia al centro = contexto que arrastra la sesión (escala de raíz cuadrada)
//   anillo dorado       = umbral a partir del cual conviene abrir una sesión nueva
//   tamaño              = coste de la sesión
//   color               = verde mar si es ligera, coral si pasa del umbral

import * as THREE from './vendor/three.module.js';

const VERDE = 0x5cc8b8;
const CORAL = 0xff6b4a;
const GRIS = 0x8a94b8;
const ORO = 0xf2c14e;
const ASTROS = [0xffd98a, 0xb9d2ff, 0xffb48f, 0xd8c8ff, 0xa8f0dc];

const R_MIN = 3.4;
const R_MAX = 13;
const TAU = Math.PI * 2;
const CAMPO = 42;

function textura(pintar, lado = 128) {
  const lienzo = document.createElement('canvas');
  lienzo.width = lado;
  lienzo.height = lado;
  pintar(lienzo.getContext('2d'), lado);
  const resultado = new THREE.CanvasTexture(lienzo);
  resultado.colorSpace = THREE.SRGBColorSpace;
  return resultado;
}

function texturaHalo() {
  return textura((g, n) => {
    const degradado = g.createRadialGradient(n / 2, n / 2, 0, n / 2, n / 2, n / 2);
    degradado.addColorStop(0, 'rgba(255,255,255,1)');
    degradado.addColorStop(0.22, 'rgba(255,255,255,0.5)');
    degradado.addColorStop(0.55, 'rgba(255,255,255,0.1)');
    degradado.addColorStop(1, 'rgba(255,255,255,0)');
    g.fillStyle = degradado;
    g.fillRect(0, 0, n, n);
  });
}

function texturaAro() {
  return textura((g, n) => {
    g.strokeStyle = '#fff';
    g.lineWidth = n * 0.035;
    g.beginPath();
    g.arc(n / 2, n / 2, n * 0.42, 0, TAU);
    g.stroke();
  }, 256);
}

// Cuatro puntas finas, como el destello de una estrella en una placa fotográfica.
function texturaDestello() {
  return textura((g, n) => {
    g.translate(n / 2, n / 2);
    for (const giro of [0, Math.PI / 2]) {
      g.save();
      g.rotate(giro);
      const degradado = g.createLinearGradient(-n / 2, 0, n / 2, 0);
      degradado.addColorStop(0, 'rgba(255,255,255,0)');
      degradado.addColorStop(0.5, 'rgba(255,255,255,0.95)');
      degradado.addColorStop(1, 'rgba(255,255,255,0)');
      g.fillStyle = degradado;
      g.beginPath();
      g.moveTo(-n / 2, 0);
      g.lineTo(0, -n * 0.011);
      g.lineTo(n / 2, 0);
      g.lineTo(0, n * 0.011);
      g.closePath();
      g.fill();
      g.restore();
    }
  }, 512);
}

// Estela que deja un cuerpo en su órbita: un arco que se afina y se apaga hacia atrás.
function geometriaEstela(radio, ancho, color) {
  const pasos = 40;
  const arco = Math.min(1.5, 6 / radio);
  const tinte = new THREE.Color(color);
  const posicion = new Float32Array((pasos + 1) * 6);
  const colores = new Float32Array((pasos + 1) * 6);
  const indices = [];
  for (let i = 0; i <= pasos; i += 1) {
    const t = i / pasos;
    const angulo = -t * arco;
    const medio = ancho * 0.5 * (1 - t);
    const brillo = 0.7 * (1 - t) ** 2;
    [radio - medio, radio + medio].forEach((r, lado) => {
      const k = (i * 2 + lado) * 3;
      posicion.set([Math.cos(angulo) * r, 0, Math.sin(angulo) * r], k);
      colores.set([tinte.r * brillo, tinte.g * brillo, tinte.b * brillo], k);
    });
    if (i < pasos) indices.push(i * 2, i * 2 + 1, i * 2 + 2, i * 2 + 1, i * 2 + 3, i * 2 + 2);
  }
  const geometria = new THREE.BufferGeometry();
  geometria.setAttribute('position', new THREE.BufferAttribute(posicion, 3));
  geometria.setAttribute('color', new THREE.BufferAttribute(colores, 3));
  geometria.setIndex(indices);
  return geometria;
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

function semillaDe(texto) {
  let valor = 2166136261;
  for (let i = 0; i < texto.length; i += 1) valor = Math.imul(valor ^ texto.charCodeAt(i), 16777619);
  return valor >>> 0;
}

const SOMBREADOR_ESTRELLAS = {
  vertexShader: `
    attribute vec3 aColor;
    attribute float aTam;
    attribute float aFase;
    uniform float uTiempo;
    uniform float uEscala;
    varying vec3 vColor;
    void main() {
      float parpadeo = 0.76 + 0.24 * sin(uTiempo * (0.5 + aFase * 1.9) + aFase * 43.0);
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

function crearCielo(halo, escalaPixel) {
  const cielo = new THREE.Group();
  const rnd = azar(20261112);
  const total = 9000;
  const banda = 16000;
  const n = total + banda;
  const posicion = new Float32Array(n * 3);
  const color = new Float32Array(n * 3);
  const tam = new Float32Array(n);
  const fase = new Float32Array(n);
  const gauss = () => (rnd() + rnd() + rnd() + rnd() - 2) / 2;

  for (let i = 0; i < n; i += 1) {
    const enBanda = i >= total;
    let x;
    let y;
    let z;
    if (enBanda) {
      // Una franja densa alrededor de un círculo máximo: la vía láctea de la bóveda.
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
    const brillo = enBanda ? 0.45 + rnd() * 0.4 : clase < 0.72 ? 0.7 + rnd() * 0.3 : 1;
    const tono = rnd();
    const tinte = tono < 0.55 ? [0.82, 0.88, 1] : tono < 0.85 ? [1, 0.97, 0.9] : [1, 0.84, 0.66];
    color.set(tinte.map((canal) => canal * brillo), i * 3);
    tam[i] = enBanda ? 1.5 + rnd() * 1.5 : clase < 0.72 ? 1.9 + rnd() * 1.5 : clase < 0.95 ? 3.2 + rnd() * 2.2 : 6 + rnd() * 4;
    fase[i] = rnd();
  }

  const geometria = new THREE.BufferGeometry();
  geometria.setAttribute('position', new THREE.BufferAttribute(posicion, 3));
  geometria.setAttribute('aColor', new THREE.BufferAttribute(color, 3));
  geometria.setAttribute('aTam', new THREE.BufferAttribute(tam, 1));
  geometria.setAttribute('aFase', new THREE.BufferAttribute(fase, 1));
  const material = new THREE.ShaderMaterial({
    ...SOMBREADOR_ESTRELLAS,
    uniforms: { uTiempo: { value: 0 }, uEscala: { value: escalaPixel } },
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
  });
  const estrellas = new THREE.Points(geometria, material);
  estrellas.frustumCulled = false;
  cielo.add(estrellas);

  const nubes = [0x3346c8, 0x6a3fc0, 0x1c7f96, 0x8c3a78, 0x2b3aa6, 0x4b2c9c, 0x176a7a];
  nubes.forEach((tinte, i) => {
    const nube = new THREE.Sprite(new THREE.SpriteMaterial({
      map: halo, color: tinte, transparent: true, opacity: 0.2 + rnd() * 0.14,
      blending: THREE.AdditiveBlending, depthWrite: false, depthTest: false,
    }));
    const angulo = (i / nubes.length) * TAU + rnd() * 0.5;
    const latitud = gauss() * 0.2;
    nube.position.set(
      Math.cos(angulo) * Math.cos(latitud) * 360,
      Math.sin(latitud) * 360,
      Math.sin(angulo) * Math.cos(latitud) * 360);
    nube.scale.setScalar(260 + rnd() * 240);
    nube.renderOrder = -2;
    cielo.add(nube);
  });

  cielo.rotation.set(0.5, 0, 0.42);
  return { cielo, material };
}

function anillo(radio, grosor, color, opacidad) {
  const malla = new THREE.Mesh(
    new THREE.RingGeometry(radio - grosor / 2, radio + grosor / 2, 192),
    new THREE.MeshBasicMaterial({
      color, transparent: true, opacity: opacidad, side: THREE.DoubleSide,
      depthWrite: false, blending: THREE.AdditiveBlending,
    }));
  malla.rotation.x = -Math.PI / 2;
  return malla;
}

function soltar(objeto) {
  objeto.traverse((nodo) => {
    // La geometría de los sprites y la de los cuerpos son comunes: no se sueltan.
    if (nodo.isMesh && !nodo.geometry.compartida) nodo.geometry.dispose();
    if (nodo.material) nodo.material.dispose();
  });
  objeto.removeFromParent();
}

const enMiles = (tokens) => (tokens < 10000 ? `${(tokens / 1000).toFixed(1).replace('.', ',')}k` : `${Math.round(tokens / 1000)}k`);

export function crearEscena({ lienzo, visor, capa, reducido = false }) {
  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({ canvas: lienzo, antialias: true, alpha: false, powerPreference: 'high-performance' });
  } catch {
    return null;
  }
  const escalaPixel = Math.min(window.devicePixelRatio || 1, 2);
  renderer.setPixelRatio(escalaPixel);
  renderer.setClearColor(0x050816, 1);

  const escena = new THREE.Scene();
  const camara = new THREE.PerspectiveCamera(CAMPO, 1, 0.1, 2000);
  const halo = texturaHalo();
  const aro = texturaAro();
  const destello = texturaDestello();

  const { cielo, material: materialCielo } = crearCielo(halo, escalaPixel);
  escena.add(cielo);

  // ----- El astro del proyecto -----
  const sistema = new THREE.Group();
  escena.add(sistema);
  const colorAstro = new THREE.Color(ASTROS[0]);
  const colorAstroObjetivo = new THREE.Color(ASTROS[0]);
  const nucleo = new THREE.Mesh(new THREE.SphereGeometry(1.1, 48, 32), new THREE.MeshBasicMaterial({ color: 0xffffff }));
  const resplandor = new THREE.Sprite(new THREE.SpriteMaterial({
    map: halo, color: colorAstro, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false,
  }));
  resplandor.scale.setScalar(10);
  const corona = new THREE.Sprite(new THREE.SpriteMaterial({
    map: halo, color: colorAstro, transparent: true, opacity: 0.2, blending: THREE.AdditiveBlending, depthWrite: false,
  }));
  corona.scale.setScalar(26);
  const puntas = new THREE.Sprite(new THREE.SpriteMaterial({
    map: destello, color: colorAstro, transparent: true, opacity: 0.6, blending: THREE.AdditiveBlending, depthWrite: false,
  }));
  puntas.scale.setScalar(15);
  const luz = new THREE.PointLight(0xfff0d8, 2.6, 0, 0);
  sistema.add(nucleo, resplandor, corona, puntas, luz, new THREE.AmbientLight(0x8f9cff, 0.55));

  const guias = new THREE.Group();
  sistema.add(guias);
  const geometriaCuerpo = new THREE.SphereGeometry(1, 32, 24);
  geometriaCuerpo.compartida = true;
  const marcador = new THREE.Sprite(new THREE.SpriteMaterial({
    map: aro, color: ORO, transparent: true, depthWrite: false, depthTest: false,
  }));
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
  let elevacion = 0.52;
  let elevacionObjetivo = 0.52;
  let distancia = 40;
  let arrastre = null;
  let puntero = { x: 0, y: 0, dentro: false };
  let anterior = performance.now();
  let tiempo = 0;
  let vivo = true;
  const suavizado = (dt, ritmo) => (reducido ? 1 : 1 - Math.exp(-dt * ritmo));

  const api = { alSobrevolar: () => {}, alElegir: () => {} };

  const radioDe = (contexto) => (contexto == null
    ? R_MIN - 0.9
    : R_MIN + Math.sqrt(Math.min(contexto, maximo) / maximo) * (R_MAX - R_MIN));
  const tamanoDe = (coste) => 0.24 + 0.5 * Math.min(1, Math.log10(1 + (coste || 0)) / Math.log10(601));
  const colorDe = (sesion) => (sesion.contexto == null ? GRIS : sesion.contexto >= aviso ? CORAL : VERDE);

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
    guias.add(anillo(radioUmbral, 0.075, ORO, 0.95));
    guias.add(anillo(radioUmbral, 0.7, ORO, 0.07));
    guias.add(anillo((radioUmbral + R_MAX + 1.4) / 2, R_MAX + 1.4 - radioUmbral, CORAL, 0.035));
    marcas.push({ radio: radioUmbral, nodo: etiqueta('marca-anillo limite', enMiles(aviso)) });
    for (let multiplo = 2; multiplo * aviso <= maximo * 1.001; multiplo += 1) {
      const radio = radioDe(multiplo * aviso);
      guias.add(anillo(radio, 0.035, 0xaebcff, 0.2));
      marcas.push({ radio, nodo: etiqueta('marca-anillo', enMiles(multiplo * aviso)) });
    }
  }

  function crearCuerpo(sesion, orden) {
    const color = colorDe(sesion);
    const malla = new THREE.Mesh(geometriaCuerpo, new THREE.MeshStandardMaterial({
      color, roughness: 0.48, metalness: 0.05, emissive: color, emissiveIntensity: 0.38,
    }));
    const brillo = new THREE.Sprite(new THREE.SpriteMaterial({
      map: halo, color, transparent: true, opacity: 0.55, blending: THREE.AdditiveBlending, depthWrite: false,
    }));
    brillo.scale.setScalar(4.6);
    malla.add(brillo);
    const radio = radioDe(sesion.contexto);
    const orbita = anillo(1, 0.03 / radio, 0xb6c2ff, 0.13);
    orbita.scale.setScalar(radio);
    const estela = new THREE.Mesh(geometriaEstela(radio, tamanoDe(sesion.coste) * 1.5, color), new THREE.MeshBasicMaterial({
      vertexColors: true, transparent: true, opacity: 0, side: THREE.DoubleSide,
      depthWrite: false, blending: THREE.AdditiveBlending,
    }));
    estela.visible = !reducido;
    estela.radio = radio;
    sistema.add(malla, orbita, estela);
    return {
      id: sesion.id,
      sesion,
      malla,
      brillo,
      orbita,
      estela,
      radio,
      radioObjetivo: radio,
      angulo: (semillaDe(sesion.id) / 4294967296) * TAU,
      tamano: tamanoDe(sesion.coste),
      escala: 0,
      escalaObjetivo: 1,
      espera: reducido ? 0 : 0.25 + orden * 0.055,
      realce: 0,
      atenuado: 0,
      muere: false,
      cifra: etiqueta('cifra-cuerpo', sesion.contexto == null ? '' : enMiles(sesion.contexto)),
      pantalla: { x: 0, y: 0, radio: 0, visible: false },
    };
  }

  function retirar(cuerpo) {
    soltar(cuerpo.malla);
    soltar(cuerpo.orbita);
    soltar(cuerpo.estela);
    cuerpo.cifra.remove();
  }

  const ficha = document.createElement('div');
  ficha.className = 'ficha-cuerpo';
  ficha.hidden = true;
  const fichaTitulo = document.createElement('strong');
  const fichaDatos = document.createElement('span');
  ficha.append(fichaTitulo, fichaDatos);
  capa.append(ficha);

  // ----- Lo que se pide desde fuera -----
  api.mostrar = ({ proyecto, sesiones, umbral }) => {
    const cambiaProyecto = proyecto !== proyectoActual;
    proyectoActual = proyecto;
    aviso = umbral;
    maximo = Math.max(2 * umbral, ...sesiones.map((sesion) => sesion.contexto || 0));
    trazarGuias();
    colorAstroObjetivo.set(ASTROS[semillaDe(proyecto) % ASTROS.length]);

    const vivos = cuerpos.filter((cuerpo) => !cuerpo.muere);
    const muriendo = cuerpos.filter((cuerpo) => cuerpo.muere);
    const porId = new Map(cambiaProyecto ? [] : vivos.map((cuerpo) => [cuerpo.id, cuerpo]));
    const siguientes = [];
    sesiones.forEach((sesion, orden) => {
      const existente = porId.get(sesion.id);
      if (!existente) {
        siguientes.push(crearCuerpo(sesion, orden));
        return;
      }
      porId.delete(sesion.id);
      existente.sesion = sesion;
      existente.radioObjetivo = radioDe(sesion.contexto);
      existente.tamano = tamanoDe(sesion.coste);
      existente.malla.material.color.set(colorDe(sesion));
      existente.malla.material.emissive.set(colorDe(sesion));
      existente.brillo.material.color.set(colorDe(sesion));
      existente.estela.radio = -1;
      existente.cifra.textContent = sesion.contexto == null ? '' : enMiles(sesion.contexto);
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
  visor.addEventListener('dblclick', () => { azimutObjetivo = Math.round(azimutObjetivo / TAU) * TAU + 0.6; elevacionObjetivo = 0.52; });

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
      camara.aspect = w / al;
    }
    // Sin visor en pantalla (aún no hay proyecto), el astro se centra en la ventana.
    const r = visor.isConnected && visor.offsetWidth ? visor.getBoundingClientRect() : { left: 0, top: 0, width: w, height: al };
    caja.x = r.left;
    caja.y = r.top;
    caja.ancho = Math.max(1, r.width);
    caja.alto = Math.max(1, r.height);
    const cx = r.left + r.width / 2;
    const cy = r.top + r.height / 2;
    camara.setViewOffset(w, al, w / 2 - cx, al / 2 - cy, w, al);

    const borde = R_MAX + 1.6;
    const focal = al / (2 * Math.tan(THREE.MathUtils.degToRad(CAMPO) / 2));
    const necesaria = focal * Math.max(
      borde / (caja.ancho / 2),
      (borde * Math.sin(elevacion) + 1.6) / (caja.alto / 2));
    const objetivo = Math.min(140, Math.max(18, necesaria));
    distancia += (objetivo - distancia) * suavizado(dt, 5);
    camara.updateProjectionMatrix();
  }

  const v = new THREE.Vector3();
  function aPantalla(x, y, z) {
    v.set(x, y, z).project(camara);
    return { x: (v.x * 0.5 + 0.5) * ancho, y: (-v.y * 0.5 + 0.5) * alto, delante: v.z < 1 };
  }

  function colocar(nodo, x, y) {
    nodo.style.transform = `translate(${Math.round(x - caja.x)}px, ${Math.round(y - caja.y)}px)`;
  }

  function cuadro(ahora) {
    if (!vivo) return;
    requestAnimationFrame(cuadro);
    const dt = Math.min(0.05, (ahora - anterior) / 1000);
    anterior = ahora;
    if (!reducido) tiempo += dt;

    // Cámara
    if (!arrastre && !reducido) azimutObjetivo += dt * 0.018;
    const desvioX = puntero.dentro && !arrastre && !reducido ? ((puntero.x - caja.x) / caja.ancho - 0.5) * 0.12 : 0;
    const desvioY = puntero.dentro && !arrastre && !reducido ? ((puntero.y - caja.y) / caja.alto - 0.5) * 0.08 : 0;
    azimut += (azimutObjetivo - desvioX - azimut) * suavizado(dt, 4);
    elevacion += (elevacionObjetivo + desvioY - elevacion) * suavizado(dt, 4);
    encuadrar(dt);
    camara.position.set(
      distancia * Math.cos(elevacion) * Math.sin(azimut),
      distancia * Math.sin(elevacion),
      distancia * Math.cos(elevacion) * Math.cos(azimut));
    camara.lookAt(0, 0, 0);
    camara.updateMatrixWorld();

    // Cielo y astro
    materialCielo.uniforms.uTiempo.value = tiempo;
    cielo.rotation.y += reducido ? 0 : dt * 0.0035;
    colorAstro.lerp(colorAstroObjetivo, suavizado(dt, 3));
    resplandor.material.color.copy(colorAstro);
    corona.material.color.copy(colorAstro);
    const pulso = 1 + 0.035 * Math.sin(tiempo * 1.3);
    resplandor.scale.setScalar(10 * pulso);
    puntas.material.color.copy(colorAstro);
    puntas.scale.setScalar(15 * pulso);
    puntas.material.rotation = tiempo * 0.02;
    corona.scale.setScalar(26 * (2 - pulso));

    // Rótulos de los anillos: en el extremo derecho de cada elipse, vista desde la cámara.
    const derechaX = Math.cos(azimut);
    const derechaZ = -Math.sin(azimut);
    for (const marca of marcas) {
      const p = aPantalla(derechaX * marca.radio, 0, derechaZ * marca.radio);
      marca.x = p.x + 6;
      marca.y = p.y - 9;
      colocar(marca.nodo, marca.x, marca.y);
    }
    // Si dos rótulos se pisan (anillos muy juntos en esta vista), solo queda el más interior.
    let ultimaVisible = null;
    for (const marca of marcas) {
      const pisa = ultimaVisible && Math.abs(marca.x - ultimaVisible.x) < 42 && Math.abs(marca.y - ultimaVisible.y) < 14;
      marca.nodo.hidden = Boolean(pisa);
      if (!pisa) ultimaVisible = marca;
    }

    // Cuerpos
    const focoId = sobre || resaltada;
    marcador.visible = false;
    for (const cuerpo of cuerpos) {
      if (cuerpo.espera > 0) cuerpo.espera -= dt;
      const objetivo = cuerpo.espera > 0 ? 0 : cuerpo.escalaObjetivo;
      cuerpo.escala += (objetivo - cuerpo.escala) * suavizado(dt, cuerpo.muere ? 12 : 7);
      cuerpo.radio += (cuerpo.radioObjetivo - cuerpo.radio) * suavizado(dt, 4);
      const destacado = cuerpo.id === focoId || cuerpo.id === elegida;
      cuerpo.realce += ((destacado ? 1 : 0) - cuerpo.realce) * suavizado(dt, 12);
      const fuera = visibles && !visibles.has(cuerpo.id);
      cuerpo.atenuado += ((fuera ? 1 : 0) - cuerpo.atenuado) * suavizado(dt, 10);
      if (!reducido) cuerpo.angulo += dt * 0.07 * (R_MIN / cuerpo.radio) ** 1.5;

      const x = Math.cos(cuerpo.angulo) * cuerpo.radio;
      const z = Math.sin(cuerpo.angulo) * cuerpo.radio;
      const tamano = cuerpo.tamano * cuerpo.escala * (1 + 0.35 * cuerpo.realce);
      cuerpo.malla.position.set(x, 0, z);
      cuerpo.malla.scale.setScalar(Math.max(0.0001, tamano));
      cuerpo.malla.material.emissiveIntensity = (0.38 + 0.5 * cuerpo.realce) * (1 - 0.8 * cuerpo.atenuado);
      cuerpo.malla.material.opacity = 1 - 0.75 * cuerpo.atenuado;
      cuerpo.malla.material.transparent = cuerpo.atenuado > 0.01;
      cuerpo.brillo.material.opacity = (0.55 + 0.35 * cuerpo.realce) * (1 - 0.85 * cuerpo.atenuado);
      cuerpo.orbita.scale.setScalar(cuerpo.radio);
      if (Math.abs(cuerpo.estela.radio - cuerpo.radio) > 0.04) {
        cuerpo.estela.geometry.dispose();
        cuerpo.estela.geometry = geometriaEstela(cuerpo.radio, cuerpo.tamano * 1.5, colorDe(cuerpo.sesion));
        cuerpo.estela.radio = cuerpo.radio;
      }
      cuerpo.estela.rotation.y = -cuerpo.angulo;
      cuerpo.estela.material.opacity = cuerpo.escala * (1 - 0.85 * cuerpo.atenuado);
      cuerpo.orbita.material.opacity = (0.13 + 0.35 * cuerpo.realce) * cuerpo.escala * (1 - 0.7 * cuerpo.atenuado);

      const p = aPantalla(x, 0, z);
      const borde = aPantalla(x, tamano, z);
      cuerpo.pantalla = {
        x: p.x, y: p.y, radio: Math.abs(borde.y - p.y),
        visible: p.delante && cuerpo.escala > 0.4 && !fuera,
      };
      if (!cuerpo.muere) {
        const cx = p.x + cuerpo.pantalla.radio + 7;
        const cy = p.y - 8;
        const pisa = marcas.some((marca) => !marca.nodo.hidden && Math.abs(marca.x - cx) < 44 && Math.abs(marca.y - cy) < 15);
        cuerpo.cifra.hidden = !cuerpo.pantalla.visible || destacado || pisa;
        if (!cuerpo.cifra.hidden) colocar(cuerpo.cifra, cx, cy);
      }
      if (cuerpo.id === elegida && !cuerpo.muere) {
        marcador.visible = true;
        marcador.position.set(x, 0, z);
        marcador.scale.setScalar(tamano * 3.4 + 0.5 + 0.08 * Math.sin(tiempo * 3));
      }
    }
    const muertos = cuerpos.filter((cuerpo) => cuerpo.muere && cuerpo.escala < 0.02);
    if (muertos.length) {
      muertos.forEach(retirar);
      cuerpos = cuerpos.filter((cuerpo) => !muertos.includes(cuerpo));
    }

    // Ficha del cuerpo bajo el puntero, o del elegido.
    const conFicha = cuerpos.find((cuerpo) => cuerpo.id === (focoId || elegida) && !cuerpo.muere && cuerpo.pantalla.visible);
    ficha.hidden = !conFicha;
    if (conFicha) {
      const { sesion } = conFicha;
      fichaTitulo.textContent = sesion.titulo || 'Sin título';
      fichaDatos.textContent = sesion.contexto == null
        ? 'Sin turnos'
        : `${enMiles(sesion.contexto)} de contexto${sesion.contexto >= aviso ? ', pasa del umbral' : ''}`;
      ficha.classList.toggle('pesada', sesion.contexto != null && sesion.contexto >= aviso);
      const aLaIzquierda = conFicha.pantalla.x - caja.x > caja.ancho * 0.62;
      ficha.classList.toggle('izquierda', aLaIzquierda);
      colocar(ficha, conFicha.pantalla.x + (aLaIzquierda ? -14 : 14) - (aLaIzquierda ? conFicha.pantalla.radio : -conFicha.pantalla.radio), conFicha.pantalla.y);
    }

    renderer.render(escena, camara);
  }
  requestAnimationFrame(cuadro);

  return api;
}
