// Cabina de ManAgents. Todo lo que viene de la bóveda o de las sesiones se pinta como texto,
// nunca como HTML. El navegador solo envía el nombre del proyecto, un identificador y la acción.
// La única excepción son las teclas hacia una terminal que el propio panel abrió (sesion.js):
// qué se ejecuta en ella lo sigue componiendo el servidor.
// El aspecto son utilidades de Tailwind: el tema está en estilos/entrada.css (`npm run css`).

import { h, svg, icono, enLinea, markdown, elementosDeLista, separarTitulo, entradasDeRegistro } from './md.js';
import { IDIOMA, IDIOMAS, REGION, CAMPOS_DE_BITACORA, ENCARGOS, t, enTrozos, plural, cifra as conMiles, enMiles, enDolares, aLaHora } from './idioma.js';
import { crearEscena, colorDeProyecto } from './escena.js';
import { crearModoSesion } from './sesion.js';
import { tamanoDelHueco } from './terminal.js';

const estado = {
  llave: null, proyectos: [], aviso: 150000, elegido: null, detalle: null,
  pestana: 'tareas', busqueda: '', sesion: null, orden: 'recientes',
  servicios: null, ocupados: new Set(), registro: null, agentes: null, tope: null, anteriores: false,
  modelos: null, herramientaDe: {}, // la herramienta elegida para «Nueva sesión», por proyecto
  motivoDe: {}, // la herramienta que no se puede usar cuyo motivo se está enseñando, por proyecto
  modo: 'cabina', // 'cabina' o 'sesion': las terminales abiertas dentro del panel
  sesionVista: null, // los datos de la terminal que se ve en el modo sesión: la franja de cuota sigue a su herramienta
  carpeta: '', // dónde se crean los proyectos nuevos
  cuotas: [], costes: {}, // la cuota de cada herramienta y el coste acumulado por proyecto (libro)
  borrando: null, borrandoAgente: null, // la conversación o el agente que pide confirmar su borrado
};

const barraProyectos = document.getElementById('proyectos');
const principal = document.getElementById('principal');
const aviso = document.getElementById('aviso');
const buscar = document.getElementById('buscar');
const botonActualizar = document.getElementById('actualizar');
const franjaCuota = document.getElementById('cuota');
const accesoSesiones = document.getElementById('ir-a-sesiones');
let modoSesion = null; // se crea al arrancar, cuando ya hay llave

// ---------- Iconos (trazos sobre una cuadrícula de 24) ----------

const MAS = ['M12 5v14', 'M5 12h14'];
const FUERA = ['M14 5h5v5', 'M19 5l-8 8', 'M12 7H7a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h8a2 2 0 0 0 2-2v-5'];
const REPRODUCIR = ['M8 5l11 7-11 7z'];
const RELOJ = ['M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z', 'M12 7v5l3 2'];
const RAMA = ['M6 3v12', 'M18 9a3 3 0 1 0 0-6 3 3 0 0 0 0 6z', 'M6 21a3 3 0 1 0 0-6 3 3 0 0 0 0 6z', 'M18 9a9 9 0 0 1-9 9'];
const HECHO = ['M9 11l3 3 8-8', 'M20 12v6a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h9'];
const LIBRO = ['M4 19.500A2.500 2.500 0 0 1 6.500 17H20', 'M6.500 3H20v18H6.500A2.500 2.500 0 0 1 4 18.500v-13A2.500 2.500 0 0 1 6.500 3z'];
const DOCUMENTO = ['M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z', 'M14 3v5h5', 'M9 13h6', 'M9 17h6'];
const BRUJULA = ['M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z', 'M15.500 8.500l-2 5-5 2 2-5z'];
const CARPETA = ['M3 7a2 2 0 0 1 2-2h4l2 3h8a2 2 0 0 1 2 2v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z'];
const COPIAR = ['M10 9h9a1 1 0 0 1 1 1v9a1 1 0 0 1-1 1h-9a1 1 0 0 1-1-1v-9a1 1 0 0 1 1-1z', 'M5 15H4a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1h9a1 1 0 0 1 1 1v1'];
const FLECHA = ['M5 12h14', 'M13 6l6 6-6 6'];
const PUNTO = ['M12 10a2 2 0 1 0 0 4 2 2 0 0 0 0-4z'];
const PARAR = ['M7 7h10v10H7z'];
const AGENTE = ['M12 3v3', 'M10 3h4', 'M6 6h12a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2z', 'M9 11v2', 'M15 11v2', 'M2 11v3', 'M22 11v3'];
const TERMINAL = ['M4 5h16a1 1 0 0 1 1 1v12a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1z', 'M7 9l3 3-3 3', 'M13 15h4'];
const PAPELERA = ['M4 7h16', 'M10 11v6', 'M14 11v6', 'M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12', 'M9 7V4h6v3'];
const ESCUDO = ['M12 3l8 3v6c0 4.500-3.200 7.800-8 9-4.800-1.200-8-4.500-8-9V6z', 'M9 12l2 2 4-4'];
const ATRAS = ['M19 12H5', 'M11 18l-6-6 6-6'];
const SERVIDOR = ['M5 4h14a1 1 0 0 1 1 1v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1z', 'M5 13h14a1 1 0 0 1 1 1v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1v-5a1 1 0 0 1 1-1z', 'M8 7.500h.01', 'M8 16.500h.01'];

// ---------- Clases que se repiten ----------

const PANEL = 'flex min-w-0 flex-col rounded-2xl border border-niebla/15 bg-panel/75 backdrop-blur-xl backdrop-saturate-150 cabina:min-h-0 cabina:overflow-hidden';
const DESPLAZA = 'cabina:min-h-0 cabina:flex-1 cabina:overflow-y-auto';
const CHIP = 'inline-flex items-center gap-1.5 rounded-full border border-niebla/20 bg-niebla/5 px-2.5 py-0.5 text-xs text-tinta-2';
const TARJETA = 'rounded-xl border border-niebla/12 bg-niebla/4 p-3.5';
const BOTON = 'inline-flex items-center gap-1.5 rounded-lg border border-niebla/30 bg-niebla/8 px-3 py-1 text-xs text-tinta transition-colors hover:border-oro hover:text-oro';
const BOTON_PELIGRO = 'inline-flex items-center gap-1.5 rounded-lg border border-coral/60 bg-coral/10 px-3 py-1 text-xs font-semibold text-coral transition-colors hover:bg-coral/20 disabled:cursor-wait disabled:opacity-50';
const BOTON_ICONO = 'inline-flex items-center rounded-lg border border-niebla/30 bg-niebla/8 p-1.5 text-tinta-2 transition-colors hover:border-oro hover:text-oro';
const VACIO = 'max-w-prose text-tinta-2';
const CAMPO = 'mt-1.5 w-full rounded-lg border border-niebla/25 bg-abismo/60 px-3 py-2 text-tinta outline-none transition-colors placeholder:text-tinta-3 focus:border-oro';
const AVISO = 'fixed bottom-6 left-1/2 z-30 max-w-[min(40rem,calc(100vw-2rem))] -translate-x-1/2 rounded-xl border px-4 py-2.5 font-semibold shadow-2xl';

// ---------- Piezas que no se vuelven a crear: la escena 3D guarda referencias al visor ----------

const capa = h('div', { clase: 'capa pointer-events-none absolute inset-0 overflow-hidden', 'aria-hidden': 'true' });
const leyenda = h('ul', { clase: 'pointer-events-none absolute bottom-1 left-1 grid gap-1 rounded-xl border border-niebla/10 bg-abismo/45 px-3 py-2 text-xs text-tinta-2 backdrop-blur-sm' });
const visor = h('div', {
  clase: 'visor relative min-h-0 cursor-grab touch-pan-y rounded-2xl select-none',
  role: 'img', 'aria-label': t('Las sesiones del proyecto, en órbita según el contexto que arrastran'),
}, capa, leyenda, h('p', { clase: 'pointer-events-none absolute top-1 right-2 text-xs text-tinta-3' }, t('Arrastra para girar')));
const identidad = h('section', { clase: `${PANEL} animate-entrar`, 'aria-label': t('Proyecto') });
const bloqueServicios = h('section', { clase: 'mt-5', 'aria-label': t('Servicios') });
const bloqueAgentes = h('section', { clase: 'mt-5', 'aria-label': t('Agentes'), hidden: true });

// El registro de un servicio se lee en una ventana aparte, que se crea una sola vez.
const tituloRegistro = h('h2', { id: 'titulo-registro', clase: 'font-titulo text-2xl leading-tight' });
const pieRegistro = h('p', { clase: 'mt-0.5 text-xs text-tinta-3' });
const textoRegistro = h('pre', {
  clase: 'h-[min(36rem,68vh)] overflow-auto px-5 py-4 font-mono text-xs leading-relaxed whitespace-pre-wrap wrap-anywhere text-tinta-2',
  tabindex: '0',
});
// Para ir de un informe guardado a su registro y volver a la lista, sin cerrar la ventana.
const navRegistro = h('div', { clase: 'flex flex-wrap items-center gap-2 border-b border-niebla/15 px-5 py-2', hidden: true });
// El informe de un agente es Markdown: se pinta en su lugar, en la misma ventana.
const cuerpoInforme = h('div', { clase: 'h-[min(36rem,68vh)] overflow-auto px-5 py-4', tabindex: '0', hidden: true });
const dialogo = h('dialog', {
  clase: 'm-auto w-[min(68rem,calc(100vw-2rem))] overflow-hidden rounded-2xl border border-niebla/20 bg-panel/95 p-0 text-tinta shadow-2xl backdrop:bg-abismo/75 backdrop:backdrop-blur-sm',
  'aria-labelledby': 'titulo-registro',
},
  h('div', { clase: 'flex items-start justify-between gap-4 border-b border-niebla/15 px-5 py-3.5' },
    h('div', { clase: 'min-w-0' }, tituloRegistro, pieRegistro),
    h('button', { clase: BOTON, type: 'button', on: { click: () => dialogo.close() } }, t('Cerrar'))),
  navRegistro, textoRegistro, cuerpoInforme);
dialogo.addEventListener('close', () => { estado.registro = null; });
dialogo.addEventListener('click', (suceso) => { if (suceso.target === dialogo) dialogo.close(); });
document.body.append(dialogo);
const panelSesiones = h('section', { clase: `${PANEL} @container animate-entrar [animation-delay:0.15s]`, 'aria-label': t('Sesiones') });
const lateral = h('section', { clase: `${PANEL} animate-entrar [animation-delay:0.28s] md:col-span-2 cabina:col-span-1`, 'aria-label': t('Notas del proyecto') });
// Las tareas del proyecto dentro del modo sesión: la otra cara de la columna «En vivo».
const tareasDeSesion = h('div', {
  clase: 'min-h-0 flex-1 overflow-y-auto bg-panel/75 px-4 pt-4 pb-5 backdrop-blur-xl backdrop-saturate-150',
  role: 'tabpanel', 'aria-label': t('Tareas del proyecto'), hidden: true,
});
const cabina = h('div', {
  clase: 'grid min-h-0 grid-cols-1 gap-4 p-4 md:grid-cols-[minmax(17rem,21rem)_minmax(0,1fr)] cabina:grid-cols-[minmax(18rem,21.5rem)_minmax(0,1fr)_minmax(20.5rem,26.25rem)] cabina:grid-rows-[minmax(0,1fr)] cabina:px-5 cabina:pb-5',
},
  identidad,
  h('div', { clase: 'centro grid min-h-0 min-w-0 grid-rows-[22rem_auto] gap-4 cabina:grid-rows-[minmax(0,1.08fr)_minmax(0,1fr)]' }, visor, panelSesiones),
  lateral);

const reducido = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
const escena = crearEscena({ lienzo: document.getElementById('cielo'), visor, capa, leyenda, reducido });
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
  if (!traida) return guardado('managents-llave');
  guardado('managents-llave', traida[1]);
  history.replaceState(null, '', location.pathname + location.search); // el `?sinwebgl=` se queda hasta que `terminal.js` lo lea
  return traida[1];
}

class SinLlave extends Error {}

async function api(ruta, cuerpo) {
  const opciones = { headers: { 'X-ManAgents-Token': estado.llave || '', 'X-ManAgents-Tamano': tamanoDelHueco() } };
  if (cuerpo) {
    opciones.method = 'POST';
    opciones.headers['Content-Type'] = 'application/json';
    opciones.body = JSON.stringify(cuerpo);
  }
  let respuesta;
  try {
    respuesta = await fetch(ruta, opciones);
  } catch {
    throw new Error(t('ManAgents no responde. Comprueba que sigue en marcha en su terminal.'));
  }
  const datos = await respuesta.json().catch(() => ({}));
  if (respuesta.status === 403) throw new SinLlave();
  if (!respuesta.ok) {
    const error = new Error(datos.error || t('ManAgents respondió con un error {status}.', { status: respuesta.status }));
    error.estado = respuesta.status;
    throw error;
  }
  return datos;
}

let relojAviso;
function avisar(texto, esError = false) {
  aviso.textContent = texto;
  aviso.className = `${AVISO} ${esError ? 'border-coral bg-coral text-[#1c0600]' : 'border-niebla/30 bg-tinta text-noche'}`;
  aviso.hidden = false;
  clearTimeout(relojAviso);
  relojAviso = setTimeout(() => { aviso.hidden = true; }, esError ? 8000 : 4000);
}

function fallo(error) {
  if (error instanceof SinLlave) {
    pintarMensaje(t('Este enlace no abre ManAgents'),
      t('Cada vez que arranca, ManAgents crea una llave nueva y la pone en el enlace que imprime.'),
      h('span', {}, enTrozos('Ejecuta {orden} en una terminal y abre ese enlace.', { orden: h('code', {}, 'managents') })));
  } else avisar(error.message, true);
}

// ---------- Formatos ----------

function cuando(iso) {
  const fecha = new Date(iso);
  if (Number.isNaN(fecha.getTime())) return '';
  const medianoche = (d) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
  const dias = Math.round((medianoche(new Date()) - medianoche(fecha)) / 86400000);
  if (dias <= 0) return t('hoy, {hora}', { hora: aLaHora(fecha) });
  if (dias === 1) return t('ayer');
  if (dias < 31) return t('hace {dias} días', { dias });
  return fecha.toLocaleDateString(REGION, { day: 'numeric', month: 'short', year: 'numeric' });
}

// El texto de una tarea sin las etiquetas que el panel enseña aparte.
const sinEtiquetas = (texto) => texto.replace(/(^|\s)#(auto|revisar)\b/g, '').trim();
const plano = (texto) => texto.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
const coincide = (texto) => !estado.busqueda || plano(texto).includes(estado.busqueda);
const esPesada = (sesion) => sesion.contexto != null && sesion.contexto >= estado.aviso;
const maximoDe = (sesiones) => Math.max(2 * estado.aviso, ...sesiones.map((sesion) => sesion.contexto || 0));

// Barra de contexto con la raya del umbral.
function medidor(contexto, maximo) {
  const pesada = contexto != null && contexto >= estado.aviso;
  const lleno = h('span', {
    clase: pesada
      ? 'absolute inset-y-0 left-0 rounded-full bg-linear-to-r from-coral/45 to-coral shadow-[0_0_12px_rgba(255,107,74,0.55)]'
      : 'absolute inset-y-0 left-0 rounded-full bg-linear-to-r from-verde/45 to-verde shadow-[0_0_12px_rgba(92,200,184,0.5)]',
  });
  lleno.style.width = `${contexto ? Math.max(1.5, Math.min(100, (contexto / maximo) * 100)) : 0}%`;
  const raya = h('span', { clase: 'absolute -top-1 -bottom-1 w-0.5 rounded-full bg-oro shadow-[0_0_6px_rgba(242,193,78,0.8)]' });
  raya.style.left = `${(estado.aviso / maximo) * 100}%`;
  return h('span', { clase: 'relative block h-2 rounded-full bg-niebla/15' }, lleno, raya);
}

// ---------- Barra de proyectos ----------

function pintarBarra() {
  barraProyectos.replaceChildren(...estado.proyectos.map((proyecto) => {
    const astro = h('span', { clase: 'size-2 rounded-full shadow-[0_0_8px_currentColor]' });
    astro.style.backgroundColor = colorDeProyecto(proyecto.nombre);
    astro.style.color = colorDeProyecto(proyecto.nombre);
    return h('button', {
      clase: 'group inline-flex items-center gap-2 rounded-full border border-transparent py-1 pr-1.5 pl-3 font-semibold whitespace-nowrap text-tinta-2 transition-colors hover:bg-niebla/8 hover:text-tinta aria-[current=true]:border-oro/55 aria-[current=true]:bg-oro/12 aria-[current=true]:text-tinta',
      type: 'button',
      'aria-current': proyecto.nombre === estado.elegido ? 'true' : null,
      title: proyecto.resumen || t('Carpeta sin ficha en la bóveda'),
      on: { click: () => elegir(proyecto.nombre) },
    },
      astro,
      proyecto.nombre,
      proyecto.tiene_ficha
        ? h('span', {
          clase: 'min-w-6 rounded-full bg-niebla/15 px-1.5 text-center text-xs font-semibold tabular-nums text-tinta-2 group-aria-[current=true]:bg-oro group-aria-[current=true]:text-oro-tinta',
          title: [
            plural(proyecto.planetas, t('sesión'), t('sesiones')),
            plural(proyecto.tareas_abiertas, t('tarea abierta'), t('tareas abiertas')),
          ].join(' · '),
        }, proyecto.planetas)
        : h('span', { clase: 'rounded-full border border-dashed border-niebla/30 px-2 text-xs font-normal text-tinta-3' }, t('sin ficha')));
  }), h('button', {
    clase: 'sticky right-0 z-10 grid size-7 shrink-0 place-items-center self-center rounded-full border border-dashed border-niebla/30 bg-abismo text-tinta-2 transition-colors hover:border-oro hover:text-oro',
    type: 'button', 'data-foco': 'proyecto-nuevo', 'aria-label': t('Proyecto nuevo'), title: t('Proyecto nuevo'),
    on: { click: abrirAlta },
  }, icono(MAS, 14)));
}

// ---------- Columna izquierda: qué es, por dónde seguir e indicadores ----------

function rosco(parte, total) {
  const radio = 15;
  const vuelta = 2 * Math.PI * radio;
  return svg('svg', { viewBox: '0 0 40 40', width: 46, height: 46, class: 'shrink-0 -rotate-90', 'aria-hidden': 'true' },
    svg('circle', { cx: 20, cy: 20, r: radio, fill: 'none', 'stroke-width': 5, class: total ? 'stroke-verde' : 'stroke-niebla/20' }),
    parte > 0 && svg('circle', {
      cx: 20, cy: 20, r: radio, fill: 'none', 'stroke-width': 5, class: 'stroke-coral',
      'stroke-dasharray': `${(parte / total) * vuelta} ${vuelta}`,
    }));
}

function barrasDeCoste(sesiones) {
  const cronologico = [...sesiones].sort((a, b) => a.fecha.localeCompare(b.fecha));
  const mayor = Math.max(0.01, ...cronologico.map((sesion) => sesion.coste || 0));
  return h('div', { clase: 'flex h-11 w-1/2 items-end gap-1', role: 'img', 'aria-label': t('Coste de cada sesión, de la más antigua a la más reciente') },
    cronologico.map((sesion) => {
      const barra = h('span', {
        clase: esPesada(sesion) ? 'flex-1 rounded-t-sm bg-linear-to-t from-coral/40 to-coral' : 'flex-1 rounded-t-sm bg-linear-to-t from-verde/40 to-verde',
        title: `${sesion.titulo || t('Sin título')}: ${enDolares(sesion.coste || 0)}`,
      });
      barra.style.height = `${Math.max(5, Math.sqrt((sesion.coste || 0) / mayor) * 100)}%`;
      return barra;
    }));
}

function indicadores(d) {
  const todas = enLista(d);
  const pesadas = todas.filter(esPesada).length;
  const abiertas = d.tareas.filter((tarea) => !tarea.hecha);
  const coste = d.sesiones.reduce((suma, sesion) => suma + (sesion.coste || 0), 0);
  const etiqueta = (texto) => h('p', { clase: 'text-xs text-tinta-3' }, texto);
  const cifra = (texto) => h('p', { clase: 'font-titulo text-[length:min(1.875rem,13.5cqi)] leading-none tabular-nums' }, texto);

  const porAmbito = new Map();
  for (const tarea of abiertas) porAmbito.set(tarea.ambito || t('Sin ámbito'), (porAmbito.get(tarea.ambito || t('Sin ámbito')) || 0) + 1);
  const tonos = ['bg-enlace', 'bg-violeta', 'bg-oro', 'bg-tinta-3'];
  const reparto = h('div', { clase: 'mt-2.5 flex h-1.5 gap-0.5 overflow-hidden rounded-full' });
  const claves = h('p', { clase: 'mt-2 flex flex-wrap gap-x-3 gap-y-0.5 text-xs wrap-anywhere text-tinta-2' });
  [...porAmbito].forEach(([ambito, cuantas], i) => {
    const tramo = h('span', { clase: `rounded-full ${tonos[Math.min(i, tonos.length - 1)]}` });
    tramo.style.flexGrow = cuantas;
    reparto.append(tramo);
    claves.append(h('span', { clase: 'inline-flex items-center gap-1.5' },
      h('span', { clase: `size-1.5 shrink-0 rounded-full ${tonos[Math.min(i, tonos.length - 1)]}` }), `${ambito} ${cuantas}`));
  });

  // Dos columnas solo si caben las palabras largas («Producción», «Development»): el corte va en rem para que cuente la letra.
  return h('div', { clase: 'mt-4 @container' }, h('div', { clase: 'grid grid-cols-1 gap-2.5 @min-[17rem]:grid-cols-2', 'data-indicadores': d.nombre },
    h('div', { clase: TARJETA },
      etiqueta(t('Sesiones')),
      h('div', { clase: 'mt-1 flex items-center justify-between gap-2' }, cifra(todas.length), rosco(pesadas, todas.length)),
      h('p', { clase: pesadas ? 'mt-1.5 text-xs text-coral' : 'mt-1.5 text-xs text-tinta-2' },
        !d.sesiones.length ? t('Ninguna todavía') : pesadas === 1 ? t('1 pasa de {tokens}', { tokens: enMiles(estado.aviso) }) : pesadas ? t('{n} pasan de {tokens}', { n: pesadas, tokens: enMiles(estado.aviso) }) : t('Ninguna pasa de {tokens}', { tokens: enMiles(estado.aviso) }))),
    h('div', { clase: TARJETA },
      etiqueta(t('Tareas abiertas')),
      h('div', { clase: 'mt-1' }, cifra(abiertas.length)),
      abiertas.length > 0 ? [reparto, claves] : h('p', { clase: 'mt-1.5 text-xs text-tinta-2' }, d.tiene_ficha ? t('Nada pendiente') : t('Sin ficha'))),
    d.sesiones.length > 0 && h('div', { clase: `${TARJETA} col-span-full` },
      etiqueta(t('Coste de estas sesiones')),
      h('div', { clase: 'mt-1 flex flex-wrap items-end justify-between gap-3' },
        h('div', {}, cifra(enDolares(coste))), barrasDeCoste(d.sesiones))),
    acumulado(estado.costes[d.nombre], etiqueta, cifra)));
}

// El libro de coste: lo gastado en el proyecto aunque ya no estén las sesiones.
function acumulado(libro, etiqueta, cifra) {
  if (!libro) return null;
  const meses = Object.entries(libro.por_mes).sort().slice(-3).reverse()
    .map(([mes, datos]) => h('span', {}, `${mes} ${enDolares(datos.coste)}`));
  return h('div', { clase: `${TARJETA} col-span-full`, title: t('Del libro de coste de ManAgents: no se pierde al borrar sesiones') },
    etiqueta(t('Coste acumulado')),
    h('div', { clase: 'mt-1 flex flex-wrap items-end justify-between gap-3' },
      h('div', {}, cifra(enDolares(libro.coste))),
      h('p', { clase: 'ml-auto flex flex-col text-right text-xs text-tinta-2' }, meses,
        libro.sin_precio && h('span', {}, t('y tokens sin precio')))));
}

const NOMBRES_DE_HERRAMIENTA = { 'claude-code': 'Claude Code', opencode: 'OpenCode', codex: 'Codex' };
const nombreDeHerramienta = (nombre) => NOMBRES_DE_HERRAMIENTA[nombre] || nombre;

function herramientaElegida(d) {
  const elegida = estado.herramientaDe[d.nombre];
  const disponibles = d.herramientas.filter((herramienta) => herramienta.disponible);
  return disponibles.find((herramienta) => herramienta.nombre === elegida) || disponibles.find((herramienta) => herramienta.nombre === d.herramienta);
}

function pintarIdentidad() {
  const d = estado.detalle;
  const herramienta = d.tiene_ficha ? herramientaElegida(d) : null;
  const extra = herramienta ? { herramienta: herramienta.nombre } : {};
  const abrir = h('button', {
    clase: 'mt-5 flex w-full items-center justify-center gap-2 rounded-xl bg-linear-to-b from-oro-claro to-oro px-4 py-3 text-lg font-bold text-oro-tinta shadow-[0_0_0_1px_rgba(242,193,78,0.4),0_12px_36px_-10px_rgba(242,193,78,0.65)] transition hover:brightness-110 active:translate-y-px',
    type: 'button',
  }, icono(MAS, 19), d.tiene_ficha ? t('Nueva sesión') : t('Crear ficha'));
  abrir.addEventListener('click', () => abrirDentro(abrir, d.tiene_ficha ? '/api/sesion' : '/api/ficha', extra));
  const fuera = h('button', {
    clase: 'inline-flex items-center gap-1.5 text-xs text-tinta-3 underline decoration-tinta-3/40 underline-offset-4 transition-colors hover:text-tinta',
    type: 'button',
  }, icono(FUERA, 12), t('Abrir en Konsole'));
  fuera.addEventListener('click', () => (d.tiene_ficha
    ? lanzar(fuera, '/api/sesion', { fuera: true, ...extra }, t('Sesión nueva abierta en Konsole.'))
    : lanzar(fuera, '/api/ficha', { fuera: true }, t('Sesión abierta en Konsole para redactar la ficha.'))));

  // Con qué se abre: solo se pregunta si ManAgents ha encontrado más de una herramienta en el equipo.
  // Las que hay pero no se pueden usar (sin modelo) salen atenuadas y, al pulsarlas, dicen por qué.
  const conMotivo = herramienta && d.herramientas.find((otra) => !otra.disponible && otra.nombre === estado.motivoDe[d.nombre]);
  const elegirHerramienta = herramienta && d.herramientas.length > 1 && h('div', { clase: 'mt-3' },
    h('div', { clase: 'flex flex-wrap items-center justify-between gap-2 text-xs text-tinta-3' },
      h('span', {}, t('Abrir con')),
      h('div', { clase: 'inline-flex rounded-lg border border-niebla/15 bg-niebla/5 p-0.5', role: 'group', 'aria-label': t('Herramienta de la sesión nueva') },
        d.herramientas.map((otra) => h('button', {
          clase: otra.disponible
            ? 'rounded-md px-2.5 py-1 font-medium text-tinta-3 transition-colors hover:text-tinta aria-pressed:bg-niebla/18 aria-pressed:text-tinta'
            : 'rounded-md px-2.5 py-1 font-medium text-tinta-3/55 line-through decoration-tinta-3/40 transition-colors hover:text-tinta-3',
          type: 'button',
          'aria-pressed': otra.disponible ? (otra.nombre === herramienta.nombre ? 'true' : 'false') : null,
          'aria-disabled': otra.disponible ? null : 'true',
          title: otra.motivo,
          on: {
            click: () => {
              if (otra.disponible) {
                estado.herramientaDe[d.nombre] = otra.nombre;
                delete estado.motivoDe[d.nombre];
              } else {
                estado.motivoDe[d.nombre] = estado.motivoDe[d.nombre] === otra.nombre ? null : otra.nombre;
              }
              pintarIdentidad();
            },
          },
        }, nombreDeHerramienta(otra.nombre))))),
    conMotivo && h('p', { clase: 'mt-2 text-xs leading-snug text-coral', role: 'status' },
      t('{herramienta} no se puede usar. {motivo}', { herramienta: nombreDeHerramienta(conMotivo.nombre), motivo: conMotivo.motivo })));
  let continuar = null;
  if (herramienta && herramienta.continuar_ultima) {
    continuar = h('button', {
      clase: 'inline-flex items-center gap-1.5 text-xs text-tinta-3 underline decoration-tinta-3/40 underline-offset-4 transition-colors hover:text-tinta',
      type: 'button',
    }, t('Continuar la última de esta carpeta'));
    continuar.addEventListener('click', () => abrirDentro(continuar, '/api/sesion', { ...extra, continuar: true }));
  }

  // Cuánto ocupa el resumen con el que arranca una sesión nueva, frente a su tope.
  let arranque;
  if (d.arranque) {
    const lleno = h('span', { clase: 'block h-full rounded-full bg-linear-to-r from-oro/50 to-oro' });
    lleno.style.width = `${Math.min(100, (d.arranque.caracteres / d.arranque.tope) * 100)}%`;
    arranque = h('div', { clase: 'mt-3' },
      h('div', { clase: 'flex items-baseline justify-between gap-2 text-xs text-tinta-3' },
        h('span', {}, t('Arranca con el resumen de la bóveda')),
        h('span', { clase: 'shrink-0 font-semibold whitespace-nowrap tabular-nums text-tinta-2' }, `≈ ${enMiles(d.arranque.tokens)} tokens`)),
      h('div', { clase: 'mt-1.5 h-1.5 overflow-hidden rounded-full bg-niebla/15', title: t('{n} de {tope} caracteres', { n: conMiles(d.arranque.caracteres), tope: conMiles(d.arranque.tope) }) }, lleno));
  } else {
    arranque = h('p', { clase: 'mt-3 text-xs text-tinta-3' }, t('Abre una sesión de Claude Code que redacta la ficha con las plantillas de la bóveda.'));
  }

  // Lo siguiente que toca: lo que dejó apuntado la bitácora o, si no, la primera tarea abierta.
  const primera = d.tareas.find((tarea) => !tarea.hecha);
  let siguiente = null;
  if (d.seguir_por) {
    siguiente = { titulo: t('Por dónde seguir'), texto: d.seguir_por.texto, pie: d.seguir_por.entrada, pestana: 'bitacora' };
  } else if (primera) {
    siguiente = { titulo: t('Lo primero de la lista'), texto: sinEtiquetas(primera.texto).split(' → ')[0], pie: t('Ver todas las tareas'), pestana: 'tareas' };
  }

  const ultima = d.sesiones[0];
  let bloqueUltima = null;
  if (ultima) {
    bloqueUltima = h('div', { clase: `${TARJETA} mt-2.5` },
      h('div', { clase: 'flex items-center justify-between gap-2 text-xs text-tinta-3' },
        h('span', {}, t('Última sesión')),
        h('span', { clase: 'inline-flex items-center gap-1' }, icono(RELOJ, 12), cuando(ultima.fecha))),
      h('p', { clase: 'mt-1.5 leading-snug font-semibold' }, ultima.titulo || t('Sin título')),
      h('div', { clase: 'mt-2.5 grid grid-cols-[minmax(0,1fr)_auto] items-center gap-2.5' },
        medidor(ultima.contexto, maximoDe(d.sesiones)),
        h('span', { clase: esPesada(ultima) ? 'text-sm font-bold tabular-nums text-coral' : 'text-sm font-bold tabular-nums' },
          ultima.contexto == null ? '—' : enMiles(ultima.contexto))),
      esPesada(ultima) && h('p', { clase: 'mt-2 text-xs text-coral' }, t('Pasa del umbral: sale más barato abrir una nueva.')),
      h('div', { clase: 'mt-3' }, botonesDeReanudar(ultima)));
  }

  identidad.replaceChildren(h('div', { clase: `${DESPLAZA} p-5` },
    h('h1', { clase: 'font-titulo text-5xl leading-none font-light tracking-tight wrap-anywhere' }, d.nombre),
    d.resumen && h('p', { clase: 'mt-3 leading-snug' }, d.resumen),
    h('div', { clase: 'mt-3.5 flex flex-wrap items-center gap-2' },
      d.estado && h('span', { clase: 'inline-flex items-center gap-1.5 rounded-full border border-verde/50 bg-verde/8 px-2.5 py-0.5 text-xs text-verde' },
        h('span', { clase: 'size-1.5 rounded-full bg-verde shadow-[0_0_6px_rgba(92,200,184,0.9)]' }), d.estado),
      h('span', { clase: CHIP }, icono(CARPETA, 12), h('code', { clase: 'text-xs' }, d.ruta.replace(/^\/home\/[^/]+/, '~')))),
    !d.existe && h('p', { clase: 'mt-3 text-sm text-coral' }, t('Esta carpeta no existe: corrige «ruta» en la ficha.')),
    abrir,
    elegirHerramienta,
    continuar && h('p', { clase: 'mt-2 text-center' }, continuar),
    h('p', { clase: 'mt-2 text-center' }, fuera),
    arranque,
    siguiente && h('div', { clase: 'mt-5 rounded-xl border border-oro/30 bg-linear-to-br from-oro/14 via-oro/4 to-transparent p-4' },
      h('h2', { clase: 'flex items-center gap-2 text-sm font-semibold text-oro' }, icono(BRUJULA, 16), siguiente.titulo),
      h('p', { clase: 'mt-2 leading-snug' }, enLinea(siguiente.texto)),
      h('button', {
        clase: 'mt-2.5 inline-flex items-center gap-1 text-left text-xs text-enlace underline decoration-enlace/40 underline-offset-4 hover:decoration-enlace',
        type: 'button', on: { click: () => cambiarPestana(siguiente.pestana) },
      }, siguiente.pie, icono(FLECHA, 12))),
    d.servicios > 0 && bloqueServicios,
    bloqueAgentes,
    botonDeGuardados(d),
    bloqueUltima,
    indicadores(d),
    d.notas && h('a', {
      clase: 'mt-4 inline-flex items-center gap-1.5 text-sm text-enlace underline decoration-enlace/40 underline-offset-4 hover:decoration-enlace',
      href: `obsidian://open?path=${encodeURIComponent(`${d.notas}/Ficha.md`)}`,
    }, icono(FUERA, 14), t('Abrir en Obsidian')),
    h('div', { clase: 'mt-6 flex flex-wrap items-center justify-between gap-2 border-t border-niebla/15 pt-3' },
      d.existe && h('button', {
        clase: 'inline-flex items-center gap-1.5 text-xs text-tinta-3 transition-colors hover:text-tinta focus-visible:text-tinta disabled:cursor-wait disabled:opacity-50',
        type: 'button', 'data-foco': 'reglas', on: { click: (suceso) => abrirReglas(suceso.currentTarget, d.nombre) },
      }, icono(ESCUDO, 13), t('Reglas…')),
      h('button', {
        clase: 'inline-flex items-center gap-1.5 text-xs text-tinta-3 transition-colors hover:text-coral focus-visible:text-coral disabled:cursor-wait disabled:opacity-50',
        type: 'button', 'data-foco': 'borrar-proyecto', on: { click: (suceso) => abrirBaja(suceso.currentTarget, d.nombre) },
      }, icono(PAPELERA, 13), t('Borrar proyecto…')))));
}

// ---------- Centro: sesiones ----------

function pintarLeyenda() {
  const fila = (glifo, texto) => h('li', { clase: 'flex items-center gap-2.5' }, glifo, texto);
  const lienzo = (...hijos) => svg('svg', { viewBox: '0 0 26 12', width: 26, height: 12, 'aria-hidden': 'true', class: 'shrink-0' }, hijos);
  leyenda.replaceChildren(
    fila(lienzo(
      svg('path', { d: 'M4 6h18', 'stroke-width': 1, class: 'stroke-tinta-3' }),
      svg('circle', { cx: 4, cy: 6, r: 3, class: 'fill-oro' }),
      svg('circle', { cx: 22, cy: 6, r: 2.2, class: 'fill-tinta-2' })), t('Más lejos del astro, más contexto')),
    fila(lienzo(
      svg('circle', { cx: 5, cy: 6, r: 2, class: 'fill-verde' }),
      svg('circle', { cx: 18, cy: 6, r: 5, class: 'fill-verde' })), t('Más grande, más coste')),
    fila(lienzo(
      svg('ellipse', { cx: 13, cy: 6, rx: 10, ry: 4.2, fill: 'none', 'stroke-width': 1.8, class: 'stroke-oro' })), t('Anillo dorado: {tokens} tokens', { tokens: enMiles(estado.aviso) })));
}

const ORDENES = [['recientes', t('Recientes')], ['contexto', t('Contexto')], ['coste', t('Coste')]];

// Las sesiones de Claude Code van sin etiqueta; las de otra herramienta llevan su nombre.
const deOtraHerramienta = (sesion) => sesion.herramienta && sesion.herramienta !== 'claude-code';
// Lo que mira el buscador de cada sesión: también encuentra «opencode».
const textoDeSesion = (sesion) => `${sesion.titulo} ${sesion.rama} ${deOtraHerramienta(sesion) ? nombreDeHerramienta(sesion.herramienta) : ''}`;

function etiquetaDeHerramienta(sesion, titulo = t('Sesión de {herramienta}: «Reanudar» la abre con ella', { herramienta: nombreDeHerramienta(sesion.herramienta) })) {
  if (!deOtraHerramienta(sesion)) return null;
  return h('span', {
    clase: 'shrink-0 rounded-full border border-violeta/40 bg-violeta/8 px-1.5 text-xs font-semibold text-tinta-2',
    title: titulo,
  }, nombreDeHerramienta(sesion.herramienta));
}

// El planeta de una sesión: el de su hilo, que con `/clear` sigue siendo el mismo. Nada, si aún no está en la lista.
function planetaDe(id) {
  const sesion = estado.detalle && estado.detalle.sesiones.find((una) => una.id === id);
  return sesion ? sesion.hilo : null;
}

// Una fila por planeta: su sesión más reciente, con el coste de todas las que enlaza `/clear`.
function enLista(d) {
  const porId = new Map(d.sesiones.map((sesion) => [sesion.id, sesion]));
  return d.planetas.map((planeta) => ({ ...porId.get(planeta.sesion), coste: planeta.coste, cuantas: planeta.sesiones }));
}

// Lo que el panel tiene abierto y vivo: de cada hilo, la sesión que hay en su terminal. Tras un `/clear` es una que
// aún puede no estar en la lista.
const sesionesAbiertas = () => (modoSesion ? modoSesion.planetasAbiertos() : new Map());

// «Reanudar» abre la sesión dentro del panel; el botón de al lado, en Konsole.
// Si ya está abierta en el panel, «Volver» lleva a su pestaña.
function botonesDeReanudar(sesion, abiertas = sesionesAbiertas()) {
  if (abiertas.has(sesion.hilo)) {
    const volver = h('button', { clase: `${BOTON} border-verde/50`, type: 'button', title: t('Esta sesión está abierta en el panel') },
      h('span', { clase: `size-1.5 rounded-full ${BRILLO_VERDE}` }), t('Volver'));
    volver.addEventListener('click', () => abrirDentro(volver, '/api/sesion', { reanudar: abiertas.get(sesion.hilo) }));
    return h('span', { clase: 'inline-flex items-center gap-1.5' }, volver);
  }
  const reanudar = h('button', { clase: BOTON, type: 'button' }, icono(REPRODUCIR, 13), t('Reanudar'));
  reanudar.addEventListener('click', () => abrirDentro(reanudar, '/api/sesion', { reanudar: sesion.id }));
  const fuera = h('button', {
    clase: BOTON_ICONO, type: 'button', title: t('Reanudar en Konsole'), 'aria-label': t('Reanudar en Konsole'),
  }, icono(FUERA, 13));
  fuera.addEventListener('click', () =>
    lanzar(fuera, '/api/sesion', { reanudar: sesion.id, fuera: true }, t('Sesión reanudada en Konsole.')));
  return h('span', { clase: 'inline-flex items-center gap-1.5' }, reanudar, fuera);
}

// Solo las de una herramienta que sabe borrarlas, y no la que está abierta en el panel.
function botonDeBorrar(sesion, abiertas) {
  if (!sesion.borrable || abiertas.has(sesion.hilo)) return null;
  return h('button', {
    clase: `${BOTON_ICONO} hover:border-coral hover:text-coral`, type: 'button',
    title: t('Borrar esta conversación'), 'aria-label': t('Borrar esta conversación'), 'data-foco': `pedir-borrar-${sesion.id}`,
    on: {
      click: () => {
        estado.borrando = sesion.id;
        armarBorrado(() => { estado.borrando = null; pintarSesiones(); });
        pintarSesiones();
        panelSesiones.querySelector(`[data-foco="borrar-${sesion.id}"]`)?.focus();
      },
    },
  }, icono(PAPELERA, 13));
}

async function borrarSesion(sesion) {
  const proyecto = estado.elegido;
  try {
    await api('/api/borrar', { proyecto, sesion: sesion.id });
    avisar(t('Conversación borrada. Su coste sigue en el libro.'));
    if (estado.sesion === sesion.id) estado.sesion = null;
  } catch (error) {
    fallo(error);
  } finally {
    estado.borrando = null;
    if (estado.elegido === proyecto) await cargar().catch(fallo);
  }
}

function pintarSesiones() {
  const d = estado.detalle;
  const todas = enLista(d);
  const maximo = maximoDe(todas);
  const abiertas = sesionesAbiertas();
  const filtradas = todas.filter((sesion) => coincide(textoDeSesion(sesion)));
  if (estado.orden === 'contexto') filtradas.sort((a, b) => (b.contexto || 0) - (a.contexto || 0));
  else if (estado.orden === 'coste') filtradas.sort((a, b) => (b.coste || 0) - (a.coste || 0));

  const fila = (sesion) => {
    const pesada = esPesada(sesion);
    let franja = 'row-span-2 h-full min-h-9 w-1 rounded-full bg-linear-to-b from-tinta-3 to-tinta-3/20 @3xl:row-span-1';
    if (pesada) franja = 'row-span-2 h-full min-h-9 w-1 rounded-full bg-linear-to-b from-coral to-coral/20 shadow-[0_0_10px_rgba(255,107,74,0.6)] @3xl:row-span-1';
    else if (sesion.contexto != null) franja = 'row-span-2 h-full min-h-9 w-1 rounded-full bg-linear-to-b from-verde to-verde/20 shadow-[0_0_10px_rgba(92,200,184,0.6)] @3xl:row-span-1';

    const elegir = h('button', {
      clase: 'fila grid min-w-0 flex-1 basis-72 grid-cols-[auto_minmax(0,1fr)_4.8rem] items-center gap-x-3.5 gap-y-1.5 rounded-xl py-2 pr-1 pl-2.5 text-left @3xl:grid-cols-[auto_minmax(0,1fr)_minmax(8rem,13rem)_5.5rem]',
      type: 'button', 'aria-pressed': estado.sesion === sesion.id ? 'true' : 'false',
      on: { click: () => elegirSesion(estado.sesion === sesion.id ? null : sesion.id) },
    },
      h('span', { clase: franja }),
      h('span', { clase: 'min-w-0' },
        h('span', { clase: 'line-clamp-2 leading-snug font-semibold group-data-[elegida=true]:line-clamp-none' }, sesion.titulo || t('Sin título')),
        h('span', { clase: 'mt-0.5 flex items-center gap-3 text-xs text-tinta-3' },
          h('span', { clase: 'inline-flex shrink-0 items-center gap-1', title: new Date(sesion.fecha).toLocaleString(REGION) }, icono(RELOJ, 12), cuando(sesion.fecha)),
          etiquetaDeHerramienta(sesion),
          sesion.rama && h('span', { clase: 'inline-flex min-w-0 items-center gap-1' }, icono(RAMA, 12), h('span', { clase: 'truncate font-mono text-xs' }, sesion.rama)))),
      h('span', {
        clase: 'col-span-2 col-start-2 row-start-2 grid grid-cols-[minmax(0,1fr)_2.9rem] items-center gap-2.5 @3xl:col-span-1 @3xl:col-start-auto @3xl:row-start-auto',
        title: sesion.contexto == null ? t('Sin turnos') : t('{n} tokens de contexto', { n: conMiles(sesion.contexto) }),
      },
        medidor(sesion.contexto, maximo),
        h('span', { clase: pesada ? 'text-right font-bold tabular-nums text-coral' : 'text-right font-bold tabular-nums' }, sesion.contexto == null ? '—' : enMiles(sesion.contexto))),
      h('span', { clase: 'col-start-3 row-start-1 text-right text-sm whitespace-nowrap tabular-nums text-tinta-2 @3xl:col-start-auto @3xl:row-start-auto' },
        sesion.coste == null ? '' : enDolares(sesion.coste)));

    return h('li', {
      clase: 'group flex flex-wrap items-center gap-x-2 rounded-xl border border-transparent pr-2.5 transition-colors hover:bg-niebla/6 data-[sobre=true]:bg-niebla/6 data-[elegida=true]:border-oro/45 data-[elegida=true]:bg-oro/8',
      'data-id': sesion.id,
      'data-elegida': estado.sesion === sesion.id ? 'true' : 'false',
      on: {
        pointerenter: () => escena && escena.resaltar(sesion.hilo),
        pointerleave: () => escena && escena.resaltar(null),
      },
    }, elegir,
    // Si al lado no dejan sitio al título, bajan a otra línea.
    h('span', { clase: 'ml-auto inline-flex items-center gap-1.5 py-1' }, botonesDeReanudar(sesion, abiertas), botonDeBorrar(sesion, abiertas)),
    estado.borrando === sesion.id && confirmarBorrado({
      clase: 'mb-2 w-full',
      foco: `borrar-${sesion.id}`,
      texto: [
        t('¿Borrar esta conversación? No se puede deshacer: ya no se podrá reanudar. Su coste sigue en el libro.'),
        ...(sesion.cuantas > 1 ? [t('Se borra solo la última: aquí quedará la de antes de su /clear.')] : []),
      ].join(' '),
      alBorrar: () => borrarSesion(sesion),
      alCancelar: () => { estado.borrando = null; pintarSesiones(); panelSesiones.querySelector(`[data-foco="pedir-borrar-${sesion.id}"]`)?.focus(); },
    }));
  };

  let contenido;
  if (!d.sesiones.length) contenido = h('p', { clase: `${VACIO} p-3` }, t('Aún no hay sesiones en esta carpeta. La primera la abre el botón «Nueva sesión».'));
  else if (!filtradas.length) contenido = h('p', { clase: `${VACIO} p-3` }, t('Ninguna sesión contiene «{busqueda}».', { busqueda: buscar.value.trim() }));
  else contenido = h('ul', { clase: 'grid gap-0.5' }, filtradas.map(fila));

  const orden = h('div', { clase: 'ml-auto inline-flex flex-wrap rounded-lg border border-niebla/15 bg-niebla/5 p-0.5 text-xs', role: 'group', 'aria-label': t('Orden de la lista') },
    ORDENES.map(([id, nombre]) => h('button', {
      clase: 'rounded-md px-2.5 py-1 font-medium text-tinta-3 transition-colors hover:text-tinta aria-pressed:bg-niebla/18 aria-pressed:text-tinta',
      type: 'button', 'aria-pressed': estado.orden === id ? 'true' : 'false',
      on: { click: () => { estado.orden = id; pintarSesiones(); } },
    }, nombre)));

  const previo = panelSesiones.querySelector('[data-desplaza]');
  const altura = previo ? previo.scrollTop : 0;
  panelSesiones.replaceChildren(
    h('header', { clase: 'flex flex-none flex-wrap items-center gap-2.5 border-b border-niebla/15 px-5 py-3' },
      h('h2', { clase: 'font-bold' }, t('Sesiones')),
      todas.length > 0 && h('span', { clase: 'rounded-full bg-niebla/12 px-2 text-xs font-semibold tabular-nums text-tinta-2' },
        estado.busqueda ? t('{n} de {total}', { n: filtradas.length, total: todas.length }) : todas.length),
      todas.length > 1 && orden),
    // Lo que no se pudo leer (la base de OpenCode, por ejemplo): la lista sigue con lo demás.
    ...((d.aviso_sesiones || []).length ? [h('div', { clase: 'flex-none border-b border-niebla/15 px-5 py-2 text-xs text-coral', role: 'status' },
      d.aviso_sesiones.map((aviso) => h('p', {}, aviso)))] : []),
    h('div', { clase: `${DESPLAZA} px-2.5 pt-1.5 pb-3`, 'data-desplaza': true }, contenido));
  panelSesiones.querySelector('[data-desplaza]').scrollTop = altura;

  if (escena) {
    escena.filtrar(estado.busqueda ? new Set(filtradas.map((sesion) => sesion.hilo)) : null);
    escena.marcarAbiertas(abiertas.keys());
  }
}

function elegirSesion(id, desdeLaEscena = false) {
  estado.sesion = id;
  for (const fila of panelSesiones.querySelectorAll('li[data-id]')) {
    const elegida = fila.dataset.id === id;
    fila.dataset.elegida = elegida ? 'true' : 'false';
    fila.querySelector('.fila').setAttribute('aria-pressed', elegida ? 'true' : 'false');
    if (elegida && desdeLaEscena) fila.scrollIntoView({ block: 'nearest', behavior: reducido ? 'auto' : 'smooth' });
  }
  if (escena) escena.seleccionar(planetaDe(id));
}

if (escena) {
  // En la lista, un planeta es su sesión más reciente.
  const masReciente = (id) => estado.detalle?.planetas.find((planeta) => planeta.id === id)?.sesion ?? null;
  escena.alElegir = (planeta) => elegirSesion(masReciente(planeta), true);
  escena.alSobrevolar = (planeta) => {
    const id = masReciente(planeta);
    for (const fila of panelSesiones.querySelectorAll('li[data-id]')) fila.dataset.sobre = fila.dataset.id === id ? 'true' : 'false';
  };
}

// ---------- Servicios del proyecto ----------
// Qué se puede arrancar lo dice la configuración de ManAgents; de aquí solo salen el
// identificador del servicio y la acción.

const BRILLO_VERDE = 'bg-verde shadow-[0_0_9px_rgba(92,200,184,0.95)]';
const BRILLO_ORO = 'bg-oro shadow-[0_0_9px_rgba(242,193,78,0.95)]';
const BRILLO_CORAL = 'bg-coral shadow-[0_0_9px_rgba(255,107,74,0.95)]';
const ESTADOS = {
  en_marcha: { nombre: t('En marcha'), tono: 'text-verde', luz: BRILLO_VERDE },
  arrancando: { nombre: t('Arrancando…'), tono: 'text-oro', luz: BRILLO_ORO, late: true },
  parando: { nombre: t('Parando…'), tono: 'text-oro', luz: BRILLO_ORO, late: true },
  parado: { nombre: t('Parado'), tono: 'text-tinta-3', luz: 'bg-tinta-3/50' },
  fallido: { nombre: t('Ha fallado'), tono: 'text-coral', luz: BRILLO_CORAL },
  incompleto: { nombre: t('Incompleto'), tono: 'text-coral', luz: BRILLO_CORAL },
  externo: { nombre: t('Puerto ocupado'), tono: 'text-oro', luz: 'bg-oro/70' },
  desconocido: { nombre: t('No se sabe'), tono: 'text-tinta-3', luz: 'bg-tinta-3/50' },
};
const ARRANCABLES = ['parado', 'fallido', 'incompleto', 'desconocido'];
const PARABLES = ['en_marcha', 'arrancando', 'parando', 'incompleto'];
const DE_PASO = ['arrancando', 'parando'];

function luz(aspecto) {
  return h('span', { clase: 'relative mt-1.5 grid size-2.5 flex-none place-items-center' },
    aspecto.late && h('span', { clase: `absolute size-full rounded-full opacity-70 motion-safe:animate-ping ${aspecto.luz}` }),
    h('span', { clase: `relative size-2.5 rounded-full ${aspecto.luz}` }));
}

function contenedores(servicio) {
  if (!servicio.contenedores.length || servicio.estado === 'parado') return null;
  return h('p', { clase: 'mt-2.5 flex flex-wrap gap-1.5' }, servicio.contenedores.map((contenedor) => {
    const vivo = contenedor.estado === 'running';
    let tono = 'bg-tinta-3/50';
    if (contenedor.salud === 'unhealthy' || ['restarting', 'dead'].includes(contenedor.estado)) tono = 'bg-coral';
    else if (vivo) tono = contenedor.salud === 'starting' ? 'bg-oro' : 'bg-verde';
    return h('span', {
      clase: vivo ? CHIP : `${CHIP} opacity-55`,
      title: [contenedor.estado, contenedor.salud].filter(Boolean).join(' · '),
    }, h('span', { clase: `size-1.5 rounded-full ${tono}` }), contenedor.servicio);
  }));
}

function filaDeServicio(servicio) {
  const ocupado = estado.ocupados.has(`${estado.elegido}/${servicio.id}`);
  // Mientras la orden está en camino (levantar contenedores puede tardar), se dice.
  const aspecto = ocupado
    ? { ...ESTADOS.arrancando, nombre: t('Enviando la orden…') }
    : ESTADOS[servicio.estado] || ESTADOS.desconocido;
  const boton = (accion, trazos, texto) => h('button', {
    clase: `${BOTON} disabled:cursor-wait disabled:opacity-50`, type: 'button',
    disabled: ocupado || servicio.estado === 'parando', 'data-foco': `${accion}-${servicio.id}`,
    on: { click: () => accionar(servicio, accion) },
  }, icono(trazos, 13), texto);
  const responde = servicio.puerto && servicio.estado === 'en_marcha';

  return h('li', { clase: TARJETA },
    h('div', { clase: 'flex items-start gap-2.5' },
      luz(aspecto),
      h('div', { clase: 'min-w-0 flex-1' },
        h('p', { clase: 'flex flex-wrap items-baseline gap-x-2 leading-tight font-semibold' },
          servicio.nombre,
          responde && h('a', {
            clase: 'inline-flex items-center gap-1 font-mono text-xs font-normal text-enlace underline decoration-enlace/40 underline-offset-4 hover:decoration-enlace',
            href: `http://localhost:${servicio.puerto}/`, target: '_blank', rel: 'noreferrer',
          }, `localhost:${servicio.puerto}`, icono(FUERA, 11)),
          servicio.puerto && !responde && h('span', { clase: 'font-mono text-xs font-normal text-tinta-3' }, `:${servicio.puerto}`)),
        h('p', { clase: `mt-0.5 text-xs font-semibold ${aspecto.tono}` }, aspecto.nombre),
        servicio.detalle && h('p', { clase: 'mt-0.5 text-xs text-tinta-3 wrap-anywhere' }, servicio.detalle))),
    contenedores(servicio),
    h('div', { clase: 'mt-3 flex flex-wrap items-center gap-2' },
      ARRANCABLES.includes(servicio.estado) && boton('arrancar', REPRODUCIR, t('Arrancar')),
      PARABLES.includes(servicio.estado) && boton('parar', PARAR, t('Parar')),
      h('button', {
        clase: `${BOTON} ml-auto`, type: 'button', 'data-foco': `registro-${servicio.id}`,
        on: {
          click: () => abrirRegistro({
            titulo: t('Registro de {servicio}', { servicio: servicio.nombre }),
            pie: servicio.tipo === 'compose'
              ? t('Las últimas líneas de cada contenedor. Se actualiza solo.')
              : t('Las últimas líneas de su diario en systemd. Se actualiza solo.'),
            url: `/api/registro?nombre=${encodeURIComponent(estado.elegido)}&servicio=${encodeURIComponent(servicio.id)}`,
          }),
        },
      }, icono(DOCUMENTO, 13), t('Registro'))));
}

function pintarServicios() {
  const lista = estado.servicios;
  const titulo = (resumen) => h('h2', { clase: 'flex items-center gap-2 text-sm font-semibold text-tinta-2' },
    icono(SERVIDOR, 16), t('Servicios'),
    h('span', { clase: 'ml-auto text-xs font-normal tabular-nums text-tinta-3' }, resumen));
  if (!lista) {
    bloqueServicios.replaceChildren(titulo(''), h('p', { clase: 'mt-2 text-xs text-tinta-3' }, t('Preguntando a docker y a systemd…')));
    return;
  }
  const foco = bloqueServicios.contains(document.activeElement) ? document.activeElement.dataset.foco : null;
  const arriba = lista.filter((servicio) => servicio.estado === 'en_marcha').length;
  bloqueServicios.replaceChildren(
    titulo(t('{arriba} de {n} en marcha', { arriba, n: lista.length })),
    h('ul', { clase: 'mt-2.5 grid gap-2' }, lista.map(filaDeServicio)));
  if (foco) bloqueServicios.querySelector(`[data-foco="${foco}"]`)?.focus();
}

// Pregunta el estado cada pocos segundos mientras la pestaña está a la vista: más deprisa
// si algo está cambiando o si hay un registro abierto. Por las sesiones en segundo plano se
// pregunta menos cuando ninguna está viva, porque cada consulta arranca `claude`.
let relojServicios;
let turnoServicios = 0;
let turnosSinAgentes = 0;

async function vigilar() {
  clearTimeout(relojServicios);
  const turno = ++turnoServicios;
  const d = estado.detalle;
  if (!d || document.hidden) return;
  const nombre = encodeURIComponent(d.nombre);
  const tocaAgentes = d.existe && (estado.agentes === null || dialogo.open || turnosSinAgentes >= 4
    || estado.agentes.some((agente) => agente.vivo));
  turnosSinAgentes = tocaAgentes ? 0 : turnosSinAgentes + 1;
  try {
    const [servicios, agentes] = await Promise.all([
      d.servicios ? api(`/api/servicios?nombre=${nombre}`) : null,
      tocaAgentes ? api(`/api/agentes?nombre=${nombre}`).catch((error) => {
        if (error instanceof SinLlave) throw error;
        return { agentes: [], tope: estado.tope };
      }) : null,
    ]);
    if (turno !== turnoServicios) return;
    if (servicios && JSON.stringify(servicios.servicios) !== JSON.stringify(estado.servicios)) {
      estado.servicios = servicios.servicios;
      pintarServicios();
    }
    if (agentes) ponerAgentes(agentes);
    if (dialogo.open) await leerRegistro();
  } catch (error) {
    if (error instanceof SinLlave) {
      fallo(error);
      return;
    }
    // Un fallo suelto no corta la vigilancia: se vuelve a preguntar en el turno siguiente.
  }
  if (turno !== turnoServicios) return;
  const deprisa = dialogo.open
    || (estado.servicios || []).some((servicio) => DE_PASO.includes(servicio.estado))
    || (estado.agentes || []).some((agente) => agente.estado === 'trabajando');
  relojServicios = setTimeout(vigilar, deprisa ? 2500 : 6000);
}

async function accionar(servicio, accion) {
  const proyecto = estado.elegido;
  const clave = `${proyecto}/${servicio.id}`;
  estado.ocupados.add(clave);
  pintarServicios();
  try {
    const datos = await api('/api/servicio', { proyecto, servicio: servicio.id, accion });
    if (estado.elegido === proyecto) estado.servicios = datos.servicios;
    if (datos.pendiente) avisar(t('«{servicio}» tarda: la orden sigue en segundo plano.', { servicio: servicio.nombre }));
    else avisar(accion === 'arrancar' ? t('«{servicio}» está arrancando.', { servicio: servicio.nombre }) : t('«{servicio}» se está parando.', { servicio: servicio.nombre }));
  } catch (error) {
    fallo(error);
  } finally {
    estado.ocupados.delete(clave);
    if (estado.elegido === proyecto) pintarServicios();
    vigilar();
  }
}

// El registro de un servicio o de una sesión en segundo plano, en la misma ventana.
function abrirRegistro({ titulo, pie, url, informe = false, agente = false, nav = null }) {
  estado.registro = { url, informe, agente, pie };
  tituloRegistro.textContent = titulo;
  pieRegistro.textContent = pie;
  navRegistro.replaceChildren(...(nav || []));
  navRegistro.hidden = !nav;
  textoRegistro.textContent = t('Leyendo…');
  delete textoRegistro.dataset.texto;
  textoRegistro.hidden = informe || agente; // en texto plano, solo el de un servicio
  cuerpoInforme.hidden = !textoRegistro.hidden;
  cuerpoInforme.replaceChildren(h('p', { clase: 'text-sm text-tinta-3' }, t('Leyendo…')));
  delete cuerpoInforme.dataset.texto;
  if (!dialogo.open) dialogo.showModal();
  leerRegistro(true).catch(fallo);
  vigilar();
}

// El informe se vuelve a pedir mientras la ventana sigue abierta (el de un agente que trabaja cambia);
// solo se repinta si ha cambiado, y sin mover lo que se está leyendo.
function ponerInforme(datos) {
  const { pie } = estado.registro;
  const donde = {
    conservado: t('Conservado en {guardado}.', { guardado: datos.guardado }),
    guardado: t('Guardado en {guardado}, sin conservar.', { guardado: datos.guardado }),
    trabajando: t('Aún no se guarda: el agente sigue trabajando.'),
    borrador: t('Sin conservar: llegará a Informes/ del proyecto cuando pulses «Conservar» en el agente.'),
  }[datos.estado];
  pieRegistro.textContent = donde ? `${pie} ${donde}` : pie;
  if (cuerpoInforme.dataset.texto === datos.informe) return;
  const arriba = cuerpoInforme.scrollTop;
  cuerpoInforme.dataset.texto = datos.informe;
  cuerpoInforme.replaceChildren(vestirInforme(markdown(datos.informe, { sinTitulo: true })));
  cuerpoInforme.scrollTop = arriba;
}

// Lo medido son elementos «**Rótulo:** valor»: el rótulo va en su columna, y lo anidado, bajo el valor.
// Lo que afirma el agente, «**1.** ✓ texto»: cada una es el título de su prueba, con su marca en color.
const TONO_DE_MARCA = { '✓': 'text-verde', '✗': 'text-coral', '—': 'text-tinta-3' };
function vestirInforme(nodo) {
  nodo.classList.add('informe');
  for (const lista of nodo.querySelectorAll('ul')) {
    let conRotulo = false;
    for (const elemento of lista.children) {
      if (!elemento.className) {
        const primero = elemento.firstChild;
        conRotulo = primero?.nodeName === 'STRONG' && primero.textContent.trim().endsWith(':');
        const afirmada = primero?.nodeName === 'STRONG' && /^\d+\.$/.test(primero.textContent)
          && primero.nextSibling?.nodeValue?.match(/^ ([✓✗—]) (.*)$/s);
        elemento.classList.add(conRotulo ? 'con-rotulo' : afirmada ? 'afirmacion' : 'sin-rotulo');
        if (afirmada) {
          primero.nextSibling.replaceWith(' ', h('span', { clase: TONO_DE_MARCA[afirmada[1]] }, afirmada[1]), ` ${afirmada[2]}`);
          lista.classList.add('de-afirmaciones');
        }
      } else if (conRotulo) elemento.classList.add('del-rotulo');
    }
  }
  return nodo;
}

// Lo que dice el agente es el título de lo que hace después.
function pintarRegistroDeAgente(texto) {
  return h('ol', { clase: 'registro' }, entradasDeRegistro(texto, ENCARGOS).map((entrada) => h('li', { clase: `de-${entrada.clase}` },
    h('span', { clase: 'hora' }, entrada.hora),
    entrada.clase === 'texto'
      ? markdown(entrada.texto)
      : h('div', { clase: 'min-w-0 wrap-anywhere' },
        entrada.nombre && h('strong', {}, entrada.nombre), entrada.clase === 'error' && h('strong', {}, '✗'), ' ', entrada.texto))));
}

async function leerRegistro(primera = false) {
  if (!estado.registro) return; // la lista de informes guardados no se vuelve a pedir
  const { url } = estado.registro;
  const datos = await api(url);
  if (!estado.registro || estado.registro.url !== url) return;
  if (estado.registro.informe) {
    ponerInforme(datos);
    return;
  }
  const vacio = !datos.registro.trim();
  const texto = vacio ? t('Todavía no ha escrito nada.') : datos.registro;
  const caja = estado.registro.agente ? cuerpoInforme : textoRegistro;
  if (caja.dataset.texto === texto) return;
  // Si se estaba leyendo el final, se sigue al final; si se había subido, no se mueve.
  const alFinal = primera || caja.scrollTop + caja.clientHeight >= caja.scrollHeight - 30;
  const arriba = caja.scrollTop;
  caja.dataset.texto = texto;
  caja.replaceChildren(vacio || !estado.registro.agente ? texto : pintarRegistroDeAgente(texto));
  caja.scrollTop = alFinal ? caja.scrollHeight : arriba;
}

// ---------- Agentes: sesiones de Claude Code en segundo plano ----------
// Las lanza ManAgents sobre una tarea `#auto`, cada una en su worktree y con un tope de tiempo;
// también salen aquí las que el usuario haya dejado en segundo plano en esta carpeta.

const AGENTES_A_LA_VISTA = 3;
const BRILLO_VIOLETA = 'bg-violeta shadow-[0_0_9px_rgba(155,140,255,0.95)]';
const TRABAJOS = {
  trabajando: { nombre: t('Trabajando…'), tono: 'text-violeta', luz: BRILLO_VIOLETA, late: true },
  esperando: { nombre: t('Espera una respuesta'), tono: 'text-coral', luz: BRILLO_CORAL },
  terminado: { nombre: t('Ha terminado'), tono: 'text-verde', luz: BRILLO_VERDE },
  parado: { nombre: t('Parado sin acabar'), tono: 'text-oro', luz: 'bg-oro/70' },
  desconocido: { nombre: t('No se sabe'), tono: 'text-tinta-3', luz: 'bg-tinta-3/50' },
};

function filaDeAgente(agente) {
  const aspecto = TRABAJOS[agente.estado] || TRABAJOS.desconocido;
  const ocupado = estado.ocupados.has(`${estado.elegido}/agente/${agente.id}`);
  // Todos los botones del mismo ancho, de dos en dos: primero la sesión (adjuntarla, su registro,
  // pararla) y después su informe (abrirlo, conservarlo). La papelera va aparte, en la esquina.
  const ANCHO = `${BOTON} justify-center`;
  const boton = (accion, trazos, texto) => h('button', {
    clase: `${ANCHO} disabled:cursor-wait disabled:opacity-50`, type: 'button', disabled: ocupado,
    'data-foco': `${accion}-${agente.id}`, on: { click: () => accionarAgente(agente, accion) },
  }, icono(trazos, 13), texto);
  // Uno de OpenCode no se adjunta mientras trabaja: se abre su sesión cuando acaba.
  const acciones = [
    agente.adjuntable !== false && boton('adjuntar', TERMINAL, t('Adjuntar')),
    h('button', {
      clase: ANCHO, type: 'button', 'data-foco': `registro-${agente.id}`,
      on: {
        click: () => abrirRegistro({
          titulo: agente.tarea || t('Sesión en segundo plano'),
          pie: t('Lo que se le encargó, lo que ha ido diciendo y las herramientas que ha usado. Se actualiza solo.'),
          url: `/api/agente?nombre=${encodeURIComponent(estado.elegido)}&id=${agente.id}`,
          agente: true,
        }),
      },
    }, icono(DOCUMENTO, 13), t('Registro')),
    agente.vivo && boton('parar', PARAR, t('Parar')),
    agente.auto && h('button', {
      clase: ANCHO, type: 'button', 'data-foco': `informe-${agente.id}`,
      title: t('Lo que mide ManAgents de su trabajo y lo que afirma el agente, con la marca de su prueba'),
      on: {
        click: () => abrirInforme(agente.tarea || t('Sesión en segundo plano'),
          `/api/informe?nombre=${encodeURIComponent(estado.elegido)}&id=${agente.id}`),
      },
    }, icono(HECHO, 13), t('Informe')),
    agente.auto && agente.estado !== 'trabajando' && (agente.conservado
      // Mide lo mismo que un botón, para que la fila no baile al conservar.
      ? h('span', {
        clase: 'inline-flex items-center justify-center gap-1.5 rounded-lg border border-verde/30 bg-verde/10 px-3 py-1 text-xs font-semibold text-verde',
        title: t('Su informe y su registro están en Informes/ del proyecto: se abren en «Informes guardados»'),
      }, icono(HECHO, 13), t('Conservado'))
      : h('button', {
        clase: `${ANCHO} border-verde/50 disabled:cursor-wait disabled:opacity-50`, type: 'button', disabled: ocupado,
        'data-foco': `conservar-${agente.id}`,
        title: t('Lo das por bueno: su informe y su registro de ahora pasan a Informes/ del proyecto y ya no cambian'),
        on: { click: () => accionarAgente(agente, 'conservar') },
      }, icono(HECHO, 13), t('Conservar'))),
  ].filter(Boolean);
  // Si quedan impares, el último ocupa la fila entera.
  if (acciones.length % 2) acciones.at(-1).classList.add('col-span-2');
  return h('li', { clase: TARJETA },
    h('div', { clase: 'flex items-start gap-2.5' },
      luz(aspecto),
      h('div', { clase: 'min-w-0 flex-1' },
        h('p', { clase: 'leading-tight font-semibold wrap-anywhere' }, agente.tarea || t('Sin nombre')),
        h('p', { clase: 'mt-0.5 flex flex-wrap items-center gap-x-2 text-xs' },
          h('span', { clase: `font-semibold ${aspecto.tono}` }, aspecto.nombre),
          agente.desde && h('span', { clase: 'text-tinta-3' }, cuando(agente.desde)),
          etiquetaDeHerramienta(agente, t('Agente de {herramienta}', { herramienta: nombreDeHerramienta(agente.herramienta) }))),
        agente.estado === 'esperando' && h('p', { clase: 'mt-0.5 text-xs text-tinta-3' }, t('Adjunta la sesión para contestarle.')),
        agente.estado === 'parado' && h('p', { clase: 'mt-0.5 text-xs text-tinta-3' }, agente.auto
          ? t('La paró el tope de tiempo o alguien a mano. Cómo acabó y lo que hizo están en su informe.')
          : t('La paró el tope de tiempo o alguien a mano. Lo que dejó dicho está en el registro.')),
        agente.rama && h('p', { clase: 'mt-1 flex items-start gap-1.5 text-xs text-tinta-3' },
          icono(RAMA, 12, 'mt-0.5'), h('code', { clase: 'min-w-0 wrap-anywhere' }, agente.rama))),
      agente.estado !== 'trabajando' && h('button', {
        clase: '-mt-1 -mr-1 inline-flex flex-none items-center rounded-lg border border-transparent p-1.5 text-tinta-3 transition-colors hover:border-coral/60 hover:bg-coral/10 hover:text-coral focus-visible:border-coral/60 focus-visible:text-coral disabled:cursor-wait disabled:opacity-50',
        type: 'button', disabled: ocupado,
        title: t('Borrar el agente: su sesión, su worktree y su conversación'), 'aria-label': t('Borrar el agente'),
        'data-foco': `pedir-borrar-${agente.id}`,
        on: { click: () => pedirBorrarAgente(agente) },
      }, icono(PAPELERA, 14))),
    h('div', { clase: 'mt-3 grid grid-cols-2 gap-2' }, acciones),
    estado.borrandoAgente === agente.id && confirmarBorrado({
      clase: 'mt-3',
      foco: `borrar-${agente.id}`,
      texto: [
        agente.auto ? t('¿Borrar el agente? Se borran su sesión, su worktree y su conversación.') : t('¿Borrar esta sesión en segundo plano? Se borran la sesión, su worktree y su conversación.'),
        agente.auto && (agente.conservado ? t('Su informe y su registro siguen en Informes/.') : t('Su informe y su registro no están conservados: se perderán.')),
        agente.vivo ? t('Antes se para.') : '',
        t('Si su rama tiene commits que no están en otra rama, no se borra.'),
      ].filter(Boolean).join(' '),
      alBorrar: () => { estado.borrandoAgente = null; accionarAgente(agente, 'borrar'); },
      alCancelar: () => { estado.borrandoAgente = null; pintarAgentes(); bloqueAgentes.querySelector(`[data-foco="pedir-borrar-${agente.id}"]`)?.focus(); },
    }));
}

function pedirBorrarAgente(agente) {
  estado.borrandoAgente = agente.id;
  armarBorrado(() => { estado.borrandoAgente = null; pintarAgentes(); });
  pintarAgentes();
  bloqueAgentes.querySelector(`[data-foco="borrar-${agente.id}"]`)?.focus();
}

const PIE_DE_INFORME = t('Lo escribe ManAgents con la sesión, git y la bóveda; las afirmaciones del agente llevan la marca de su prueba.');

function abrirInforme(titulo, url, nav = null) {
  abrirRegistro({ titulo: t('Informe · {titulo}', { titulo }), pie: PIE_DE_INFORME, url, informe: true, nav });
}

// ---------- Informes guardados: los que se conservaron en `Informes/` del proyecto ----------

const botonDeNav = (foco, trazos, texto, accion) => h('button', { clase: `${BOTON}`, type: 'button', 'data-foco': foco, on: { click: accion } }, icono(trazos, 13), texto);

function abrirInformesGuardados() {
  const d = estado.detalle;
  estado.registro = null;
  tituloRegistro.textContent = t('Informes guardados');
  pieRegistro.textContent = t('Los de {proyecto}, en Informes/ de su carpeta de la bóveda. Llegan con «Conservar», en cada agente.', { proyecto: d.nombre });
  navRegistro.hidden = true;
  textoRegistro.hidden = true;
  cuerpoInforme.hidden = false;
  delete cuerpoInforme.dataset.texto;
  cuerpoInforme.replaceChildren((d.informes || []).length
    ? h('ul', { clase: 'grid gap-2' }, d.informes.map(filaDeGuardado))
    : h('p', { clase: VACIO }, t('Todavía no hay informes guardados.')));
  if (!dialogo.open) dialogo.showModal();
  cuerpoInforme.querySelector('button')?.focus();
}

function filaDeGuardado(guardado) {
  const aspecto = TRABAJOS[guardado.estado] || TRABAJOS.desconocido;
  return h('li', {},
    h('button', {
      clase: `${TARJETA} block w-full text-left transition-colors hover:border-oro`, type: 'button',
      on: { click: () => verGuardado(guardado) },
    },
      h('span', { clase: 'block leading-tight font-semibold wrap-anywhere' }, guardado.tarea),
      h('span', { clase: 'mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-tinta-3' },
        guardado.cuando && h('span', { clase: 'inline-flex items-center gap-1' }, icono(RELOJ, 12), t('Lanzado el {cuando}', { cuando: guardado.cuando })),
        h('span', { clase: `font-semibold ${aspecto.tono}` }, aspecto.nombre),
        guardado.conservado
          ? h('span', { clase: 'text-verde' }, t('Conservado el {conservado}', { conservado: guardado.conservado }))
          : h('span', {}, t('Guardado sin conservar')),
        guardado.registro && h('span', { clase: 'inline-flex items-center gap-1' }, icono(DOCUMENTO, 12), t('con registro')))));
}

function verGuardado(guardado, registro = false) {
  const url = `/api/informe?nombre=${encodeURIComponent(estado.elegido)}&fichero=${encodeURIComponent(guardado.fichero)}`;
  const nav = [botonDeNav('nav-guardados', ATRAS, t('Informes guardados'), abrirInformesGuardados)];
  if (guardado.registro) {
    nav.push(registro
      ? botonDeNav('nav-informe', HECHO, t('Ver el informe'), () => verGuardado(guardado))
      : botonDeNav('nav-registro', DOCUMENTO, t('Registro'), () => verGuardado(guardado, true)));
  }
  if (!registro) {
    abrirInforme(guardado.tarea, url, nav);
    return;
  }
  abrirRegistro({
    titulo: t('Registro · {tarea}', { tarea: guardado.tarea }),
    pie: t('Lo que se le encargó, lo que fue diciendo y las herramientas que usó, tal como estaba al conservarlo.'),
    url: `${url}&registro=1`,
    agente: true,
    nav,
  });
}

function botonDeGuardados(d) {
  const cuantos = (d.informes || []).length;
  if (!cuantos) return null;
  return h('button', {
    clase: `${TARJETA} mt-3 flex w-full items-center gap-2 py-2.5 text-left text-sm font-semibold text-tinta-2 transition-colors hover:border-oro hover:text-oro`,
    type: 'button', 'data-foco': 'informes-guardados',
    title: t('Los informes y registros de los agentes que diste por buenos, en Informes/ del proyecto'),
    on: { click: abrirInformesGuardados },
  }, icono(DOCUMENTO, 16), t('Informes guardados'),
  h('span', { clase: 'ml-auto rounded-full bg-niebla/12 px-2 text-xs font-semibold tabular-nums text-tinta-2' }, cuantos),
  icono(FLECHA, 13));
}

// Confirmar un borrado en el sitio, sin ventana del navegador; si no se contesta, se cancela solo.
let relojBorrado;
function armarBorrado(cancelar) {
  clearTimeout(relojBorrado);
  relojBorrado = setTimeout(cancelar, 30000);
}

function confirmarBorrado({ texto, clase = '', foco, alBorrar, alCancelar }) {
  return h('div', {
    clase: `${clase} flex flex-wrap items-center gap-2 rounded-lg border border-coral/45 bg-coral/8 px-3 py-2 text-xs`,
    role: 'group', 'aria-label': t('Confirmar el borrado'),
  },
    h('p', { clase: 'min-w-0 flex-1 basis-56 leading-snug text-tinta-2' }, texto),
    h('button', {
      clase: BOTON_PELIGRO, type: 'button', 'data-foco': foco,
      on: { click: (suceso) => { suceso.currentTarget.disabled = true; clearTimeout(relojBorrado); alBorrar(); } },
    }, icono(PAPELERA, 13), t('Borrar')),
    h('button', {
      clase: 'px-1 text-xs text-tinta-3 underline decoration-niebla/40 underline-offset-4 hover:text-oro', type: 'button',
      on: { click: () => { clearTimeout(relojBorrado); alCancelar(); } },
    }, t('Cancelar')));
}

function pintarAgentes() {
  const lista = estado.agentes || [];
  bloqueAgentes.hidden = lista.length === 0;
  if (!lista.length) return;
  const foco = bloqueAgentes.contains(document.activeElement) ? document.activeElement.dataset.foco : null;
  const trabajando = lista.filter((agente) => agente.estado === 'trabajando').length;
  // Cada agente deja su sesión hasta que se borra con `claude rm`: a la vista, las vivas y las últimas.
  const recientes = lista.filter((agente, lugar) => lugar < AGENTES_A_LA_VISTA || agente.vivo);
  const visibles = estado.anteriores ? lista : recientes;
  bloqueAgentes.replaceChildren(
    h('h2', { clase: 'flex items-center gap-2 text-sm font-semibold text-tinta-2' },
      icono(AGENTE, 16), t('Agentes'),
      h('span', { clase: 'ml-auto text-xs font-normal tabular-nums text-tinta-3' },
        trabajando ? t('{n} trabajando', { n: trabajando }) : plural(lista.length, t('sesión'), t('sesiones')))),
    h('ul', { clase: 'mt-2.5 grid gap-2' }, visibles.map(filaDeAgente)),
    // `replaceChildren` pinta un `false` como texto: el botón va solo si hace falta.
    ...(lista.length <= recientes.length ? [] : [h('button', {
      clase: 'mt-2 text-xs text-tinta-3 underline decoration-niebla/40 underline-offset-4 hover:text-oro',
      type: 'button', 'data-foco': 'anteriores', 'aria-expanded': String(estado.anteriores),
      on: { click: () => { estado.anteriores = !estado.anteriores; pintarAgentes(); } },
    }, estado.anteriores ? t('Ver solo las últimas') : lista.length - recientes.length === 1 ? t('Ver 1 anterior') : t('Ver {n} anteriores', { n: lista.length - recientes.length }))]));
  if (foco) bloqueAgentes.querySelector(`[data-foco="${foco}"]`)?.focus();
}

function ponerAgentes(datos) {
  const antes = estado.agentes;
  estado.tope = datos.tope;
  if (datos.modelos) estado.modelos = datos.modelos;
  if (JSON.stringify(datos.agentes) === JSON.stringify(antes)) return;
  estado.agentes = datos.agentes;
  pintarAgentes();
  // Un agente que acaba deja escritas la bitácora y la tarea: se vuelve a leer la bóveda.
  const acabo = (antes || []).some((previo) => previo.estado === 'trabajando'
    && datos.agentes.some((agente) => agente.id === previo.id && agente.estado !== 'trabajando'));
  // Un agente que acabó con el panel cerrado deja su borrador en esta primera consulta, después de
  // leer el proyecto: la tarea que lo abre se vuelve a leer una vez.
  const sinSuInforme = antes === null
    && (estado.detalle?.tareas || []).some((tarea) => tarea.revisar && !tarea.informe && !tarea.borrador)
    && datos.agentes.some((agente) => agente.auto && agente.estado !== 'trabajando');
  if (acabo || sinSuInforme) cargar().catch(fallo);
}

async function accionarAgente(agente, accion) {
  const proyecto = estado.elegido;
  const clave = `${proyecto}/agente/${agente.id}`;
  estado.ocupados.add(clave);
  pintarAgentes();
  try {
    const datos = await api('/api/agente', { proyecto, accion, id: agente.id });
    if (accion === 'adjuntar') avisar(t('Sesión abierta en una terminal.'));
    else {
      if (estado.elegido === proyecto) ponerAgentes({ agentes: datos.agentes, tope: estado.tope });
      avisar({
        parar: t('Sesión parada. Su conversación y su rama se conservan.'),
        conservar: t('Informe y registro conservados en {conservado}.', { conservado: datos.conservado }),
        borrar: t('Agente borrado: su sesión, su worktree y su conversación.'),
      }[accion]);
      // Conservar y borrar cambian los informes guardados y el informe que abre cada tarea.
      if (accion !== 'parar' && estado.elegido === proyecto) cargar().catch(fallo);
    }
  } catch (error) {
    fallo(error);
  } finally {
    estado.ocupados.delete(clave);
    if (estado.elegido === proyecto) pintarAgentes();
    vigilar();
  }
}

// Lanzar un agente gasta tokens y trabaja solo: el botón no lanza, abre la elección de modelo,
// y es elegir uno lo que lo lanza.
function botonDeAgente(tarea) {
  const caja = h('div', { clase: 'flex flex-wrap items-center gap-1.5' });
  const foco = `agente-${tarea.linea}`;
  let reloj;

  const reposo = (enfocar) => {
    clearTimeout(reloj);
    const boton = h('button', {
      clase: `${BOTON}`, type: 'button', 'data-foco': foco,
      title: t('Abre un agente en segundo plano, en su propio worktree, para esta tarea'),
      on: { click: elegir },
    }, icono(AGENTE, 13), t('Lanzar agente'));
    caja.replaceChildren(boton);
    if (enfocar) boton.focus();
  };

  const lanzar = async (modelo) => {
    clearTimeout(reloj);
    for (const boton of caja.querySelectorAll('button')) boton.disabled = true;
    const proyecto = estado.elegido;
    const cuerpo = { proyecto, accion: 'lanzar', linea: tarea.linea, texto: tarea.texto };
    if (modelo.id) cuerpo.modelo = modelo.id;
    if (modelo.herramienta) cuerpo.herramienta = modelo.herramienta;
    const conQue = deOtraHerramienta(modelo) ? `${nombreDeHerramienta(modelo.herramienta)} (${modelo.nombre})` : modelo.id ? modelo.nombre : '';
    try {
      const datos = await api('/api/agente', cuerpo);
      if (estado.elegido === proyecto) ponerAgentes({ agentes: datos.agentes, tope: datos.tope });
      avisar(`${conQue ? t('Agente lanzado con {modelo}.', { modelo: conQue }) : t('Agente lanzado.')} ${t('Trabaja en su rama y se parará solo a los {tope} minutos.', { tope: datos.tope })}`);
    } catch (error) {
      fallo(error);
      if (error.estado === 409) cargar().catch(fallo);
    } finally {
      reposo(caja.contains(document.activeElement));
      vigilar();
    }
  };

  function elegir() {
    const modelos = estado.modelos || [{ id: null, nombre: t('Lanzar'), nota: '', defecto: true }];
    // Los de otra herramienta llevan su nombre delante: «OpenCode · su modelo».
    const opciones = modelos.map((modelo) => h('button', {
      clase: `${BOTON} disabled:cursor-wait disabled:opacity-50 ${modelo.defecto ? 'border-violeta bg-violeta/15' : ''}`,
      type: 'button', title: modelo.nota, 'data-defecto': String(modelo.defecto),
      'data-herramienta': modelo.herramienta || 'claude-code', on: { click: () => lanzar(modelo) },
    }, deOtraHerramienta(modelo) && h('span', { clase: 'font-semibold text-violeta' }, `${nombreDeHerramienta(modelo.herramienta)} ·`),
    modelo.nombre, modelo.defecto && modelos.length > 1 && h('span', { clase: 'text-xs text-tinta-3' }, t('por defecto'))));
    const varias = new Set(modelos.map((modelo) => modelo.herramienta || 'claude-code')).size > 1;
    const pregunta = varias ? t('¿Con qué herramienta y modelo?') : t('¿Con qué modelo?');
    const cancelar = h('button', {
      clase: 'px-1 text-xs text-tinta-3 underline decoration-niebla/40 underline-offset-4 hover:text-oro disabled:opacity-50',
      type: 'button', on: { click: () => reposo(true) },
    }, t('Cancelar'));
    caja.replaceChildren(
      h('p', { clase: 'w-full text-xs text-tinta-2' },
        estado.tope ? `${t('Trabajará solo hasta {tope} min.', { tope: estado.tope })} ${pregunta}` : `${t('Trabajará solo.')} ${pregunta}`),
      h('div', { clase: 'flex flex-wrap items-center gap-1.5', role: 'group', 'aria-label': t('Modelo del agente') }, opciones),
      cancelar);
    // Sin ninguno por defecto, el foco no va a un modelo: un Intro de más lo lanzaría.
    (opciones.find((opcion) => opcion.dataset.defecto === 'true') || cancelar).focus();
    // Si se deja abierto, se cierra solo: que no quede armado para un clic despistado.
    reloj = setTimeout(() => reposo(caja.contains(document.activeElement)), 30000);
  }

  reposo(false);
  return caja;
}

// ---------- Columna derecha: tareas, bitácora y ficha ----------

// Lo que separa un grupo del siguiente: el ámbito de unas tareas o el día en que se archivaron.
const tituloDeGrupo = (texto, cuantas, clase = '') => h('h3', { clase: `titulo-de-grupo ${clase}` },
  texto, h('span', { clase: 'rounded-full bg-niebla/12 px-1.5 text-xs font-semibold tabular-nums text-tinta-2' }, cuantas));

// Una tarea: su título, el detalle que lo acompaña y dónde está lo suyo en el repo.
function partesDeTarea(texto, hecha, ...etiquetas) {
  const corte = texto.indexOf(' → ');
  const [titulo, detalle] = separarTitulo(corte < 0 ? texto : texto.slice(0, corte));
  return [
    h('span', { clase: `block leading-snug font-medium wrap-anywhere ${hecha ? 'text-tinta-3 line-through' : 'text-tinta'}` }, enLinea(titulo), etiquetas),
    detalle && h('span', { clase: `mt-1 block text-sm leading-snug wrap-anywhere ${hecha ? 'text-tinta-3 line-through' : 'text-tinta-2'}` }, enLinea(detalle)),
    corte >= 0 && h('span', { clase: 'mt-1.5 flex items-start gap-1.5 text-xs text-tinta-3' },
      icono(CARPETA, 13, 'mt-0.5'), h('span', { clase: 'min-w-0 wrap-anywhere' }, enLinea(texto.slice(corte + 3)))),
  ];
}

const numero = (n) => h('span', { clase: 'mt-0.5 grid size-5.5 shrink-0 place-items-center rounded-full bg-oro/15 text-xs font-bold text-oro ring-1 ring-oro/40' }, n);

function vistaTareas(d) {
  const abiertas = d.tareas.filter((tarea) => !tarea.hecha);
  const hechas = d.tareas.length - abiertas.length;
  const turno = new Map(abiertas.slice(0, 5).map((tarea, i) => [tarea.linea, i + 1]));
  const visibles = d.tareas.filter((tarea) => coincide(`${tarea.texto} ${tarea.ambito}`));

  if (!d.tareas.length) {
    const vacio = h('p', { clase: VACIO }, t('No hay tareas. Se apuntan en Tareas.md, una línea por tarea.'));
    if (!d.archivadas) return vacio;
    vacio.classList.add('px-2');
    return [vacio, pieDeTareas(d, 0)];
  }
  if (!visibles.length) return h('p', { clase: VACIO }, t('Ninguna tarea contiene «{busqueda}».', { busqueda: buscar.value.trim() }));

  const bloques = [];
  if (!estado.busqueda && abiertas.length) {
    bloques.push(h('p', { clase: 'mb-4 flex items-center gap-2 px-2 text-xs text-tinta-3' }, numero(1),
      abiertas.length > 5 ? t('Las numeradas entran en el resumen de arranque, en ese orden.') : t('Todas entran en el resumen de arranque, en este orden.')));
  }

  const grupos = new Map();
  for (const tarea of visibles) {
    if (!grupos.has(tarea.ambito)) grupos.set(tarea.ambito, []);
    grupos.get(tarea.ambito).push(tarea);
  }
  for (const [ambito, tareas] of grupos) {
    bloques.push(h('section', { clase: 'mt-7 first:mt-0' },
      ambito && tituloDeGrupo(ambito, tareas.length, 'px-2'),
      h('ul', { clase: 'filas' }, tareas.map((tarea) => {
        const texto = sinEtiquetas(tarea.texto);
        const casilla = h('input', { clase: 'casilla', type: 'checkbox', checked: tarea.hecha, 'data-linea': tarea.linea });
        casilla.addEventListener('change', () => marcar(tarea, casilla));
        return h('li', { clase: 'tarea' },
          h('label', { clase: 'grid cursor-pointer grid-cols-[1.25rem_1.15rem_minmax(0,1fr)] items-start gap-2.5 rounded-lg px-2 py-2 transition-colors hover:bg-niebla/6' },
            turno.has(tarea.linea) ? numero(turno.get(tarea.linea)) : h('span'),
            casilla,
            h('span', { clase: 'min-w-0' },
              partesDeTarea(texto, tarea.hecha,
                tarea.auto && h('span', { clase: 'ml-2 inline-block rounded-full border border-verde px-1.5 text-xs whitespace-nowrap text-verde', title: t('La puede tomar el agente autónomo') }, 'auto'),
                tarea.revisar && h('span', { clase: 'ml-2 inline-block rounded-full border border-oro px-1.5 text-xs whitespace-nowrap text-oro', title: t('El agente la dejó hecha en su rama: falta revisarla') }, t('por revisar'))))),
          tarea.auto && !tarea.hecha && h('div', { clase: 'pb-1.5 pl-[4.3rem]' }, botonDeAgente(tarea)),
          tarea.revisar && (tarea.informe || tarea.borrador) && h('div', { clase: 'pb-1.5 pl-[4.3rem]' },
            h('button', {
              clase: `${BOTON}`, type: 'button',
              title: tarea.informe ? t('El informe conservado de su agente') : t('El informe que dejó el agente al acabar, aún sin conservar'),
              on: {
                click: () => abrirInforme(texto.split(' → ')[0], tarea.informe
                  ? `/api/informe?nombre=${encodeURIComponent(estado.elegido)}&fichero=${encodeURIComponent(tarea.informe)}`
                  : `/api/informe?nombre=${encodeURIComponent(estado.elegido)}&id=${encodeURIComponent(tarea.borrador)}`),
              },
            }, icono(HECHO, 13), t('Ver el informe'))));
      }))));
  }

  if (hechas > 0 || d.archivadas > 0) bloques.push(pieDeTareas(d, hechas));
  return bloques;
}

// Archivar las hechas y volver a ver las ya archivadas, que si no desaparecerían del panel.
function pieDeTareas(d, hechas) {
  return h('div', { clase: 'mt-5 flex flex-wrap items-center gap-2 px-2' },
    hechas > 0 && h('button', { clase: `${BOTON} archivar`, type: 'button', on: { click: archivarHechas } },
      icono(HECHO, 14), hechas === 1 ? t('Archivar la tarea hecha') : t('Archivar las {hechas} tareas hechas', { hechas })),
    d.archivadas > 0 && h('button', {
      clase: BOTON, type: 'button', 'data-foco': 'archivadas', title: t('Las tareas hechas que ya se archivaron, con su fecha'),
      on: { click: () => abrirArchivadas().catch(fallo) },
    }, icono(DOCUMENTO, 14), t('Archivadas'),
    h('span', { clase: 'rounded-full bg-niebla/12 px-1.5 text-xs tabular-nums' }, d.archivadas)));
}

async function abrirArchivadas() {
  const { nombre } = estado.detalle;
  const leyendo = h('p', { clase: 'text-sm text-tinta-3' }, t('Leyendo…'));
  estado.registro = null;
  tituloRegistro.textContent = t('Tareas archivadas');
  pieRegistro.textContent = t('Las de {proyecto}, en Tareas-hechas.md de su carpeta de la bóveda. Llegan con «Archivar» o con /bitacora.', { proyecto: nombre });
  navRegistro.hidden = true;
  textoRegistro.hidden = true;
  cuerpoInforme.hidden = false;
  delete cuerpoInforme.dataset.texto;
  cuerpoInforme.replaceChildren(leyendo);
  if (!dialogo.open) dialogo.showModal();
  let archivadas;
  try {
    ({ archivadas } = await api(`/api/archivadas?nombre=${encodeURIComponent(nombre)}`));
  } catch (error) {
    if (leyendo.isConnected) dialogo.close();
    throw error;
  }
  if (!leyendo.isConnected) return; // la ventana ya enseña otra cosa
  const dias = new Map();
  for (const hecha of archivadas) {
    if (!dias.has(hecha.fecha)) dias.set(hecha.fecha, []);
    dias.get(hecha.fecha).push(hecha);
  }
  cuerpoInforme.replaceChildren(...(dias.size
    ? [...dias].map(([fecha, suyas]) => h('section', { clase: 'mt-8 first:mt-0' },
      tituloDeGrupo(fecha || t('Sin fecha'), suyas.length),
      h('ul', { clase: 'filas' }, suyas.map(({ texto }) => h('li', { clase: 'py-3' }, partesDeTarea(sinEtiquetas(texto)))))))
    : [h('p', { clase: VACIO }, t('Todavía no hay tareas archivadas.'))]));
  cuerpoInforme.scrollTop = 0;
}

// Las entradas de la bitácora son listas «Campo: texto»; cada campo conocido lleva su icono.
// Se reconocen en cualquiera de los idiomas de ManAgents: las notas pueden venir de antes de cambiarlo.
const ASPECTO_DE_CAMPO = {
  Hecho: { trazos: HECHO, clase: 'text-verde' },
  Comprobado: { trazos: HECHO, clase: 'text-verde' },
  Pendiente: { trazos: RELOJ, clase: 'text-oro' },
  'Seguir por': { trazos: FLECHA, clase: 'text-enlace' },
  'Rama y commit': { trazos: RAMA, clase: 'text-tinta-3' },
  Motivo: { trazos: BRUJULA, clase: 'text-violeta' },
  Pregunta: { trazos: BRUJULA, clase: 'text-violeta' },
};
const CAMPOS = Object.fromEntries(Object.entries(CAMPOS_DE_BITACORA)
  .flatMap(([campo, nombres]) => nombres.map((nombre) => [plano(nombre), ASPECTO_DE_CAMPO[campo]])));

function campoDeBitacora(texto) {
  const partes = texto.match(/^([^:`*]{2,40}):\s+([\s\S]*)$/);
  if (!partes) return h('div', { clase: 'pl-7 text-sm text-tinta-2' }, enLinea(texto));
  // «Comprobado con datos reales» cuenta como «Comprobado».
  const nombre = plano(partes[1]);
  const clave = Object.keys(CAMPOS).find((campo) => nombre === campo || nombre.startsWith(`${campo} `));
  const conocido = clave ? CAMPOS[clave] : null;
  const tono = conocido ? conocido.clase : 'text-tinta-3';
  return h('div', { clase: 'grid grid-cols-[1.1rem_minmax(0,1fr)] gap-x-2.5' },
    icono(conocido ? conocido.trazos : PUNTO, 15, `mt-0.5 ${tono}`),
    h('div', { clase: 'min-w-0' },
      h('dt', { clase: `text-xs font-semibold ${tono}` }, partes[1]),
      h('dd', { clase: 'text-sm text-tinta-2' }, enLinea(partes[2]))));
}

function vistaBitacora(d) {
  if (!d.bitacora.length) return h('p', { clase: VACIO }, t('Todavía no hay entradas. Escribe /bitacora al cerrar una sesión y aparecerá aquí.'));
  return h('ol', { clase: 'relative ml-1.5 border-l border-niebla/25' }, d.bitacora.map((entrada, i) => {
    const [fecha, ...resto] = entrada.titulo.split(' · ');
    const elementos = elementosDeLista(entrada.cuerpo);
    return h('li', { clase: 'relative pb-7 pl-5 last:pb-0' },
      h('span', {
        clase: i === 0
          ? 'absolute top-1.5 -left-[0.33rem] size-2.5 rounded-full bg-oro shadow-[0_0_10px_rgba(242,193,78,0.85)]'
          : 'absolute top-1.5 -left-[0.33rem] size-2.5 rounded-full bg-tinta-3',
      }),
      resto.length > 0 && h('p', { clase: 'text-xs tabular-nums text-tinta-3' }, fecha),
      h('h3', { clase: 'leading-snug font-semibold' }, resto.length ? resto.join(' · ') : entrada.titulo),
      elementos ? h('dl', { clase: 'mt-3 grid gap-3' }, elementos.map(campoDeBitacora)) : h('div', { clase: 'mt-2' }, markdown(entrada.cuerpo)));
  }));
}

function vistaFicha(d) {
  const cuerpo = markdown(d.ficha, { sinTitulo: true });
  for (const bloque of [...cuerpo.querySelectorAll('pre')]) {
    const copiar = h('button', {
      clase: 'absolute top-2 right-2 inline-flex items-center gap-1 rounded-md border border-niebla/25 bg-panel/90 px-2 py-0.5 text-xs text-tinta-2 opacity-0 transition group-hover:opacity-100 hover:border-oro hover:text-oro focus-visible:opacity-100',
      type: 'button',
    }, icono(COPIAR, 12), t('Copiar'));
    copiar.addEventListener('click', async () => {
      try {
        await navigator.clipboard.writeText(bloque.textContent);
        avisar(t('Copiado al portapapeles.'));
      } catch {
        avisar(t('El navegador no ha dejado copiar.'), true);
      }
    });
    const marco = h('div', { clase: 'group relative' });
    bloque.replaceWith(marco);
    marco.append(bloque, copiar);
  }
  return [d.actualizada && h('p', { clase: 'mb-4 text-xs text-tinta-3' }, t('Actualizada el {actualizada}', { actualizada: d.actualizada })), cuerpo];
}

const PESTANAS = [['tareas', t('Tareas'), HECHO], ['bitacora', t('Bitácora'), LIBRO], ['ficha', t('Ficha'), DOCUMENTO]];

function pintarLateral(conservar = false) {
  const d = estado.detalle;
  if (!d.tiene_ficha) {
    lateral.replaceChildren(h('div', { clase: `${DESPLAZA} p-5`, 'data-desplaza': true },
      h('h2', { clase: 'mb-2 font-titulo text-2xl' }, t('Sin ficha todavía')),
      h('p', { clase: VACIO }, t('Esta carpeta no tiene notas en la bóveda. Con su ficha aparecerán aquí sus tareas y su bitácora, y las sesiones nuevas arrancarán con un resumen.'))));
    return;
  }
  const previo = lateral.querySelector('[data-desplaza]');
  const altura = conservar && previo ? previo.scrollTop : 0;
  const abiertas = d.tareas.filter((tarea) => !tarea.hecha).length;
  // Con una búsqueda se ven las tareas encontradas, esté la pestaña que esté.
  const pestana = estado.busqueda ? 'tareas' : estado.pestana;
  const vista = { tareas: vistaTareas, bitacora: vistaBitacora, ficha: vistaFicha }[pestana](d);

  lateral.replaceChildren(
    h('div', { clase: 'flex flex-none flex-wrap gap-1 border-b border-niebla/15 px-3 pt-2', role: 'tablist' },
      PESTANAS.map(([id, nombre, trazos]) => h('button', {
        clase: '-mb-px flex items-center gap-2 border-b-2 border-transparent px-3 pt-2 pb-2.5 font-semibold text-tinta-3 transition-colors hover:text-tinta aria-selected:border-oro aria-selected:text-tinta',
        type: 'button', role: 'tab', 'aria-selected': pestana === id ? 'true' : 'false',
        on: { click: () => cambiarPestana(id) },
      },
        icono(trazos, 15), nombre,
        id === 'tareas' && h('span', { clase: 'rounded-full bg-niebla/15 px-1.5 text-xs tabular-nums text-tinta-2' }, abiertas)))),
    h('div', { clase: `${DESPLAZA} px-4 pt-4 pb-5`, role: 'tabpanel', 'data-desplaza': true }, vista));
  lateral.querySelector('[data-desplaza]').scrollTop = altura;
}

// Pulsar una pestaña acaba la búsqueda, si la hay.
function cambiarPestana(id) {
  estado.pestana = id;
  guardado('managents-pestana', id);
  limpiarBusqueda();
  pintarLateral();
}

// ---------- Tareas dentro del modo sesión ----------
// La misma lista que en la cabina, con sus casillas y sus agentes. Con una búsqueda van debajo
// las sesiones encontradas: en el modo sesión no hay otra lista donde enseñarlas.

function sesionesEncontradas(d) {
  const abiertas = sesionesAbiertas();
  const todas = enLista(d);
  const encontradas = todas.filter((sesion) => coincide(textoDeSesion(sesion)));
  return h('section', { clase: 'mt-6 border-t border-niebla/12 pt-4', 'aria-label': t('Sesiones encontradas') },
    h('h3', { clase: 'mb-1.5 flex items-center gap-2 px-2 text-xs font-semibold text-tinta-3' }, t('Sesiones'),
      h('span', { clase: 'rounded-full bg-niebla/12 px-1.5 text-xs tabular-nums' }, t('{n} de {total}', { n: encontradas.length, total: todas.length }))),
    encontradas.length
      ? h('ul', { clase: 'grid gap-0.5' }, encontradas.map((sesion) => h('li', {
        clase: 'grid grid-cols-[minmax(0,1fr)_auto] items-center gap-2 rounded-lg px-2 py-1.5 transition-colors hover:bg-niebla/6',
      },
        h('span', { clase: 'min-w-0' },
          h('span', { clase: 'block truncate text-base font-semibold' }, sesion.titulo || t('Sin título')),
          h('span', { clase: 'mt-0.5 flex items-center gap-3 text-xs text-tinta-3' },
            h('span', { clase: 'inline-flex shrink-0 items-center gap-1' }, icono(RELOJ, 12), cuando(sesion.fecha)),
            etiquetaDeHerramienta(sesion),
            sesion.contexto != null && h('span', { clase: esPesada(sesion) ? 'shrink-0 tabular-nums text-coral' : 'shrink-0 tabular-nums' }, enMiles(sesion.contexto)),
            sesion.rama && h('span', { clase: 'inline-flex min-w-0 items-center gap-1' }, icono(RAMA, 12), h('span', { clase: 'truncate font-mono text-xs' }, sesion.rama)))),
        botonesDeReanudar(sesion, abiertas))))
      : h('p', { clase: `${VACIO} px-2 text-sm` }, t('Ninguna sesión contiene «{busqueda}».', { busqueda: buscar.value.trim() })));
}

function pintarTareasDeSesion() {
  const d = estado.detalle;
  if (!d || !modoSesion) return;
  const altura = tareasDeSesion.scrollTop;
  modoSesion.anotarTareas(d.tiene_ficha ? d.tareas.filter((tarea) => !tarea.hecha).length : null);
  const astro = h('span', { clase: 'size-1.5 rounded-full shadow-[0_0_8px_currentColor]' });
  astro.style.backgroundColor = colorDeProyecto(d.nombre);
  astro.style.color = colorDeProyecto(d.nombre);
  const vista = d.tiene_ficha
    ? vistaTareas(d)
    : h('p', { clase: VACIO }, t('Esta carpeta no tiene ficha en la bóveda: sus tareas aparecerán aquí cuando la tenga.'));
  if (!Array.isArray(vista)) vista.classList.add('px-2'); // un aviso suelto, alineado con las filas
  tareasDeSesion.replaceChildren(...[
    h('p', { clase: 'mb-3 flex items-center gap-2 px-2 text-xs text-tinta-3' }, astro,
      h('span', { clase: 'min-w-0 truncate' }, estado.busqueda ? t('«{busqueda}» en {proyecto}', { busqueda: buscar.value.trim(), proyecto: d.nombre }) : t('Tareas de {proyecto}', { proyecto: d.nombre }))),
    vista,
    estado.busqueda && sesionesEncontradas(d),
  ].flat().filter(Boolean));
  tareasDeSesion.scrollTop = altura;
}

// ---------- Pantalla ----------

function pintarMensaje(titulo, ...parrafos) {
  if (modoSesion && estado.modo === 'sesion') {
    estado.modo = 'cabina';
    modoSesion.salir();
    aplicarModo();
  }
  barraProyectos.replaceChildren();
  principal.replaceChildren(h('div', { clase: 'm-auto max-w-xl rounded-2xl border border-niebla/15 bg-panel/75 px-9 py-8 backdrop-blur-xl' },
    h('h1', { clase: 'mb-3 font-titulo text-4xl leading-tight' }, titulo),
    parrafos.map((parrafo) => h('p', { clase: 'mt-2 text-tinta-2' }, parrafo))));
}

function pintarTodo() {
  if (!cabina.isConnected) {
    principal.replaceChildren(cabina, modoSesion.vista);
    aplicarModo();
  }
  pintarBarra();
  pintarServicios();
  pintarAgentes();
  pintarIdentidad();
  pintarLeyenda();
  pintarSesiones();
  pintarLateral(true);
  pintarTareasDeSesion();
  if (escena) {
    escena.mostrar({ proyecto: estado.detalle.nombre, planetas: estado.detalle.planetas, umbral: estado.aviso });
    escena.seleccionar(planetaDe(estado.sesion));
  }
}

// ---------- Modo sesión: las terminales abiertas dentro del panel ----------
// La cabina y el modo sesión están montados a la vez; solo uno a la vista.

// Al abrirse, acabar o cerrarse una terminal: el acceso de la barra y las marcas de la cabina.
function alCambiarTerminales() {
  pintarAcceso();
  if (estado.detalle && cabina.isConnected) {
    pintarSesiones();
    pintarIdentidad();
    if (estado.busqueda) pintarTareasDeSesion();
  }
}

function pintarAcceso() {
  const abiertas = modoSesion ? modoSesion.abiertas() : [];
  accesoSesiones.hidden = estado.modo === 'sesion' || !abiertas.length;
  accesoSesiones.lastElementChild.textContent = plural(abiertas.length, t('abierta'), t('abiertas'));
  accesoSesiones.firstElementChild.className = abiertas.some((terminal) => terminal.viva)
    ? `size-2 rounded-full ${BRILLO_VERDE}`
    : 'size-2 rounded-full bg-tinta-3';
}

function aplicarModo() {
  const enSesion = estado.modo === 'sesion';
  cabina.hidden = enSesion;
  modoSesion.vista.hidden = !enSesion;
  barraProyectos.hidden = enSesion;
  modoSesion.pestanas.hidden = !enSesion;
  pintarAcceso();
  pintarCuota();
}

function cambiarModo(modo) {
  limpiarBusqueda(); // lo que se buscaba era de lo que se estaba viendo
  estado.modo = modo;
  guardado('managents-modo', modo);
  aplicarModo();
  if (modo === 'sesion') {
    window.scrollTo(0, 0);
    modoSesion.entrar();
  } else {
    modoSesion.salir();
    cargar().catch(fallo);
  }
}

// Abre la sesión dentro del panel y pasa al modo sesión con su pestaña.
// Mientras la herramienta instala lo que piden sus plugins (al arrancar ManAgents, `precalentar.py`),
// ManAgents no abre la sesión: dice cuánto lleva y aquí se enseña una barra hasta que la abre. La barra se
// llena contra lo que suele tardar la primera vez y no pasa del 95 % hasta que acaba.
const PRECALENTAR_SUELE = 180;
let esperaDeCarga = 0; // cada espera nueva (o «Cancelar») deja sin efecto la anterior
let despertarCarga = null; // corta la pausa entre dos peticiones: «Cancelar» no espera a la siguiente
function cancelarCarga() {
  esperaDeCarga += 1;
  carga.hidden = true;
  if (despertarCarga) despertarCarga();
}
function pausaDeCarga(milisegundos) {
  return new Promise((listo) => {
    const despertar = () => { if (despertarCarga === despertar) despertarCarga = null; listo(); };
    despertarCarga = despertar;
    setTimeout(despertar, milisegundos);
  });
}
const carga = h('div', {
  clase: 'fixed bottom-6 left-1/2 z-30 w-[min(28rem,calc(100vw-2rem))] -translate-x-1/2 rounded-xl border border-niebla/25 bg-noche/95 px-4 py-3 shadow-2xl backdrop-blur',
  role: 'status', 'aria-live': 'polite', hidden: true,
});
document.body.append(carga);

function pintarCarga(cargando) {
  const lleno = h('span', { clase: 'block h-full rounded-full bg-linear-to-r from-verde/50 to-verde transition-[width] duration-1000 ease-linear' });
  lleno.style.width = `${Math.min(95, (cargando.segundos / PRECALENTAR_SUELE) * 100)}%`;
  carga.replaceChildren(
    h('div', { clase: 'flex items-baseline justify-between gap-3' },
      h('span', { clase: 'font-semibold text-tinta' }, t('Cargando los plugins de {herramienta}…', { herramienta: nombreDeHerramienta(cargando.herramienta) })),
      h('span', { clase: 'text-xs tabular-nums text-tinta-3' }, `${cargando.segundos} s`)),
    h('div', { clase: 'mt-2 h-1.5 overflow-hidden rounded-full bg-niebla/15' }, lleno),
    h('div', { clase: 'mt-2 flex items-baseline justify-between gap-3 text-xs text-tinta-3' },
      h('span', {}, t('La primera vez tarda unos minutos; la sesión se abre sola al acabar.')),
      h('button', {
        clase: 'shrink-0 underline decoration-tinta-3/40 underline-offset-4 transition-colors hover:text-tinta', type: 'button',
        on: { click: cancelarCarga },
      }, t('Cancelar'))));
  carga.hidden = false;
}

async function abrirDentro(boton, ruta, extra = {}) {
  boton.disabled = true;
  const espera = ++esperaDeCarga;
  const cuerpo = { proyecto: estado.elegido, ...extra }; // el proyecto del clic, aunque se elija otro mientras carga
  try {
    let datos = await api(ruta, cuerpo);
    while (datos.cargando && espera === esperaDeCarga) {
      pintarCarga(datos.cargando);
      await pausaDeCarga(1500);
      if (espera !== esperaDeCarga) return;
      datos = await api(ruta, cuerpo);
    }
    if (espera !== esperaDeCarga) return;
    carga.hidden = true;
    modoSesion.mostrar(datos.terminal.id);
    cambiarModo('sesion');
  } catch (error) {
    if (espera === esperaDeCarga) carga.hidden = true;
    fallo(error);
  } finally {
    // Tras abrirla, una pausa contra el doble clic; si se canceló la espera, se puede volver a pedir ya.
    setTimeout(() => { boton.disabled = false; }, espera === esperaDeCarga ? 1500 : 0);
  }
}

// ---------- Acciones ----------

async function cargar() {
  botonActualizar.firstElementChild.classList.add('animate-spin');
  try {
    const datos = await api('/api/proyectos');
    estado.proyectos = datos.proyectos;
    estado.aviso = datos.aviso_contexto;
    estado.carpeta = datos.carpeta;
    if (!estado.proyectos.some((proyecto) => proyecto.nombre === estado.elegido)) {
      const primero = estado.proyectos.find((proyecto) => proyecto.tiene_ficha) || estado.proyectos[0];
      estado.elegido = primero ? primero.nombre : null;
    }
    if (!estado.elegido) {
      estado.detalle = null; // el que se veía puede ser el que se acaba de borrar
      pintarMensaje(t('Todavía no hay proyectos'), t('Aparecen aquí las carpetas de tu directorio de proyectos y las fichas de la bóveda.'),
        h('button', { clase: `${BOTON} mt-2`, type: 'button', 'data-foco': 'proyecto-nuevo', on: { click: abrirAlta } }, icono(MAS, 14), t('Crear el primero')));
      return;
    }
    const elegido = estado.elegido;
    const detalle = await api(`/api/proyecto?nombre=${encodeURIComponent(elegido)}`);
    const costes = await api('/api/coste').catch((error) => { if (error instanceof SinLlave) throw error; return { proyectos: {} }; });
    // Mientras llegaba se ha pasado a otro proyecto: lo pinta su propia carga. Pintar este taparía el elegido.
    if (estado.elegido !== elegido) return;
    estado.detalle = detalle;
    estado.costes = costes.proyectos;
    // La elegida puede haber dejado paso a otra con un `/clear`: se sigue en su hilo.
    estado.sesion = detalle.planetas.find((planeta) => planeta.id === planetaDe(estado.sesion))?.sesion ?? null;
    cargarCuota().catch(() => {});
    pintarTodo();
    vigilar();
  } finally {
    botonActualizar.firstElementChild.classList.remove('animate-spin');
  }
}

// ---------- Cuota ----------

const aHora = (segundos) => aLaHora(new Date(segundos * 1000));

// Una ventana de la cuota: su nombre, una barra que se llena con lo gastado y la hora del reinicio.
// Cada ventana tiene su color (5 h dorado, semana violeta) y pasa a coral cuando va por el 85 %.
const VENTANAS = {
  cinco: { nombre: '5 h', texto: 'text-oro', barra: 'bg-oro', borde: 'border-oro/40 bg-oro/8' },
  semana: { nombre: t('semana'), texto: 'text-violeta', barra: 'bg-violeta', borde: 'border-violeta/40 bg-violeta/8' },
};

function ventanaDeCuota(clave, datos) {
  const estilo = VENTANAS[clave];
  const alta = datos.porcentaje >= 85;
  const lleno = h('span', { clase: `absolute inset-y-0 left-0 rounded-full ${alta ? 'bg-coral' : estilo.barra}` });
  lleno.style.width = `${Math.max(2, Math.min(100, datos.porcentaje))}%`;
  return h('span', {
    clase: `inline-flex items-center gap-2 rounded-full border px-3 py-1 ${alta ? 'border-coral/50 bg-coral/10' : estilo.borde}`,
    title: `${estilo.nombre}: ${t('{uso} % usado · reinicia {hora}', { uso: Math.round(datos.porcentaje), hora: aHora(datos.reinicia) })}`,
  },
  h('span', { clase: `font-semibold ${alta ? 'text-coral' : estilo.texto}` }, estilo.nombre),
  h('span', { clase: 'relative block h-1.5 w-9 overflow-hidden 2xl:w-14 rounded-full bg-niebla/15 max-[28rem]:hidden' }, lleno),
  h('span', { clase: `font-semibold tabular-nums ${alta ? 'text-coral' : 'text-tinta'}` }, t('{uso} %', { uso: Math.round(datos.porcentaje) })),
  h('span', { clase: 'text-tinta-3 tabular-nums' }, aHora(datos.reinicia)));
}

// Lo usado en 5 h por una herramienta sin cuota (OpenCode): no hay límite que llenar, así que en vez
// de la barra lleva una columna por cada media hora, con la suma y los dólares. La altura va con la raíz
// de sus tokens frente a la mayor: con una escala lineal, un pico deja las demás como puntos. La cifra
// exacta de cada una, en su título. La forma y el dorado son los de la ventana de 5 h de una cuota.
function ventanaDeUso(uso) {
  const estilo = VENTANAS.cinco;
  const mayor = Math.max(...uso.tramos);
  const columnas = uso.tramos.map((tokens, i) => {
    const desde = uso.desde + i * uso.tramo;
    const barra = h('span', { clase: `block w-full rounded-t-[2px] ${tokens ? estilo.barra : 'bg-niebla/20'}` });
    barra.style.height = tokens ? `${Math.max(20, Math.sqrt(tokens / mayor) * 100)}%` : '2px';
    return h('span', { clase: 'flex h-full w-1 items-end', title: `${aHora(desde)}–${aHora(desde + uso.tramo)}: ${tokens ? `${enMiles(tokens)} tokens` : t('sin uso')}` }, barra);
  });
  const resumen = uso.tokens
    ? t('{n} tokens y {coste} en las últimas 5 horas.', { n: conMiles(uso.tokens), coste: enDolares(uso.coste) })
    : t('Sin uso en las últimas 5 horas.');
  return h('span', {
    clase: `inline-flex items-center gap-2 rounded-full border px-3 py-1 ${estilo.borde}`,
    title: `${resumen} ${t('Es de todas las carpetas. No tiene cuota: cada columna es media hora.')}`,
  },
  h('span', { clase: `font-semibold ${estilo.texto}` }, estilo.nombre),
  h('span', { clase: 'flex h-4 items-end gap-0.5' }, columnas),
  uso.tokens
    ? [h('span', { clase: 'font-semibold tabular-nums text-tinta' }, enMiles(uso.tokens)),
      h('span', { clase: 'text-tinta-3 tabular-nums' }, enDolares(uso.coste))]
    : h('span', { clase: 'text-tinta-3' }, t('sin uso')));
}

// La herramienta en uso: la de la sesión que se ve en el modo sesión. En la cabina no hay ninguna.
const herramientaEnUso = () => (estado.modo === 'sesion' && estado.sesionVista?.herramienta) || null;

// La franja enseña solo la cuota de la herramienta en uso: la de otra no dice nada de lo que se hace
// (con OpenCode, «Claude Code sin datos») y cambia al pasar de una sesión a otra de otra herramienta.
// En la cabina, o sin saber de qué herramienta es la sesión, no sale.
function pintarCuota() {
  const enUso = herramientaEnUso();
  const vistas = estado.cuotas.filter(({ nombre }) => nombre === enUso);
  franjaCuota.replaceChildren(...vistas.map(({ nombre, cuota, uso_5h: uso }) => {
    const { cinco_horas: cinco, semanal } = cuota || {};
    let ventanas;
    if (cinco || semanal) {
      ventanas = [cinco && ventanaDeCuota('cinco', cinco), semanal && ventanaDeCuota('semana', semanal)];
    } else if (uso) {
      ventanas = ventanaDeUso(uso);
    } else {
      ventanas = h('span', { clase: 'text-tinta-2', title: (cuota && cuota.nota) || t('Sin dato de la cuota') }, t('sin datos'));
    }
    return h('span', { clase: 'inline-flex flex-wrap items-center gap-x-3 gap-y-1.5 whitespace-nowrap' },
      h('span', { clase: 'text-tinta-3 max-[32rem]:hidden min-[80rem]:max-[90rem]:sr-only' }, nombreDeHerramienta(nombre)), ventanas);
  }));
  franjaCuota.hidden = vistas.length === 0;
}

async function cargarCuota() {
  try {
    estado.cuotas = (await api('/api/cuota')).herramientas;
  } catch (error) {
    if (error instanceof SinLlave) throw error;
    estado.cuotas = [];
  }
  pintarCuota();
}

setInterval(() => { if (estado.llave && !document.hidden) cargarCuota().catch(() => {}); }, 60000);

async function elegir(nombre) {
  if (nombre === estado.elegido) return;
  estado.elegido = nombre;
  estado.sesion = null;
  estado.servicios = null;
  estado.agentes = null;
  estado.anteriores = false;
  if (dialogo.open) dialogo.close();
  guardado('managents-proyecto', nombre);
  if (escena) escena.despedir();
  try {
    await cargar();
    if (estado.elegido !== nombre) return;
    for (const zona of cabina.querySelectorAll('[data-desplaza]')) zona.scrollTop = 0;
    window.scrollTo(0, 0);
  } catch (error) {
    if (estado.elegido !== nombre) return;
    // Sigue a la vista el de antes: que se pueda volver a pulsar el que ha fallado.
    if (estado.detalle) {
      estado.elegido = estado.detalle.nombre;
      pintarTodo();
    }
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
  pintarTareasDeSesion();
  pintarIdentidad();
  if (lineaConFoco != null) {
    const donde = estado.modo === 'sesion' ? tareasDeSesion : lateral;
    const casilla = donde.querySelector(`input[data-linea="${lineaConFoco}"]`);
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

// ---------- Proyecto nuevo ----------

// La página solo manda los textos: dónde se crea y qué se ejecuta lo decide el servidor (`alta.py`).
const nombreNuevo = h('input', { clase: CAMPO, type: 'text', name: 'nombre', required: '', maxlength: '60', autocomplete: 'off', spellcheck: 'false' });
const resumenNuevo = h('input', { clase: CAMPO, type: 'text', name: 'resumen', required: '', maxlength: '200', autocomplete: 'off', placeholder: t('En una frase: para quién es y qué hace') });
const tareaNueva = h('input', { clase: CAMPO, type: 'text', name: 'tarea', maxlength: '300', autocomplete: 'off' });
const definirNuevo = h('input', { clase: 'mt-1 size-4 shrink-0 accent-oro', type: 'checkbox', name: 'definir' });
const rutaNueva = h('p', { clase: 'mt-1.5 font-mono text-xs wrap-anywhere text-tinta-3' });
const errorNuevo = h('p', { clase: 'text-sm text-coral', role: 'alert', hidden: true });
const botonCrear = h('button', { clase: 'inline-flex items-center gap-1.5 rounded-lg bg-oro px-4 py-1.5 text-sm font-bold text-oro-tinta transition-opacity disabled:cursor-wait disabled:opacity-50', type: 'submit' }, t('Crear'));
const formularioNuevo = h('form', { clase: 'grid gap-4 px-5 py-4' },
  h('div', {}, h('label', { clase: 'block text-sm font-semibold' }, t('Nombre'), nombreNuevo), rutaNueva),
  h('label', { clase: 'block text-sm font-semibold' }, t('Qué es'), resumenNuevo),
  h('label', { clase: 'block text-sm font-semibold' }, t('Primera tarea '), h('span', { clase: 'font-normal text-tinta-3' }, t('(opcional)')), tareaNueva),
  h('label', { clase: 'flex items-start gap-2.5 text-sm' }, definirNuevo,
    h('span', {}, t('Definirlo con Claude al crearlo'),
      h('span', { clase: 'block text-xs text-tinta-3' }, t('Abre una sesión que te pregunta y completa la ficha y las tareas.')))),
  errorNuevo,
  h('div', { clase: 'flex justify-end gap-2' },
    h('button', { clase: BOTON, type: 'button', on: { click: () => ventanaNuevo.close() } }, t('Cancelar')), botonCrear));
const ventanaNuevo = h('dialog', {
  clase: 'm-auto w-[min(32rem,calc(100vw-2rem))] overflow-hidden rounded-2xl border border-niebla/20 bg-panel/95 p-0 text-tinta shadow-2xl backdrop:bg-abismo/75 backdrop:backdrop-blur-sm',
  'aria-labelledby': 'titulo-nuevo',
},
  h('h2', { id: 'titulo-nuevo', clase: 'border-b border-niebla/15 px-5 py-3.5 font-titulo text-2xl leading-tight' }, t('Proyecto nuevo')),
  formularioNuevo);
document.body.append(ventanaNuevo);

const pintarRutaNueva = () => { const ruta = `${estado.carpeta}/${nombreNuevo.value.trim() || '…'}`; rutaNueva.textContent = t('Se creará en {ruta}', { ruta }); };
nombreNuevo.addEventListener('input', pintarRutaNueva);
formularioNuevo.addEventListener('submit', crearProyecto);

function abrirAlta() {
  formularioNuevo.reset();
  definirNuevo.checked = true;
  errorNuevo.hidden = true;
  pintarRutaNueva();
  ventanaNuevo.showModal();
  nombreNuevo.focus();
}

async function crearProyecto(suceso) {
  suceso.preventDefault();
  if (botonCrear.disabled) return;
  const definir = definirNuevo.checked;
  botonCrear.disabled = true;
  errorNuevo.hidden = true;
  try {
    const { proyecto } = await api('/api/proyecto', { proyecto: nombreNuevo.value, resumen: resumenNuevo.value, tarea: tareaNueva.value });
    ventanaNuevo.close();
    await elegir(proyecto);
    avisar(t('Proyecto «{proyecto}» creado.', { proyecto }));
    // El proyecto ya está: si la sesión no se abre, se dice aparte y se puede seguir con «Nueva sesión».
    if (definir) await abrirDentro(botonCrear, '/api/definir', { proyecto });
  } catch (error) {
    if (error instanceof SinLlave) { ventanaNuevo.close(); fallo(error); return; }
    errorNuevo.textContent = error.message;
    errorNuevo.hidden = false;
  } finally {
    botonCrear.disabled = false;
  }
}

// ---------- Borrar un proyecto ----------

// Dos confirmaciones: ver qué se borra y seguir; después, escribir el nombre. El servidor lo comprueba todo
// otra vez (`baja.py`): la página solo dice qué proyecto y qué nombre se ha escrito.
const VENTANA_DE_BAJA = 'm-auto w-[min(34rem,calc(100vw-2rem))] overflow-hidden rounded-2xl border border-coral/40 bg-panel/95 p-0 text-tinta shadow-2xl backdrop:bg-abismo/75 backdrop:backdrop-blur-sm';
const tituloBaja = h('h2', { id: 'titulo-baja', clase: 'border-b border-niebla/15 px-5 py-3.5 font-titulo text-2xl leading-tight wrap-anywhere' });
const cuerpoBaja = h('div', { clase: 'max-h-[70vh] overflow-y-auto px-5 py-4 text-sm' });
const ventanaBaja = h('dialog', { clase: VENTANA_DE_BAJA, 'aria-labelledby': 'titulo-baja' }, tituloBaja, cuerpoBaja);
document.body.append(ventanaBaja);

const cancelarBaja = (texto) => h('button', { clase: BOTON, type: 'button', 'data-foco': 'cancelar-baja', on: { click: () => ventanaBaja.close() } }, texto);
const listaDeBaja = (titulo, clase, textos) => h('div', { clase: `mt-4 rounded-lg border px-3 py-2.5 ${clase}` },
  h('h3', { clase: 'font-semibold' }, titulo),
  h('ul', { clase: 'mt-1 grid list-disc gap-1 pl-4 text-tinta-2' }, textos.map((texto) => h('li', { clase: 'wrap-anywhere' }, texto))));

async function abrirBaja(boton, nombre) {
  boton.disabled = true;
  try {
    const datos = await api(`/api/baja?nombre=${encodeURIComponent(nombre)}`);
    if (estado.elegido !== nombre) return; // mientras contestaba se ha pasado a otro
    pintarBaja(datos);
    ventanaBaja.showModal();
    ventanaBaja.querySelector('[data-foco="cancelar-baja"]').focus();
  } catch (error) {
    fallo(error);
  } finally {
    boton.disabled = false;
  }
}

function pintarBaja(datos) {
  const impedido = datos.impedimentos.length > 0;
  const sitio = (nombre, ruta) => ruta && h('li', { clase: 'wrap-anywhere' }, `${nombre} `, h('code', { clase: 'text-xs text-tinta-3' }, ruta));
  tituloBaja.textContent = t('Borrar «{proyecto}»', { proyecto: datos.proyecto });
  cuerpoBaja.replaceChildren(...[
    h('p', {}, t('Va a la papelera del sistema, de donde se puede restaurar:')),
    h('ul', { clase: 'mt-1.5 grid list-disc gap-1 pl-4' }, sitio(t('La carpeta'), datos.carpeta), sitio(t('Las notas'), datos.notas)),
    impedido && listaDeBaja(t('Ahora no se puede borrar'), 'border-coral/50 bg-coral/8', datos.impedimentos),
    datos.avisos.length > 0 && listaDeBaja(t('Antes de seguir'), 'border-oro/40 bg-oro/8', datos.avisos),
    h('p', { clase: 'mt-4 text-xs text-tinta-3' }, t('Se quedan: su coste en el libro, sus conversaciones, sus servicios en la configuración, los contenedores y volúmenes de Docker y el repositorio remoto. Cierra también las sesiones que tengas fuera del panel.')),
    h('div', { clase: 'mt-5 flex justify-end gap-2' },
      cancelarBaja(impedido ? t('Cerrar') : t('Cancelar')),
      !impedido && h('button', { clase: BOTON_PELIGRO, type: 'button', 'data-foco': 'seguir-baja', on: { click: () => pintarNombreDeBaja(datos) } }, t('Continuar'))),
  ].filter(Boolean));
}

function pintarNombreDeBaja(datos) {
  const igual = (texto) => texto.normalize('NFC').trim();
  const campo = h('input', { clase: CAMPO, type: 'text', name: 'confirmacion', autocomplete: 'off', spellcheck: 'false' });
  const error = h('p', { clase: 'mt-3 text-coral', role: 'alert', hidden: true });
  const boton = h('button', { clase: `${BOTON_PELIGRO} disabled:cursor-not-allowed`, type: 'submit', disabled: true }, icono(PAPELERA, 13), t('Borrar proyecto'));
  const coincide = () => igual(campo.value) === igual(datos.proyecto);
  campo.addEventListener('input', () => { boton.disabled = !coincide(); });
  const formulario = h('form', {},
    h('label', { clase: 'block font-semibold' },
      enTrozos('Para borrarlo, escribe su nombre: {nombre}', { nombre: h('code', { clase: 'text-coral select-all' }, datos.proyecto) }), campo),
    error,
    h('div', { clase: 'mt-5 flex justify-end gap-2' }, cancelarBaja(t('Cancelar')), boton));
  formulario.addEventListener('submit', async (suceso) => {
    suceso.preventDefault();
    if (boton.disabled || !coincide()) return;
    boton.disabled = true;
    error.hidden = true;
    try {
      await api('/api/baja', { proyecto: datos.proyecto, confirmacion: campo.value });
    } catch (motivo) {
      if (motivo instanceof SinLlave) { ventanaBaja.close(); fallo(motivo); return; }
      error.textContent = motivo.message;
      error.hidden = false;
      boton.disabled = !coincide();
      return;
    }
    ventanaBaja.close();
    await elegir(null); // el primero que quede
    avisar(t('Proyecto «{proyecto}» borrado: está en la papelera.', { proyecto: datos.proyecto }));
  });
  cuerpoBaja.replaceChildren(formulario);
  campo.focus();
}

// ---------- Las reglas de un proyecto ----------

// Qué controles están puestos de verdad, mirándolo al abrir, y qué reglas hacen cumplir. Desde aquí solo se aprieta:
// activar los controles y encender una regla. Lo que afloja (desactivar, apagar una, permitir, decir qué pruebas valen)
// va por la terminal de la persona (`Panel.activar_reglas`).
const tituloReglas = h('h2', { id: 'titulo-reglas', clase: 'border-b border-niebla/15 px-5 py-3.5 font-titulo text-2xl leading-tight wrap-anywhere' });
const cuerpoReglas = h('div', { clase: 'min-h-0 flex-1 overflow-y-auto px-5 py-4 text-sm' });
const pieReglas = h('div', { clase: 'border-t border-niebla/15 px-5 py-3 text-sm' }); // aparte, para tener «Cerrar» y los avisos siempre a la vista
const ventanaReglas = h('dialog', {
  clase: 'm-auto max-h-none w-[min(64rem,calc(100vw-2rem))] overflow-hidden rounded-2xl border border-niebla/20 bg-panel/95 p-0 text-tinta shadow-2xl backdrop:bg-abismo/75 backdrop:backdrop-blur-sm',
  'aria-labelledby': 'titulo-reglas',
}, h('div', { clase: 'flex max-h-[calc(100dvh-3rem)] flex-col' }, tituloReglas, cuerpoReglas, pieReglas));
document.body.append(ventanaReglas);

async function abrirReglas(boton, nombre) {
  boton.disabled = true;
  try {
    const datos = await api(`/api/reglas?nombre=${encodeURIComponent(nombre)}`);
    if (estado.elegido !== nombre) return; // mientras contestaba se ha pasado a otro
    pintarReglas(datos);
    ventanaReglas.showModal();
    ventanaReglas.querySelector('[data-foco="cerrar-reglas"]').focus();
  } catch (error) {
    fallo(error);
  } finally {
    boton.disabled = false;
  }
}

function filaDeControl(control) {
  const [marca, color, dicho] = control.puesto ? ['✓', 'text-verde', t('Puesto')]
    : control.puesto === false ? ['✗', 'text-coral', t('Sin poner')] : ['–', 'text-tinta-3', t('No se exige')];
  return h('li', { clase: 'grid grid-cols-[1rem_minmax(0,1fr)] gap-1.5' },
    h('span', { clase: `font-bold ${color}`, role: 'img', 'aria-label': dicho }, marca),
    h('div', { clase: 'wrap-anywhere' }, h('span', { clase: 'font-semibold' }, control.nombre),
      control.detalle && h('p', { clase: 'text-xs leading-snug text-tinta-2' }, control.detalle)));
}

function pintarReglas(datos, motivo) {
  const abiertas = new Set([...cuerpoReglas.querySelectorAll('details[open]')].map((nodo) => nodo.dataset.regla));
  const mismo = cuerpoReglas.dataset.proyecto === datos.proyecto && ventanaReglas.open;
  const altura = mismo ? cuerpoReglas.scrollTop : 0;
  cuerpoReglas.dataset.proyecto = datos.proyecto;
  tituloReglas.textContent = t('Reglas de «{proyecto}»', { proyecto: datos.proyecto });
  const activar = datos.falta && h('button', { clase: `${BOTON} disabled:cursor-wait disabled:opacity-50`, type: 'button', 'data-foco': 'activar-reglas' },
    icono(ESCUDO, 13), datos.activas ? t('Poner lo que falta') : t('Activar'));
  if (activar) activar.addEventListener('click', () => activarReglas(datos.proyecto, activar));
  const puestas = datos.reglas.filter((regla) => regla.puesta).length;
  cuerpoReglas.replaceChildren(...[
    h('p', { clase: 'text-tinta-2' }, t('Hacen cumplir las reglas de tus skills: rechazan la orden, el fichero o el commit que las incumple.')),
    h('h3', { clase: 'mt-5 font-titulo text-lg' }, t('Controles')),
    h('ul', { clase: 'mt-2 grid gap-x-6 gap-y-2.5 sm:grid-cols-2', 'data-lista': 'controles' }, datos.controles.map(filaDeControl)),
    h('div', { clase: 'mt-6 flex flex-wrap items-baseline gap-x-3' },
      h('h3', { clase: 'font-titulo text-lg' }, t('Reglas')),
      !datos.rota && h('span', { clase: 'text-xs text-tinta-3', 'data-foco': 'cuantas-reglas' }, t('{puestas} de {total} encendidas', { puestas, total: datos.reglas.length }))),
    !datos.rota && !datos.activas && h('p', { clase: 'mt-1 text-xs text-oro' }, t('No se aplican hasta que actives los controles.')),
    datos.rota && h('p', { clase: 'mt-2 wrap-anywhere text-coral' }, t('Hay una regla mal escrita, y hasta que se arregle los controles lo rechazan todo: {error}', { error: datos.rota })),
    h('ul', { clase: 'mt-2.5 grid gap-2', 'data-lista': 'reglas' }, datos.reglas.map((regla) => filaDeRegla(regla, datos.proyecto, mismo && abiertas.has(regla.id)))),
    h('p', { clase: 'mt-4 text-xs leading-relaxed text-tinta-3' },
      t('Además, siempre: el agente no puede saltarse los ganchos de git, ni activar, apagar o permitir reglas, y para cambiar los ficheros de estos controles hace falta tu permiso.')),
    h('p', { clase: 'mt-2 text-xs leading-relaxed text-tinta-3' },
      enTrozos('Quitar los controles, apagar una regla, dar una excepción o decir qué pruebas valen se hace solo desde tu terminal, para que un agente no pueda pedirlo aquí. Para quitar los controles: {orden}', { orden: h('code', { clase: 'text-tinta-2 select-all' }, datos.desactivar) })),
  ].filter(Boolean));
  pieReglas.replaceChildren(...[
    datos.hecho && h('div', { clase: 'mb-3 rounded-lg border border-verde/50 bg-verde/8 px-3 py-2.5', role: 'status' }, datos.hecho.map((frase) => h('p', {}, frase))),
    motivo && h('p', { clase: 'mb-3 wrap-anywhere text-coral', role: 'alert' }, motivo),
    h('div', { clase: 'flex justify-end gap-2' },
      h('button', { clase: BOTON, type: 'button', 'data-foco': 'cerrar-reglas', on: { click: () => ventanaReglas.close() } }, t('Cerrar')), activar),
  ].filter(Boolean));
  cuerpoReglas.scrollTop = altura;
}

function filaDeRegla(regla, proyecto, abierta) {
  const clase = { lectura: t('Lectura'), orden: t('Orden'), contenido: t('Contenido') }[regla.tipo];
  const dato = (nombre, ...valor) => h('div', { clase: 'grid gap-x-3 sm:grid-cols-[8.5rem_minmax(0,1fr)]' }, h('dt', { clase: 'text-tinta-3' }, nombre), h('dd', { clase: 'min-w-0 wrap-anywhere' }, ...valor));
  const codigos = (lista) => lista.map((texto) => h('code', { clase: 'mb-1 block w-fit max-w-full rounded bg-abismo/60 px-1.5 py-0.5 text-xs whitespace-pre-wrap text-tinta-2' }, texto));
  const detalle = h('details', { clase: 'group min-w-0 flex-1', 'data-regla': regla.id },
    h('summary', { clase: 'grid cursor-pointer list-none grid-cols-[1rem_minmax(0,1fr)] gap-1.5 rounded [&::-webkit-details-marker]:hidden' },
      h('span', { clase: 'mt-0.5 grid size-4 place-items-center self-start text-lg leading-none text-tinta-2 transition-transform group-open:rotate-90', 'aria-hidden': 'true' }, '›'),
      h('span', { clase: 'min-w-0' },
        h('span', { clase: 'flex flex-wrap items-center gap-x-2 gap-y-1' },
          h('span', { clase: `font-semibold wrap-anywhere ${regla.puesta ? '' : 'text-tinta-3'}` }, regla.id), h('span', { clase: CHIP }, clase),
          h('span', { clase: `text-xs font-semibold ${regla.puesta ? 'text-verde' : 'text-tinta-3'}` }, regla.puesta ? t('Encendida') : t('Apagada'))),
        h('span', { clase: 'mt-0.5 block text-xs leading-snug wrap-anywhere text-tinta-2' }, regla.motivo))),
    h('dl', { clase: 'mt-3 ml-[1.375rem] grid gap-2 border-t border-niebla/12 pt-3' }, ...[
      dato(t('Cuándo salta'), regla.cuando),
      dato(t('Quién lo mira'), regla.quien),
      regla.ficheros.length > 0 && dato(t('Ficheros'), ...codigos([regla.ficheros.join('  ')])),
      regla.patron && dato(t('Patrón'), ...codigos([regla.patron])),
      regla.salta.length > 0 && dato(t('Ejemplos que casan'), ...codigos(regla.salta)),
      regla.no_salta.length > 0 && dato(t('Ejemplos que no'), ...codigos(regla.no_salta)),
      dato(t('Skill'), regla.skill),
      regla.puesta && dato(t('Para apagarla'), t('Solo en este proyecto y desde tu terminal:'), ' ', h('code', { clase: 'text-xs text-tinta-2 select-all' }, regla.apagar)),
    ].filter(Boolean)));
  detalle.open = abierta;
  const encender = !regla.puesta && h('button', { clase: `${BOTON} shrink-0 self-start disabled:cursor-wait disabled:opacity-50`, type: 'button', 'data-foco': 'encender-regla', 'aria-label': t('Encender {regla}', { regla: regla.id }) }, t('Encender'));
  if (encender) encender.addEventListener('click', () => encenderRegla(proyecto, regla.id, encender));
  return h('li', { clase: `${TARJETA} flex items-start gap-3` }, ...[detalle, encender].filter(Boolean));
}

async function encenderRegla(nombre, regla, boton) {
  boton.disabled = true;
  let datos, motivo;
  try {
    try {
      datos = await api('/api/regla', { proyecto: nombre, regla });
    } catch (error) {
      if (error instanceof SinLlave) throw error;
      motivo = error.message;
      datos = await api(`/api/reglas?nombre=${encodeURIComponent(nombre)}`);
    }
  } catch (error) {
    ventanaReglas.close();
    fallo(error);
    return;
  }
  if (!ventanaReglas.open || estado.elegido !== nombre) return; // se cerró mientras contestaba
  pintarReglas(datos, motivo);
  const suya = [...cuerpoReglas.querySelectorAll('details')].find((nodo) => nodo.dataset.regla === regla);
  suya?.querySelector('summary').focus({ preventScroll: true }); // el botón pulsado ya no está
}

async function activarReglas(nombre, boton) {
  boton.disabled = true;
  let datos, motivo;
  try {
    try {
      datos = await api('/api/reglas', { proyecto: nombre });
    } catch (error) {
      if (error instanceof SinLlave) throw error;
      motivo = error.message;
      datos = await api(`/api/reglas?nombre=${encodeURIComponent(nombre)}`); // al fallar se deshace: ya no es lo de antes
    }
  } catch (error) {
    ventanaReglas.close();
    fallo(error);
    return;
  }
  if (!ventanaReglas.open || estado.elegido !== nombre) return; // se cerró mientras contestaba
  pintarReglas(datos, motivo);
  ventanaReglas.querySelector('[data-foco="cerrar-reglas"]').focus();
}

async function archivarHechas() {
  try {
    const datos = await api('/api/archivar', { proyecto: estado.elegido });
    estado.detalle.archivadas = datos.archivadas;
    await repintarTareas(datos.tareas);
    // El botón pulsado ya no está: el foco pasa al que enseña dónde han ido.
    (estado.modo === 'sesion' ? tareasDeSesion : lateral).querySelector('[data-foco="archivadas"]')?.focus();
    avisar(datos.movidas === 1 ? t('Tarea archivada en Tareas-hechas.md.') : t('{movidas} tareas archivadas en Tareas-hechas.md.', { movidas: datos.movidas }));
  } catch (error) {
    fallo(error);
  }
}

// ---------- Buscador y teclado ----------

// Busca en las tareas y las sesiones del proyecto que se ve. En la cabina filtra la lista de
// sesiones y enseña las tareas encontradas; en el modo sesión, la columna pasa a las tareas.
buscar.addEventListener('input', () => {
  estado.busqueda = plano(buscar.value.trim());
  if (modoSesion) modoSesion.buscar(Boolean(estado.busqueda));
  if (!estado.detalle || !cabina.isConnected) return;
  pintarSesiones();
  if (estado.detalle.tiene_ficha) pintarLateral();
  pintarTareasDeSesion();
});

function limpiarBusqueda() {
  if (!buscar.value && !estado.busqueda) return;
  buscar.value = '';
  buscar.dispatchEvent(new Event('input'));
}

document.addEventListener('keydown', (suceso) => {
  const escribiendo = /^(INPUT|TEXTAREA|SELECT)$/.test(suceso.target.tagName);
  if (suceso.key === '/' && !escribiendo && !suceso.ctrlKey && !suceso.metaKey && !suceso.altKey) {
    suceso.preventDefault();
    buscar.focus();
    buscar.select();
  } else if (suceso.key === 'Escape' && suceso.target === buscar) {
    // Escape quita la búsqueda y, en el modo sesión, devuelve el teclado a la terminal.
    limpiarBusqueda();
    if (estado.modo === 'sesion') modoSesion.enfocar();
  }
});

botonActualizar.addEventListener('click', () => cargar().catch(fallo));

const elegirIdioma = document.getElementById('idioma');
elegirIdioma.append(...Object.entries(IDIOMAS).map(([codigo, nombre]) => h('option', { value: codigo, lang: codigo }, nombre)));
elegirIdioma.value = IDIOMA;
elegirIdioma.addEventListener('change', async () => {
  try {
    await api('/api/idioma', { idioma: elegirIdioma.value });
    location.reload();
  } catch (error) {
    elegirIdioma.value = IDIOMA;
    fallo(error);
  }
});

// ---------- Arranque ----------

estado.llave = leerLlave();
estado.elegido = guardado('managents-proyecto');
estado.pestana = ['tareas', 'bitacora', 'ficha'].includes(guardado('managents-pestana')) ? guardado('managents-pestana') : 'tareas';
if (!estado.llave) fallo(new SinLlave());
else {
  const modoRecordado = guardado('managents-modo');
  modoSesion = crearModoSesion({
    llave: estado.llave, api, avisar, fallo, guardado, clases: { PANEL }, escena, planetaDe,
    alCambiar: alCambiarTerminales,
    alQuedarVacio: () => { if (estado.modo === 'sesion') cambiarModo('cabina'); },
    alPerderLlave: () => fallo(new SinLlave()),
    alVolver: () => cambiarModo('cabina'),
    nueva: (boton) => abrirDentro(boton, '/api/sesion'),
    tareas: { nodo: tareasDeSesion },
    alVerTareas: () => cargar().catch(fallo),
    alDejarDeBuscar: limpiarBusqueda,
    // El proyecto elegido sigue a la sesión que se ve: sus tareas, su «+» y, al volver, su cabina.
    // La franja de cuota, a la herramienta de esa sesión: se pinta con lo que hay y se pide otra vez.
    alCambiarDeSesion: (datos) => {
      estado.sesionVista = datos;
      pintarCuota();
      cargarCuota().catch(() => {});
      if (datos && datos.proyecto !== estado.elegido) elegir(datos.proyecto);
    },
    // Tras una respuesta la cuota ha cambiado. La línea de estado de Claude Code la apunta al pintarse,
    // unos 0,3 s después del final del turno (medido con la 2.1.354): se pide ahora y otra vez a los 4 s.
    alAcabarTurno: () => {
      cargarCuota().catch(() => {});
      setTimeout(() => cargarCuota().catch(() => {}), 4000);
    },
  });
  accesoSesiones.addEventListener('click', () => cambiarModo('sesion'));

  // Si la página se recargó en modo sesión y sigue habiendo terminales, se vuelve a él.
  const primera = cargar();
  primera.catch(fallo);
  Promise.all([primera, modoSesion.listo]).then(() => {
    if (modoRecordado === 'sesion' && modoSesion.abiertas().length && cabina.isConnected) cambiarModo('sesion');
  }, () => {});

  document.addEventListener('visibilitychange', () => {
    if (!document.hidden && estado.modo === 'cabina') cargar().catch(fallo);
  });
}
