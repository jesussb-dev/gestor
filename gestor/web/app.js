// Cabina del gestor. Todo lo que viene de la bóveda o de las sesiones se pinta como texto,
// nunca como HTML. El navegador solo envía el nombre del proyecto, un identificador y la acción.

import { h, icono, enLinea, markdown } from './md.js';
import { crearEscena } from './escena.js';

const estado = {
  llave: null, proyectos: [], aviso: 150000, elegido: null, detalle: null,
  pestana: 'tareas', busqueda: '', sesion: null,
};

const barraProyectos = document.getElementById('proyectos');
const principal = document.getElementById('principal');
const aviso = document.getElementById('aviso');
const buscar = document.getElementById('buscar');
const botonActualizar = document.getElementById('actualizar');

const MAS = ['M12 5v14', 'M5 12h14'];
const FUERA = ['M14 5h5v5', 'M19 5l-8 8', 'M12 7H7a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h8a2 2 0 0 0 2-2v-5'];

// Piezas que no se vuelven a crear: la escena 3D guarda referencias al visor y a su capa.
const capa = h('div', { clase: 'capa', 'aria-hidden': 'true' });
const leyenda = h('ul', { clase: 'leyenda' });
const visor = h('div', { clase: 'visor', role: 'img', 'aria-label': 'Las sesiones del proyecto, en órbita según el contexto que arrastran' },
  capa, leyenda, h('p', { clase: 'pista' }, 'Arrastra para girar'));
const identidad = h('section', { clase: 'panel identidad', 'aria-label': 'Proyecto' });
const panelSesiones = h('section', { clase: 'panel sesiones', 'aria-label': 'Sesiones' });
const lateral = h('section', { clase: 'panel lateral', 'aria-label': 'Notas del proyecto' });
const cabina = h('div', { clase: 'cabina' }, identidad, h('div', { clase: 'centro' }, visor, panelSesiones), lateral);

const reducido = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
const escena = crearEscena({ lienzo: document.getElementById('cielo'), visor, capa, reducido });
if (!escena) document.body.classList.add('sin-3d');

// ---------- Llave y API ----------

function guardado(clave, valor) {
  try {
    if (valor === undefined) return sessionStorage.getItem(clave);
    sessionStorage.setItem(clave, valor);
  } catch {
    // Sin almacenamiento (ventana privada): se sigue con lo que hay en memoria.
  }
  return null;
}

function leerLlave() {
  const traida = location.hash.match(/^#t=([\w-]+)$/);
  if (!traida) return guardado('gestor-llave');
  guardado('gestor-llave', traida[1]);
  history.replaceState(null, '', location.pathname);
  return traida[1];
}

class SinLlave extends Error {}

async function api(ruta, cuerpo) {
  const opciones = { headers: { 'X-Gestor-Token': estado.llave || '' } };
  if (cuerpo) {
    opciones.method = 'POST';
    opciones.headers['Content-Type'] = 'application/json';
    opciones.body = JSON.stringify(cuerpo);
  }
  let respuesta;
  try {
    respuesta = await fetch(ruta, opciones);
  } catch {
    throw new Error('El gestor no responde. Comprueba que sigue en marcha en su terminal.');
  }
  const datos = await respuesta.json().catch(() => ({}));
  if (respuesta.status === 403) throw new SinLlave();
  if (!respuesta.ok) {
    const error = new Error(datos.error || `El gestor respondió con un error ${respuesta.status}.`);
    error.estado = respuesta.status;
    throw error;
  }
  return datos;
}

let relojAviso;
function avisar(texto, esError = false) {
  aviso.textContent = texto;
  aviso.className = esError ? 'error' : '';
  aviso.hidden = false;
  clearTimeout(relojAviso);
  relojAviso = setTimeout(() => { aviso.hidden = true; }, esError ? 8000 : 4000);
}

function fallo(error) {
  if (error instanceof SinLlave) {
    pintarMensaje('Este enlace no abre el gestor',
      'Cada vez que arranca, el gestor crea una llave nueva y la pone en el enlace que imprime.',
      h('span', {}, 'Ejecuta ', h('code', {}, 'gestor'), ' en una terminal y abre ese enlace.'));
  } else avisar(error.message, true);
}

// ---------- Formatos ----------

function cuando(iso) {
  const fecha = new Date(iso);
  if (Number.isNaN(fecha.getTime())) return '';
  const medianoche = (d) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
  const dias = Math.round((medianoche(new Date()) - medianoche(fecha)) / 86400000);
  if (dias <= 0) return `hoy, ${fecha.toLocaleTimeString('es-ES', { hour: '2-digit', minute: '2-digit' })}`;
  if (dias === 1) return 'ayer';
  if (dias < 31) return `hace ${dias} días`;
  return fecha.toLocaleDateString('es-ES', { day: 'numeric', month: 'short', year: 'numeric' });
}

function enMiles(tokens) {
  if (tokens < 1000) return String(tokens);
  if (tokens < 10000) return `${(tokens / 1000).toFixed(1).replace('.', ',')}k`;
  return `${Math.round(tokens / 1000)}k`;
}

const enDolares = (coste) => `${coste.toLocaleString('es-ES', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} $`;
const plural = (n, uno, varios) => `${n} ${n === 1 ? uno : varios}`;
const plano = (texto) => texto.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
const coincide = (texto) => !estado.busqueda || plano(texto).includes(estado.busqueda);
const esPesada = (sesion) => sesion.contexto != null && sesion.contexto >= estado.aviso;

// ---------- Barra de proyectos ----------

function pintarBarra() {
  barraProyectos.replaceChildren(...estado.proyectos.map((proyecto) => h('button', {
    clase: proyecto.tiene_ficha ? 'proyecto' : 'proyecto sin-ficha',
    type: 'button',
    'aria-current': proyecto.nombre === estado.elegido ? 'true' : null,
    title: proyecto.resumen || 'Carpeta sin ficha en la bóveda',
    on: { click: () => elegir(proyecto.nombre) },
  },
    proyecto.nombre,
    proyecto.tiene_ficha
      ? h('span', { clase: 'insignia', title: plural(proyecto.tareas_abiertas, 'tarea abierta', 'tareas abiertas') }, proyecto.tareas_abiertas)
      : h('span', { clase: 'insignia hueca' }, 'sin ficha'))));
}

// ---------- Columna izquierda: qué es y por dónde seguir ----------

function fraseDePeso(sesiones) {
  const total = sesiones.length;
  const pesadas = sesiones.filter(esPesada).length;
  const umbral = `${enMiles(estado.aviso)} tokens`;
  if (!pesadas) return h('p', {}, total === 1 ? `Su única sesión no llega a ${umbral}.` : `Ninguna de las ${total} sesiones llega a ${umbral}.`);
  if (total === 1) return h('p', {}, h('strong', { clase: 'pesado' }, 'Su única sesión'), ` pasa de ${umbral}.`);
  return h('p', {}, h('strong', { clase: 'pesado' }, String(pesadas)), ` de las ${total} sesiones ${pesadas === 1 ? 'pasa' : 'pasan'} de ${umbral}.`);
}

function pintarIdentidad() {
  const d = estado.detalle;
  const abrir = h('button', { clase: 'principal', type: 'button' }, icono(MAS, 18), d.tiene_ficha ? 'Nueva sesión' : 'Crear ficha');
  abrir.addEventListener('click', () => (d.tiene_ficha
    ? lanzar(abrir, '/api/sesion', {}, 'Sesión nueva abierta en una terminal.')
    : lanzar(abrir, '/api/ficha', {}, 'Sesión abierta en una terminal para redactar la ficha.')));
  const nota = d.tiene_ficha
    ? `Arranca con el resumen de la bóveda: unos ${enMiles(d.arranque.tokens)} tokens.`
    : 'Abre una sesión de Claude Code que redacta la ficha con las plantillas de la bóveda.';
  const coste = d.sesiones.reduce((suma, sesion) => suma + (sesion.coste || 0), 0);

  // Lo siguiente que toca: lo que dejó apuntado la bitácora o, si no, la primera tarea abierta.
  const primera = d.tareas.find((tarea) => !tarea.hecha);
  let siguiente = null;
  if (d.seguir_por) {
    siguiente = { titulo: 'Por dónde seguir', texto: d.seguir_por.texto, pie: d.seguir_por.entrada, pestana: 'bitacora' };
  } else if (primera) {
    siguiente = { titulo: 'Lo primero de la lista', texto: primera.texto.split(' → ')[0], pie: 'Ver todas las tareas', pestana: 'tareas' };
  }

  const ultima = d.sesiones[0];
  let bloqueUltima = null;
  if (ultima) {
    const reanudar = h('button', { clase: 'secundario', type: 'button' }, 'Reanudar');
    reanudar.addEventListener('click', () =>
      lanzar(reanudar, '/api/sesion', { reanudar: ultima.id }, 'Sesión reanudada en una terminal.'));
    const peso = ultima.contexto == null ? 'sin turnos' : `${enMiles(ultima.contexto)} de contexto`;
    bloqueUltima = h('div', { clase: 'ultima' },
      h('h2', {}, 'Última sesión'),
      h('p', { clase: 'titulo-ultima' }, ultima.titulo || 'Sin título'),
      h('p', { clase: esPesada(ultima) ? 'dato pesado' : 'dato' },
        `${cuando(ultima.fecha)}, ${peso}.${esPesada(ultima) ? ' Pasa del umbral: sale más barato abrir una nueva.' : ''}`),
      reanudar);
  }

  identidad.replaceChildren(h('div', { clase: 'desplaza' },
    h('h1', {}, d.nombre),
    d.resumen && h('p', { clase: 'resumen' }, d.resumen),
    h('p', { clase: 'meta' },
      d.estado && h('span', { clase: 'estado-proyecto' }, d.estado),
      h('code', {}, d.ruta.replace(/^\/home\/[^/]+/, '~'))),
    !d.existe && h('p', { clase: 'alerta' }, 'Esta carpeta no existe: corrige «ruta» en la ficha.'),
    h('div', { clase: 'arranque' }, abrir, h('p', { clase: 'nota' }, nota)),
    siguiente && h('div', { clase: 'seguir' },
      h('h2', {}, siguiente.titulo),
      h('p', {}, enLinea(siguiente.texto)),
      h('button', { clase: 'texto', type: 'button', on: { click: () => cambiarPestana(siguiente.pestana) } }, siguiente.pie)),
    bloqueUltima,
    d.sesiones.length > 0 && h('div', { clase: 'balance' },
      fraseDePeso(d.sesiones),
      coste > 0 && h('p', {}, 'Coste total según Claude Code: ', h('strong', {}, enDolares(coste)), '.')),
    d.notas && h('a', { clase: 'obsidian', href: `obsidian://open?path=${encodeURIComponent(`${d.notas}/Ficha.md`)}` },
      icono(FUERA, 15), 'Abrir en Obsidian')));
}

// ---------- Centro: sesiones ----------

function pintarLeyenda() {
  leyenda.replaceChildren(
    h('li', {}, h('span', { clase: 'glifo lejos' }), 'Más lejos del astro, más contexto'),
    h('li', {}, h('span', { clase: 'glifo grande' }), 'Más grande, más coste'),
    h('li', {}, h('span', { clase: 'glifo anillo' }), `Anillo dorado: ${enMiles(estado.aviso)} tokens`));
}

function pintarSesiones() {
  const d = estado.detalle;
  const filtradas = d.sesiones.filter((sesion) => coincide(`${sesion.titulo} ${sesion.rama}`));
  const maximo = Math.max(2 * estado.aviso, ...d.sesiones.map((sesion) => sesion.contexto || 0));

  const fila = (sesion) => {
    const barra = h('span', { clase: 'lleno' });
    barra.style.width = `${sesion.contexto ? Math.max(1.5, (sesion.contexto / maximo) * 100) : 0}%`;
    const umbral = h('span', { clase: 'umbral' });
    umbral.style.left = `${(estado.aviso / maximo) * 100}%`;
    const clase = sesion.contexto == null ? 'vacia' : esPesada(sesion) ? 'pesada' : 'ligera';

    const elegir = h('button', {
      clase: 'fila', type: 'button', 'aria-pressed': estado.sesion === sesion.id ? 'true' : 'false',
      on: { click: () => elegirSesion(estado.sesion === sesion.id ? null : sesion.id) },
    },
      h('span', { clase: `punto ${clase}` }),
      h('span', { clase: 'nombre' },
        h('span', { clase: 'titulo' }, sesion.titulo || 'Sin título'),
        h('span', { clase: 'sub' },
          h('span', { title: new Date(sesion.fecha).toLocaleString('es-ES') }, cuando(sesion.fecha)),
          sesion.rama && h('code', {}, sesion.rama))),
      h('span', { clase: `peso ${clase}`, title: sesion.contexto == null ? 'Sin turnos' : `${sesion.contexto.toLocaleString('es-ES')} tokens de contexto` },
        h('span', { clase: 'via' }, barra, umbral),
        h('span', { clase: 'cifra' }, sesion.contexto == null ? '—' : enMiles(sesion.contexto))),
      h('span', { clase: 'coste' }, sesion.coste == null ? '' : enDolares(sesion.coste)));

    const reanudar = h('button', { clase: 'secundario', type: 'button' }, 'Reanudar');
    reanudar.addEventListener('click', () =>
      lanzar(reanudar, '/api/sesion', { reanudar: sesion.id }, 'Sesión reanudada en una terminal.'));

    return h('li', {
      clase: estado.sesion === sesion.id ? 'elegida' : null,
      'data-id': sesion.id,
      on: {
        pointerenter: () => escena && escena.resaltar(sesion.id),
        pointerleave: () => escena && escena.resaltar(null),
      },
    }, elegir, reanudar);
  };

  const cuenta = estado.busqueda ? `${filtradas.length} de ${d.sesiones.length}` : String(d.sesiones.length);
  let contenido;
  if (!d.sesiones.length) contenido = h('p', { clase: 'vacio' }, 'Aún no hay sesiones de Claude Code en esta carpeta. La primera la abre el botón «Nueva sesión».');
  else if (!filtradas.length) contenido = h('p', { clase: 'vacio' }, `Ninguna sesión contiene «${buscar.value.trim()}».`);
  else contenido = h('ul', { clase: 'lista-sesiones' }, filtradas.map(fila));

  const previo = panelSesiones.querySelector('.desplaza');
  const altura = previo ? previo.scrollTop : 0;
  panelSesiones.replaceChildren(
    h('header', {},
      h('h2', {}, 'Sesiones'),
      d.sesiones.length > 0 && h('span', { clase: 'cuenta' }, cuenta),
      d.sesiones.length > 0 && h('p', { clase: 'claves' },
        h('span', { clase: 'punto ligera' }), 'ligera',
        h('span', { clase: 'punto pesada' }), `pasa de ${enMiles(estado.aviso)}`)),
    h('div', { clase: 'desplaza' }, contenido));
  panelSesiones.querySelector('.desplaza').scrollTop = altura;

  if (escena) escena.filtrar(estado.busqueda ? new Set(filtradas.map((sesion) => sesion.id)) : null);
}

function elegirSesion(id, desdeLaEscena = false) {
  estado.sesion = id;
  for (const fila of panelSesiones.querySelectorAll('li[data-id]')) {
    const elegida = fila.dataset.id === id;
    fila.classList.toggle('elegida', elegida);
    fila.querySelector('.fila').setAttribute('aria-pressed', elegida ? 'true' : 'false');
    if (elegida && desdeLaEscena) fila.scrollIntoView({ block: 'nearest', behavior: reducido ? 'auto' : 'smooth' });
  }
  if (escena) escena.seleccionar(id);
}

if (escena) {
  escena.alElegir = (id) => elegirSesion(id, true);
  escena.alSobrevolar = (id) => {
    for (const fila of panelSesiones.querySelectorAll('li[data-id]')) fila.classList.toggle('sobre', fila.dataset.id === id);
  };
}

// ---------- Columna derecha: tareas, bitácora y ficha ----------

function vistaTareas(d) {
  const abiertas = d.tareas.filter((tarea) => !tarea.hecha);
  const hechas = d.tareas.length - abiertas.length;
  const deArranque = new Set(abiertas.slice(0, 5).map((tarea) => tarea.linea));
  const visibles = d.tareas.filter((tarea) => coincide(`${tarea.texto} ${tarea.ambito}`));
  const bloques = [];

  if (!d.tareas.length) return h('p', { clase: 'vacio' }, 'No hay tareas. Se apuntan en Tareas.md, una línea por tarea.');
  if (!visibles.length) return h('p', { clase: 'vacio' }, `Ninguna tarea contiene «${buscar.value.trim()}».`);
  if (!estado.busqueda && abiertas.length) {
    bloques.push(h('p', { clase: 'leyenda-tareas' }, h('span', { clase: 'marca-arranque' }),
      abiertas.length > 5 ? 'Las cinco primeras entran en el resumen de arranque.' : 'Todas entran en el resumen de arranque.'));
  }

  let ambito = null;
  let grupo = null;
  for (const tarea of visibles) {
    if (tarea.ambito !== ambito || !grupo) {
      ambito = tarea.ambito;
      grupo = h('ul', { clase: 'tareas' });
      if (ambito) bloques.push(h('h3', {}, ambito));
      bloques.push(grupo);
    }
    const texto = tarea.texto.replace(/(^|\s)#auto\b/, '').trim();
    const corte = texto.indexOf(' → ');
    const casilla = h('input', { type: 'checkbox', checked: tarea.hecha, 'data-linea': tarea.linea });
    casilla.addEventListener('change', () => marcar(tarea, casilla));
    const clases = ['tarea', tarea.hecha && 'hecha', deArranque.has(tarea.linea) && 'de-arranque'].filter(Boolean).join(' ');
    grupo.append(h('li', { clase: clases },
      h('label', {}, casilla, h('span', { clase: 'cuerpo' },
        h('span', { clase: 'que' }, enLinea(corte < 0 ? texto : texto.slice(0, corte)),
          tarea.auto && h('span', { clase: 'etiqueta', title: 'La puede tomar el agente autónomo' }, 'auto')),
        corte >= 0 && h('span', { clase: 'donde' }, enLinea(texto.slice(corte + 3)))))));
  }

  if (hechas > 0) {
    bloques.push(h('button', { clase: 'secundario archivar', type: 'button', on: { click: archivarHechas } },
      hechas === 1 ? 'Archivar la tarea hecha' : `Archivar las ${hechas} tareas hechas`));
  }
  return bloques;
}

function vistaBitacora(d) {
  if (!d.bitacora.length) return h('p', { clase: 'vacio' }, 'Todavía no hay entradas. Escribe /bitacora al cerrar una sesión y aparecerá aquí.');
  return h('ol', { clase: 'bitacora' }, d.bitacora.map((entrada) =>
    h('li', {}, h('h3', {}, entrada.titulo), markdown(entrada.cuerpo))));
}

function vistaFicha(d) {
  return [
    d.actualizada && h('p', { clase: 'leyenda-tareas' }, `Actualizada el ${d.actualizada}`),
    markdown(d.ficha, { sinTitulo: true }),
  ];
}

function pintarLateral(conservar = false) {
  const d = estado.detalle;
  if (!d.tiene_ficha) {
    lateral.replaceChildren(h('div', { clase: 'desplaza' },
      h('h2', { clase: 'titulo-vacio' }, 'Sin ficha todavía'),
      h('p', { clase: 'vacio' }, 'Esta carpeta no tiene notas en la bóveda. Con su ficha aparecerán aquí sus tareas y su bitácora, y las sesiones nuevas arrancarán con un resumen.')));
    return;
  }
  const previo = lateral.querySelector('.desplaza');
  const altura = conservar && previo ? previo.scrollTop : 0;
  const abiertas = d.tareas.filter((tarea) => !tarea.hecha).length;
  const pestana = (id, nombre, cuenta) => h('button', {
    type: 'button', role: 'tab', 'aria-selected': estado.pestana === id ? 'true' : 'false',
    on: { click: () => cambiarPestana(id) },
  }, nombre, cuenta != null && h('span', { clase: 'insignia' }, cuenta));
  const vista = { tareas: vistaTareas, bitacora: vistaBitacora, ficha: vistaFicha }[estado.pestana](d);

  lateral.replaceChildren(
    h('div', { clase: 'pestanas', role: 'tablist' },
      pestana('tareas', 'Tareas', abiertas), pestana('bitacora', 'Bitácora'), pestana('ficha', 'Ficha')),
    h('div', { clase: `desplaza vista-${estado.pestana}`, role: 'tabpanel' }, vista));
  lateral.querySelector('.desplaza').scrollTop = altura;
}

function cambiarPestana(id) {
  estado.pestana = id;
  guardado('gestor-pestana', id);
  pintarLateral();
}

// ---------- Pantalla ----------

function pintarMensaje(titulo, ...parrafos) {
  barraProyectos.replaceChildren();
  principal.replaceChildren(h('div', { clase: 'mensaje' }, h('h1', {}, titulo), parrafos.map((parrafo) => h('p', {}, parrafo))));
}

function pintarTodo() {
  if (!cabina.isConnected) {
    principal.replaceChildren(cabina);
    if (!reducido) cabina.classList.add('entrando');
  }
  pintarBarra();
  pintarIdentidad();
  pintarLeyenda();
  pintarSesiones();
  pintarLateral(true);
  if (escena) {
    escena.mostrar({ proyecto: estado.detalle.nombre, sesiones: estado.detalle.sesiones, umbral: estado.aviso });
    escena.seleccionar(estado.sesion);
  }
}

// ---------- Acciones ----------

async function cargar() {
  botonActualizar.classList.add('girando');
  try {
    const datos = await api('/api/proyectos');
    estado.proyectos = datos.proyectos;
    estado.aviso = datos.aviso_contexto;
    if (!estado.proyectos.some((proyecto) => proyecto.nombre === estado.elegido)) {
      const primero = estado.proyectos.find((proyecto) => proyecto.tiene_ficha) || estado.proyectos[0];
      estado.elegido = primero ? primero.nombre : null;
    }
    if (!estado.elegido) {
      pintarMensaje('Todavía no hay proyectos', 'Aparecen aquí las carpetas de tu directorio de proyectos y las fichas de la bóveda.');
      return;
    }
    estado.detalle = await api(`/api/proyecto?nombre=${encodeURIComponent(estado.elegido)}`);
    if (!estado.detalle.sesiones.some((sesion) => sesion.id === estado.sesion)) estado.sesion = null;
    pintarTodo();
  } finally {
    botonActualizar.classList.remove('girando');
  }
}

async function elegir(nombre) {
  if (nombre === estado.elegido) return;
  estado.elegido = nombre;
  estado.sesion = null;
  guardado('gestor-proyecto', nombre);
  try {
    await cargar();
    for (const zona of cabina.querySelectorAll('.desplaza')) zona.scrollTop = 0;
    window.scrollTo(0, 0);
  } catch (error) {
    fallo(error);
  }
}

async function lanzar(boton, ruta, extra, hecho) {
  boton.disabled = true;
  try {
    await api(ruta, { proyecto: estado.elegido, ...extra });
    avisar(hecho);
  } catch (error) {
    fallo(error);
  } finally {
    setTimeout(() => { boton.disabled = false; }, 1500);
  }
}

async function repintarTareas(tareas, lineaConFoco) {
  estado.detalle.tareas = tareas;
  pintarLateral(true);
  if (lineaConFoco != null) {
    const casilla = lateral.querySelector(`input[data-linea="${lineaConFoco}"]`);
    if (casilla) casilla.focus();
  }
  const datos = await api('/api/proyectos');
  estado.proyectos = datos.proyectos;
  pintarBarra();
}

async function marcar(tarea, casilla) {
  casilla.disabled = true;
  try {
    const datos = await api('/api/tarea', {
      proyecto: estado.elegido, linea: tarea.linea, texto: tarea.texto, hecha: casilla.checked,
    });
    await repintarTareas(datos.tareas, tarea.linea);
  } catch (error) {
    fallo(error);
    if (!(error instanceof SinLlave)) cargar().catch(fallo);
  }
}

async function archivarHechas() {
  try {
    const datos = await api('/api/archivar', { proyecto: estado.elegido });
    await repintarTareas(datos.tareas);
    avisar(datos.movidas === 1 ? 'Tarea archivada en Tareas-hechas.md.' : `${datos.movidas} tareas archivadas en Tareas-hechas.md.`);
  } catch (error) {
    fallo(error);
  }
}

// ---------- Buscador y teclado ----------

buscar.addEventListener('input', () => {
  estado.busqueda = plano(buscar.value.trim());
  if (!estado.detalle) return;
  pintarSesiones();
  if (estado.detalle.tiene_ficha && estado.pestana === 'tareas') pintarLateral();
});

document.addEventListener('keydown', (suceso) => {
  const escribiendo = /^(INPUT|TEXTAREA|SELECT)$/.test(suceso.target.tagName);
  if (suceso.key === '/' && !escribiendo && !suceso.ctrlKey && !suceso.metaKey && !suceso.altKey) {
    suceso.preventDefault();
    buscar.focus();
    buscar.select();
  } else if (suceso.key === 'Escape' && suceso.target === buscar && buscar.value) {
    buscar.value = '';
    buscar.dispatchEvent(new Event('input'));
  }
});

botonActualizar.addEventListener('click', () => cargar().catch(fallo));

// ---------- Arranque ----------

estado.llave = leerLlave();
estado.elegido = guardado('gestor-proyecto');
estado.pestana = ['tareas', 'bitacora', 'ficha'].includes(guardado('gestor-pestana')) ? guardado('gestor-pestana') : 'tareas';
if (!estado.llave) fallo(new SinLlave());
else {
  cargar().catch(fallo);
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden) cargar().catch(fallo);
  });
}
