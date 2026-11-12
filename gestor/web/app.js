'use strict';

// Todo lo que viene de la bóveda o de las sesiones se pinta como texto (textContent), nunca
// como HTML. El navegador solo envía el nombre del proyecto, un identificador y la acción.

const estado = { llave: null, proyectos: [], aviso: 150000, elegido: null, detalle: null };

const lista = document.getElementById('lista');
const principal = document.getElementById('principal');
const aviso = document.getElementById('aviso');

function h(etiqueta, atributos = {}, ...hijos) {
  const nodo = document.createElement(etiqueta);
  for (const [clave, valor] of Object.entries(atributos)) {
    if (valor == null || valor === false) continue;
    if (clave === 'clase') nodo.className = valor;
    else if (clave === 'on') for (const [suceso, funcion] of Object.entries(valor)) nodo.addEventListener(suceso, funcion);
    else nodo.setAttribute(clave, valor === true ? '' : valor);
  }
  for (const hijo of hijos.flat()) {
    if (hijo == null || hijo === false) continue;
    nodo.append(hijo instanceof Node ? hijo : document.createTextNode(String(hijo)));
  }
  return nodo;
}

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
  if (error instanceof SinLlave) pintarSinLlave();
  else avisar(error.message, true);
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
const enDolares = (coste) => `${coste.toFixed(2).replace('.', ',')} $`;
const plural = (n, uno, varios) => `${n} ${n === 1 ? uno : varios}`;

// ---------- Markdown, a nodos de texto ----------

const EN_LINEA = /(`[^`\n]+`|\*\*[^*\n]+\*\*|\*[^*\s][^*\n]*\*|\[\[[^\]\n]+\]\]|\[[^\]\n]+\]\([^)\n]+\))/;

function enLinea(texto) {
  const trozos = document.createDocumentFragment();
  texto.split(EN_LINEA).forEach((parte, indice) => {
    if (!parte) return;
    if (indice % 2 === 0) trozos.append(parte);
    else if (parte.startsWith('`')) trozos.append(h('code', {}, parte.slice(1, -1)));
    else if (parte.startsWith('**')) trozos.append(h('strong', {}, parte.slice(2, -2)));
    else if (parte.startsWith('*')) trozos.append(h('em', {}, parte.slice(1, -1)));
    else if (parte.startsWith('[[')) {
      const [destino, alias] = parte.slice(2, -2).split('|');
      trozos.append(alias || destino.split('/').pop());
    } else trozos.append(parte.slice(1, parte.indexOf('](')));
  });
  return trozos;
}

const ITEM = /^(\s*)([-*]|\d+\.)\s+(.*)$/;

function tabla(filas) {
  const celdas = (fila) => fila.trim().replace(/^\||\|$/g, '').split('|').map((celda) => celda.trim());
  const conCabecera = filas.length > 1 && /^[\s|:-]+$/.test(filas[1]);
  const cuerpo = (conCabecera ? filas.slice(2) : filas).map((fila) =>
    h('tr', {}, celdas(fila).map((celda) => h('td', {}, enLinea(celda)))));
  return h('table', {},
    conCabecera && h('thead', {}, h('tr', {}, celdas(filas[0]).map((celda) => h('th', { scope: 'col' }, enLinea(celda))))),
    h('tbody', {}, cuerpo));
}

function markdown(texto, { sinTitulo = false } = {}) {
  const raiz = h('div', { clase: 'texto-md' });
  const lineas = texto.replace(/<!--[\s\S]*?-->/g, '').split('\n');
  let parrafo = [];
  const cerrarParrafo = () => {
    if (parrafo.length) raiz.append(h('p', {}, enLinea(parrafo.join(' '))));
    parrafo = [];
  };

  let i = 0;
  while (i < lineas.length) {
    const linea = lineas[i];

    if (/^\s*```/.test(linea)) {
      cerrarParrafo();
      const codigo = [];
      i += 1;
      while (i < lineas.length && !/^\s*```/.test(lineas[i])) codigo.push(lineas[i++]);
      i += 1;
      raiz.append(h('pre', {}, h('code', {}, codigo.join('\n'))));
      continue;
    }

    const titulo = linea.match(/^(#{1,6})\s+(.*)$/);
    if (titulo) {
      cerrarParrafo();
      i += 1;
      const nivel = titulo[1].length;
      if (sinTitulo && nivel === 1 && !raiz.childNodes.length) continue;
      raiz.append(h(nivel <= 2 ? 'h3' : nivel === 3 ? 'h4' : 'h5', {}, enLinea(titulo[2])));
      continue;
    }

    if (/^\s*\|/.test(linea)) {
      cerrarParrafo();
      const filas = [];
      while (i < lineas.length && /^\s*\|/.test(lineas[i])) filas.push(lineas[i++]);
      raiz.append(tabla(filas));
      continue;
    }

    if (ITEM.test(linea)) {
      cerrarParrafo();
      const numerada = /^\s*\d/.test(linea);
      const nodoLista = h(numerada ? 'ol' : 'ul');
      while (i < lineas.length && ITEM.test(lineas[i])) {
        const [, sangria, , inicio] = lineas[i].match(ITEM);
        let contenido = inicio;
        i += 1;
        while (i < lineas.length && /^\s+\S/.test(lineas[i]) && !ITEM.test(lineas[i])) contenido += ` ${lineas[i++].trim()}`;
        const nivel = Math.min(2, Math.floor(sangria.length / 2));
        nodoLista.append(h('li', { clase: nivel ? `nivel-${nivel}` : null }, enLinea(contenido)));
      }
      raiz.append(nodoLista);
      continue;
    }

    if (linea.trim()) parrafo.push(linea.trim());
    else cerrarParrafo();
    i += 1;
  }
  cerrarParrafo();
  return raiz;
}

// ---------- Carril de proyectos ----------

function pintarLista() {
  const boton = (proyecto) => h('button', {
    clase: 'proyecto',
    type: 'button',
    'aria-current': proyecto.nombre === estado.elegido ? 'true' : null,
    on: { click: () => elegir(proyecto.nombre) },
  },
    h('span', { clase: 'nombre' }, proyecto.nombre),
    proyecto.tiene_ficha && h('span', { clase: 'datos' }, plural(proyecto.tareas_abiertas, 'tarea abierta', 'tareas abiertas')),
    h('span', { clase: 'datos' }, proyecto.ultima_actividad ? `Última sesión: ${cuando(proyecto.ultima_actividad)}` : 'Sin sesiones'));

  const conFicha = estado.proyectos.filter((proyecto) => proyecto.tiene_ficha);
  const sinFicha = estado.proyectos.filter((proyecto) => !proyecto.tiene_ficha);
  lista.replaceChildren(
    ...conFicha.map(boton),
    ...(sinFicha.length ? [h('h2', {}, 'Sin ficha'), ...sinFicha.map(boton)] : []));
}

// ---------- Proyecto ----------

function seccion(clase, titulo, cuenta, aparte, ...contenido) {
  return h('section', { clase },
    h('header', {}, h('h2', {}, titulo), cuenta && h('span', { clase: 'cuenta' }, cuenta), aparte && h('span', { clase: 'aparte' }, aparte)),
    ...contenido);
}

function pintarCabecera(d) {
  const abrir = h('button', { clase: 'principal', type: 'button' }, d.tiene_ficha ? 'Nueva sesión' : 'Crear ficha');
  abrir.addEventListener('click', () => (d.tiene_ficha
    ? lanzar(abrir, '/api/sesion', {}, 'Sesión nueva abierta en una terminal.')
    : lanzar(abrir, '/api/ficha', {}, 'Sesión abierta en una terminal para redactar la ficha.')));

  const nota = d.tiene_ficha
    ? `Arranca con el resumen de la bóveda: unos ${enMiles(d.arranque.tokens)} tokens.`
    : 'Abre una sesión de Claude Code que redacta la ficha con las plantillas de la bóveda.';

  return h('div', { clase: 'cabecera' },
    h('h1', {}, d.nombre),
    d.resumen && h('p', { clase: 'resumen' }, d.resumen),
    h('p', { clase: 'ruta' },
      h('code', {}, d.ruta),
      d.estado && h('span', { clase: 'estado-proyecto' }, d.estado),
      !d.existe && h('strong', {}, 'Esta carpeta no existe: corrige «ruta» en la ficha.'),
      d.notas && h('a', { href: `obsidian://open?path=${encodeURIComponent(`${d.notas}/Ficha.md`)}` }, 'Abrir en Obsidian')),
    h('div', { clase: 'acciones' }, abrir, h('p', { clase: 'nota' }, nota)));
}

function pintarTareas(d) {
  const abiertas = d.tareas.filter((tarea) => !tarea.hecha).length;
  const hechas = d.tareas.length - abiertas;
  const archivar = hechas > 0 && h('button', { clase: 'texto', type: 'button', on: { click: archivarHechas } },
    hechas === 1 ? 'Archivar la hecha' : `Archivar las ${hechas} hechas`);

  const bloques = [];
  let ambito = null;
  let grupo = null;
  for (const tarea of d.tareas) {
    if (tarea.ambito !== ambito || !grupo) {
      ambito = tarea.ambito;
      grupo = h('ul');
      if (ambito) bloques.push(h('h3', {}, ambito));
      bloques.push(grupo);
    }
    const casilla = h('input', { type: 'checkbox', checked: tarea.hecha, 'data-linea': tarea.linea });
    casilla.addEventListener('change', () => marcar(tarea, casilla));
    grupo.append(h('li', { clase: tarea.hecha ? 'tarea hecha' : 'tarea' },
      h('label', {}, casilla, h('span', { clase: 'texto' },
        enLinea(tarea.texto.replace(/(^|\s)#auto\b/, '').trim()),
        tarea.auto && h('span', { clase: 'etiqueta', title: 'La puede tomar el agente autónomo' }, 'auto')))));
  }
  if (!d.tareas.length) bloques.push(h('p', { clase: 'vacio' }, 'No hay tareas. Se apuntan en Tareas.md, una línea por tarea.'));

  return seccion('tareas', 'Tareas', d.tareas.length ? plural(abiertas, 'abierta', 'abiertas') : null, archivar, ...bloques);
}

function pintarBitacora(d) {
  const entrada = (e) => h('div', { clase: 'entrada' }, h('h3', {}, e.titulo), markdown(e.cuerpo));
  if (!d.bitacora.length) {
    return seccion('bitacora', 'Bitácora', null, null,
      h('p', { clase: 'vacio' }, 'Todavía no hay entradas. Escribe /bitacora al cerrar una sesión y aparecerá aquí.'));
  }
  const [ultima, ...anteriores] = d.bitacora;
  return seccion('bitacora', 'Bitácora', null, null,
    entrada(ultima),
    anteriores.length > 0 && h('details', { clase: 'anteriores' },
      h('summary', {}, plural(anteriores.length, 'entrada anterior', 'entradas anteriores')),
      ...anteriores.map(entrada)));
}

function pintarSesiones(d, animar) {
  if (!d.sesiones.length) {
    return seccion('bloque-sesiones', 'Sesiones', null, null,
      h('p', { clase: 'vacio' }, 'Aún no hay sesiones de Claude Code abiertas en esta carpeta.'));
  }
  const maximo = Math.max(2 * estado.aviso, ...d.sesiones.map((sesion) => sesion.contexto || 0));

  const fila = (sesion) => {
    const pesada = sesion.contexto != null && sesion.contexto >= estado.aviso;
    const barra = h('div', { clase: 'barra' });
    const umbral = h('div', { clase: 'umbral' });
    umbral.style.left = `${(estado.aviso / maximo) * 100}%`;
    const ancho = `${sesion.contexto ? Math.max(1, (sesion.contexto / maximo) * 100) : 0}%`;
    if (animar) requestAnimationFrame(() => requestAnimationFrame(() => { barra.style.width = ancho; }));
    else barra.style.width = ancho;

    const descripcion = sesion.contexto == null
      ? 'Sin turnos'
      : `${enMiles(sesion.contexto)} tokens de contexto, ${pesada ? 'por encima' : 'por debajo'} del umbral`;
    const reanudar = h('button', { clase: 'secundario', type: 'button' }, 'Reanudar');
    reanudar.addEventListener('click', () =>
      lanzar(reanudar, '/api/sesion', { reanudar: sesion.id }, 'Sesión reanudada en una terminal.'));

    return h('tr', {},
      h('td', { clase: 'titulo' }, sesion.titulo || 'Sin título'),
      h('td', { clase: 'cuando', title: new Date(sesion.fecha).toLocaleString('es-ES') }, cuando(sesion.fecha)),
      h('td', { clase: 'rama' }, sesion.rama && h('code', {}, sesion.rama)),
      h('td', { clase: 'celda-peso' },
        h('div', { clase: pesada ? 'peso pesada' : 'peso', role: 'img', 'aria-label': descripcion },
          h('div', { clase: 'via' }, barra, umbral),
          h('span', { clase: 'cifra' }, sesion.contexto == null ? '—' : enMiles(sesion.contexto)))),
      h('td', { clase: 'coste' }, sesion.coste == null ? '' : enDolares(sesion.coste)),
      h('td', {}, reanudar));
  };

  return seccion('bloque-sesiones', 'Sesiones', String(d.sesiones.length), null,
    h('p', { clase: 'leyenda' },
      `La barra es el contexto que arrastra cada sesión y la raya marca los ${enMiles(estado.aviso)} tokens. `
      + 'Pasada la raya sale más barato abrir una sesión nueva, que arranca solo con el resumen de la bóveda.'),
    h('table', { clase: 'sesiones' },
      h('thead', {}, h('tr', {},
        h('th', { scope: 'col' }, 'Sesión'),
        h('th', { scope: 'col' }, 'Última vez'),
        h('th', { scope: 'col' }, 'Rama'),
        h('th', { scope: 'col' }, 'Contexto'),
        h('th', { scope: 'col', clase: 'coste', title: 'Lo que habría costado por API' }, 'Coste'),
        h('th', { scope: 'col', 'aria-label': 'Acción' }))),
      h('tbody', {}, d.sesiones.map(fila))));
}

function pintarFicha(d) {
  return seccion('ficha', 'Ficha', d.actualizada ? `actualizada el ${d.actualizada}` : null, null,
    markdown(d.ficha, { sinTitulo: true }));
}

function pintarProyecto(animar = false) {
  const d = estado.detalle;
  principal.replaceChildren(
    pintarCabecera(d),
    d.tiene_ficha && h('div', { clase: 'dos' }, pintarTareas(d), pintarBitacora(d)),
    pintarSesiones(d, animar),
    d.tiene_ficha && pintarFicha(d));
}

function pintarSinLlave() {
  lista.replaceChildren();
  principal.replaceChildren(h('div', { clase: 'sin-llave' },
    h('h1', {}, 'Este enlace no abre el gestor'),
    h('p', {}, 'Cada vez que arranca, el gestor crea una llave nueva y la pone en el enlace que imprime.'),
    h('p', {}, 'Ejecuta ', h('code', {}, 'gestor'), ' en una terminal y abre ese enlace.')));
}

function pintarSinProyectos() {
  principal.replaceChildren(h('div', { clase: 'sin-llave' },
    h('h1', {}, 'Todavía no hay proyectos'),
    h('p', {}, 'Aparecen aquí las carpetas de tu directorio de proyectos y las fichas de la bóveda.')));
}

// ---------- Acciones ----------

async function cargar(animar = false) {
  const datos = await api('/api/proyectos');
  estado.proyectos = datos.proyectos;
  estado.aviso = datos.aviso_contexto;
  const nombres = estado.proyectos.map((proyecto) => proyecto.nombre);
  if (!nombres.includes(estado.elegido)) {
    const primero = estado.proyectos.find((proyecto) => proyecto.tiene_ficha) || estado.proyectos[0];
    estado.elegido = primero ? primero.nombre : null;
  }
  pintarLista();
  if (!estado.elegido) return pintarSinProyectos();
  estado.detalle = await api(`/api/proyecto?nombre=${encodeURIComponent(estado.elegido)}`);
  pintarProyecto(animar);
}

async function elegir(nombre) {
  estado.elegido = nombre;
  guardado('gestor-proyecto', nombre);
  try {
    await cargar(true);
    window.scrollTo(0, 0);
    principal.focus({ preventScroll: true });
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
  principal.querySelector('section.tareas').replaceWith(pintarTareas(estado.detalle));
  if (lineaConFoco != null) {
    const casilla = principal.querySelector(`section.tareas input[data-linea="${lineaConFoco}"]`);
    if (casilla) casilla.focus();
  }
  const datos = await api('/api/proyectos');
  estado.proyectos = datos.proyectos;
  pintarLista();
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

// ---------- Arranque ----------

estado.llave = leerLlave();
estado.elegido = guardado('gestor-proyecto');
if (!estado.llave) pintarSinLlave();
else {
  cargar(true).catch(fallo);
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden) cargar().catch(fallo);
  });
}
