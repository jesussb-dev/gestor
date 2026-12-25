// Modo sesión: las terminales que el panel tiene abiertas, cada una en su pestaña, y a su lado
// una columna con dos caras: «En vivo» de la sesión que se ve (vivo.js; la órbita la pinta
// escena.js) y las tareas de su proyecto (las pinta app.js). Con una búsqueda se ven las tareas.
// Lee el flujo del servidor (una línea JSON por suceso) y pinta lo que llega. Hacia el servidor
// solo van el identificador de la terminal y la acción; las teclas son la única excepción a
// «el navegador no envía órdenes», y solo llegan a una terminal que el propio panel abrió.

import { h, icono } from './md.js';
import { t, enTrozos } from './idioma.js';
import { colorDeProyecto } from './escena.js';
import { crearTerminal } from './terminal.js';
import { crearColumnaVivo } from './vivo.js';

const TROZO = 8192; // caracteres de teclas por envío: un pegado largo sale en varios, en orden
const REINTENTOS = [1000, 2000, 5000]; // ms entre intentos de recuperar el flujo
const CONFIRMAR = 4000; // ms que dura el «¿Cerrar?» de una sesión viva
const REFRESCO = 5000; // ms entre repintados de «En vivo», para que «hace 20 s» no se quede viejo

const ATRAS = ['M19 12H5', 'M11 6l-6 6 6 6'];
const MAS = ['M12 5v14', 'M5 12h14'];
const ASPA = ['M6 6l12 12', 'M18 6L6 18'];
const ENSANCHAR = ['M14 4h6v6', 'M20 4l-7 7', 'M10 20H4v-6', 'M4 20l7-7'];
const ESTRECHAR = ['M20 10h-6V4', 'M14 10l6-6', 'M4 14h6v6', 'M10 14l-6 6'];
const HECHO = ['M9 11l3 3 8-8', 'M20 12v6a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h9'];

const PESTANA = 'inline-flex shrink-0 items-center rounded-full border border-transparent text-tinta-2 transition-colors hover:bg-niebla/8 hover:text-tinta data-[activa=true]:border-oro/55 data-[activa=true]:bg-oro/12 data-[activa=true]:text-tinta data-[viva=false]:opacity-60';
const ELEGIR = 'inline-flex max-w-40 sm:max-w-60 items-center gap-2 rounded-l-full py-1 pr-1 pl-3 font-semibold whitespace-nowrap';
const CIERRE = 'mr-1 grid h-6 min-w-6 place-items-center rounded-full px-1 text-tinta-3 transition-colors hover:bg-niebla/15 hover:text-tinta';
const CIERRE_SEGURO = 'mr-1 grid h-6 place-items-center rounded-full bg-coral/20 px-2 text-xs font-bold text-coral transition-colors hover:bg-coral/30';
// «Cabina» y «+» se quedan a los lados cuando la barra se desplaza: por eso su fondo es opaco.
const VOLVER = 'sticky left-0 z-10 inline-flex shrink-0 items-center gap-1.5 rounded-full border border-niebla/30 bg-abismo py-1 pr-3 pl-2 text-sm font-semibold text-tinta transition-colors hover:border-oro hover:text-oro';
const OTRA = 'sticky right-0 z-10 grid size-7 shrink-0 place-items-center self-center rounded-full border border-dashed border-niebla/30 bg-abismo text-tinta-2 transition-colors hover:border-oro hover:text-oro';
const LUZ_VIVA = 'size-2 shrink-0 rounded-full bg-verde shadow-[0_0_9px_rgba(92,200,184,0.95)]';
const LUZ_APAGADA = 'size-2 shrink-0 rounded-full bg-tinta-3';
const LUZ_CAIDA = 'size-2 shrink-0 rounded-full bg-coral shadow-[0_0_9px_rgba(255,107,74,0.95)]';
const DE_CABECERA = 'grid size-7 shrink-0 place-items-center rounded-lg text-tinta-3 transition-colors hover:bg-niebla/12 hover:text-tinta';
const CIERRE_DE_CABECERA = 'grid h-7 shrink-0 place-items-center rounded-lg bg-coral/20 px-2 text-xs font-bold text-coral transition-colors hover:bg-coral/30';
const CARA = '-mb-px flex items-center gap-2 border-b-2 border-transparent px-3 pt-2 pb-2 text-sm font-semibold text-tinta-3 transition-colors hover:text-tinta aria-selected:border-oro aria-selected:text-tinta';
const LUZ_DE_CARA = 'size-1.5 shrink-0 rounded-full bg-tinta-3';
const LUZ_DE_CARA_VIVA = 'size-1.5 shrink-0 animate-pulse rounded-full bg-verde shadow-[0_0_9px_rgba(92,200,184,0.95)]';

function bytesDe(base64) {
  const binario = atob(base64);
  const bytes = new Uint8Array(binario.length);
  for (let i = 0; i < binario.length; i += 1) bytes[i] = binario.charCodeAt(i);
  return bytes;
}

const esperar = (ms) => new Promise((resolver) => { setTimeout(resolver, ms); });

// llave: la de este arranque · api, avisar, fallo, guardado: los de app.js · clases: { PANEL }
// alCambiar(): tras cada alta, fin o baja · alQuedarVacio(): al quitarse la última
// alPerderLlave(): el flujo responde 403 · alVolver(): «← Cabina» · nueva(boton): «+»
// escena: la escena 3D (o null sin WebGL), que en este modo enseña la órbita de la sesión
// planetaDe(sesion): el planeta de una sesión de la lista; nada, si aún no está en ella
// tareas: { nodo }, la cara de las tareas, que pinta app.js · alVerTareas(): se va a ver (o la
// sesión acaba un turno con ella a la vista): toca leerlas otra vez · alDejarDeBuscar(): se ha
// pulsado una pestaña de la columna con una búsqueda puesta · alCambiarDeSesion(datos): la
// sesión que se ve es otra, o de otro proyecto · alAcabarTurno(): una sesión acaba un turno (lo
// gastado ha cambiado)
export function crearModoSesion({
  llave, api, avisar, fallo, guardado, clases, escena, planetaDe, alCambiar, alQuedarVacio, alPerderLlave, alVolver, nueva,
  tareas, alVerTareas, alDejarDeBuscar, alCambiarDeSesion, alAcabarTurno,
}) {
  const terminales = new Map(); // id → entrada, en el orden en que se abrieron
  let activa = guardado('managents-terminal') || null;
  let ancha = guardado('managents-ancha') === '1'; // la terminal a todo lo ancho, sin la columna
  let cara = guardado('managents-columna') === 'tareas' ? 'tareas' : 'vivo'; // lo que enseña la columna
  let buscando = false; // hay una búsqueda: la columna enseña las tareas aunque no toque o esté quitada
  let avisada = null; // la sesión y el proyecto de los que ya se avisó a app.js
  let esperada = null; // la que se ha pedido mostrar y cuya alta aún no ha llegado
  let dentro = false; // el modo sesión está a la vista
  let conectado = false;
  let foto = null; // identificadores de la foto que está llegando, hasta su `al_dia`
  let alDia;
  const listo = new Promise((resolver) => { alDia = resolver; });

  // ---------- Lo que se ve ----------

  const pestanas = document.getElementById('sesiones-abiertas');
  const luz = h('span', { clase: LUZ_VIVA });
  const titulo = h('h2', { clase: 'min-w-0 truncate font-bold' });
  const astro = h('span', { clase: 'size-1.5 rounded-full shadow-[0_0_8px_currentColor]' });
  const deProyecto = h('span');
  const detalle = h('span', { clase: 'min-w-0 truncate text-sm text-tinta-3' }); // modelo y rama
  const botonAncho = h('button', { clase: DE_CABECERA, type: 'button', on: { click: () => ensanchar(!ancha) } });
  const botonCierre = h('button', {
    clase: DE_CABECERA, type: 'button',
    on: { click: () => { const actual = terminales.get(activa); if (actual) pedirCierre(actual); } },
  });
  const columna = crearColumnaVivo({ con3d: Boolean(escena) });
  const luzDeVivo = h('span', { clase: LUZ_DE_CARA });
  const cuentaDeTareas = h('span', { clase: 'rounded-full bg-niebla/15 px-1.5 text-xs tabular-nums text-tinta-2', hidden: true });
  const caraVivo = h('button', { clase: CARA, type: 'button', role: 'tab', on: { click: () => elegirCara('vivo') } }, luzDeVivo, t('En vivo'));
  const caraTareas = h('button', { clase: CARA, type: 'button', role: 'tab', on: { click: () => elegirCara('tareas') } },
    icono(HECHO, 14), t('Tareas'), cuentaDeTareas);
  const lateral = h('aside', {
    clase: 'flex min-h-0 min-w-0 flex-col overflow-hidden rounded-2xl border border-niebla/15',
    'aria-label': t('En vivo y tareas del proyecto'),
  },
    h('div', { clase: 'flex flex-none gap-1 border-b border-niebla/15 bg-panel/75 px-2 backdrop-blur-xl backdrop-saturate-150', role: 'tablist' }, caraVivo, caraTareas),
    columna.nodo, tareas.nodo);
  const hueco = h('div', { clase: 'relative min-h-0 flex-1 bg-abismo' });
  const vacio = h('p', { clase: 'absolute inset-0 grid place-items-center text-tinta-3' }, t('Abriendo la sesión…'));
  const pie = h('p', { clase: 'flex-none border-t border-niebla/15 px-5 py-2 text-sm text-tinta-2', role: 'status', hidden: true });
  hueco.append(vacio);
  const panel = h('section', {
    clase: `${clases.PANEL} h-[calc(100dvh-6.5rem)] overflow-hidden cabina:h-auto`,
    'aria-label': t('Sesión'),
  },
    h('header', { clase: 'flex flex-none items-center gap-3 border-b border-niebla/15 py-2 pr-2.5 pl-5' },
      luz, titulo,
      h('span', { clase: 'inline-flex shrink-0 items-center gap-1.5 rounded-full border border-niebla/20 bg-niebla/5 px-2.5 py-0.5 text-xs text-tinta-2' }, astro, deProyecto),
      detalle,
      h('span', { clase: 'ml-auto hidden shrink-0 text-xs text-tinta-3 2xl:block' },
        enTrozos('{teclas} copia la selección', { teclas: h('kbd', { clase: 'rounded-md border border-niebla/30 px-1.5 font-mono' }, t('Ctrl+Mayús+C')) })),
      h('span', { clase: 'ml-auto flex shrink-0 items-center gap-0.5 2xl:ml-2' }, botonAncho, botonCierre)),
    hueco, pie);
  // La terminal y, a su lado (debajo en pantallas estrechas), la columna.
  const vista = h('div', {
    clase: 'grid min-h-0 min-w-0 grid-cols-1 gap-4 p-4 cabina:grid-rows-[minmax(0,1fr)] cabina:px-5 cabina:pb-5 cabina:data-[ancha=false]:grid-cols-[minmax(0,1fr)_clamp(21rem,27%,34rem)]',
    hidden: true,
  }, panel, lateral);

  function pintarCierre() {
    const actual = terminales.get(activa);
    const confirmando = Boolean(actual && actual.confirmando);
    botonCierre.hidden = !actual;
    botonCierre.className = confirmando ? CIERRE_DE_CABECERA : DE_CABECERA;
    botonCierre.replaceChildren(confirmando ? t('¿Cerrar?') : icono(ASPA, 15));
    const rotulo = confirmando ? t('Confirmar el cierre de la sesión') : t('Cerrar la sesión');
    botonCierre.title = rotulo;
    botonCierre.setAttribute('aria-label', rotulo);
  }

  // Con `/clear` la sesión es otra pero el planeta sigue: hasta que la nueva sale en la lista, vale el de antes.
  function planetaSuyo(entrada) {
    const { sesion } = entrada.datos;
    if (sesion) entrada.planeta = planetaDe(sesion) || planetaDe(entrada.planeta) || entrada.planeta || sesion;
    return entrada.planeta;
  }

  // «En vivo» de la sesión que se ve: la columna, el modelo y la rama de la cabecera, y la órbita.
  function pintarVivo() {
    const actual = terminales.get(activa);
    const vivo = actual ? actual.vivo : null;
    columna.pintar(vivo);
    luzDeVivo.className = vivo && vivo.trabajando && actual.datos.viva ? LUZ_DE_CARA_VIVA : LUZ_DE_CARA;
    detalle.textContent = [vivo && vivo.modelo, vivo && vivo.rama && t('rama {rama}', { rama: vivo.rama })].filter(Boolean).join(' · ');
    if (!escena) return;
    if (!dentro) escena.orbitar(null);
    else if (actual) {
      escena.orbitar({ ancla: columna.ancla, capa: columna.capa }, {
        id: planetaSuyo(actual) || actual.id,
        contexto: vivo ? vivo.contexto : null,
        aviso: vivo ? vivo.aviso : 150000,
        archivos: vivo ? vivo.archivos.lista : [],
        skills: vivo && vivo.skills ? vivo.skills.usadas : [],
      });
    }
  }

  // Qué cara enseña la columna y si está a la vista. Con una búsqueda manda la búsqueda: se ven
  // las tareas (y lo encontrado), aunque la columna esté quitada o en «En vivo».
  function pintarColumna() {
    const aLaVista = buscando ? 'tareas' : cara;
    caraVivo.setAttribute('aria-selected', aLaVista === 'vivo' ? 'true' : 'false');
    caraTareas.setAttribute('aria-selected', aLaVista === 'tareas' ? 'true' : 'false');
    columna.nodo.hidden = aLaVista !== 'vivo';
    tareas.nodo.hidden = aLaVista !== 'tareas';
    lateral.hidden = ancha && !buscando;
    vista.dataset.ancha = lateral.hidden ? 'true' : 'false';
  }

  const viendoTareas = () => dentro && !lateral.hidden && !tareas.nodo.hidden;

  // Pulsar una pestaña de la columna acaba la búsqueda, si la hay.
  function elegirCara(id) {
    cara = id;
    guardado('managents-columna', id);
    if (buscando) alDejarDeBuscar();
    pintarColumna();
    if (viendoTareas()) alVerTareas();
  }

  function ensanchar(si) {
    ancha = si;
    guardado('managents-ancha', si ? '1' : '0');
    pintarColumna();
    const rotulo = si ? t('Mostrar la columna') : t('Terminal a todo lo ancho');
    botonAncho.replaceChildren(icono(si ? ESTRECHAR : ENSANCHAR, 15));
    botonAncho.title = rotulo;
    botonAncho.setAttribute('aria-label', rotulo);
    botonAncho.setAttribute('aria-pressed', si ? 'true' : 'false');
    const actual = terminales.get(activa);
    if (dentro && actual) actual.terminal.enfocar();
  }

  // Con muchas pestañas la barra se desplaza: la activa se lleva a la vista al cambiar de una a otra y
  // cuando la barra aparece o cambia de ancho, no en cada pintado (desharía el desplazamiento a mano).
  let aLaVistaEn = null;
  function traerLaActiva() {
    const ficha = pestanas.querySelector('[data-activa="true"]');
    if (ficha) ficha.scrollIntoView({ block: 'nearest', inline: 'nearest' });
  }
  new ResizeObserver(traerLaActiva).observe(pestanas);

  function pintarPestanas() {
    const conFoco = document.activeElement && document.activeElement.dataset ? document.activeElement.dataset.foco : null;
    const volver = h('button', { clase: VOLVER, type: 'button', 'data-foco': 'volver', on: { click: () => alVolver() } },
      icono(ATRAS, 14), t('Cabina'));
    const otra = h('button', {
      clase: OTRA, type: 'button', 'data-foco': 'otra',
      'aria-label': t('Otra sesión del proyecto elegido'), title: t('Otra sesión del proyecto elegido'),
    }, icono(MAS, 14));
    otra.addEventListener('click', () => nueva(otra));

    const fichas = [...terminales.values()].map((entrada) => {
      const { datos } = entrada;
      const punto = h('span', { clase: 'size-2 shrink-0 rounded-full shadow-[0_0_8px_currentColor]' });
      punto.style.backgroundColor = colorDeProyecto(datos.proyecto);
      punto.style.color = colorDeProyecto(datos.proyecto);
      return h('div', {
        clase: PESTANA, 'data-activa': entrada.id === activa ? 'true' : 'false', 'data-viva': datos.viva ? 'true' : 'false',
        title: datos.viva ? `${datos.titulo} · ${datos.proyecto}` : `${datos.titulo} · ${datos.proyecto} (${t('terminada')})`,
      },
        h('button', {
          clase: ELEGIR, type: 'button', 'data-foco': `elegir-${entrada.id}`,
          'aria-current': entrada.id === activa ? 'true' : null,
          on: { click: () => { mostrar(entrada.id); } },
        }, punto, h('span', { clase: 'truncate' }, datos.titulo)),
        h('button', {
          clase: entrada.confirmando ? CIERRE_SEGURO : CIERRE, type: 'button', 'data-foco': `cerrar-${entrada.id}`,
          'aria-label': entrada.confirmando ? t('Confirmar el cierre de {titulo}', { titulo: datos.titulo }) : t('Cerrar {titulo}', { titulo: datos.titulo }),
          on: { click: () => pedirCierre(entrada) },
        }, entrada.confirmando ? t('¿Cerrar?') : icono(ASPA, 12)));
    });

    pestanas.replaceChildren(volver, ...fichas, otra);
    if (activa !== aLaVistaEn && terminales.has(activa)) {
      aLaVistaEn = activa;
      traerLaActiva();
    }
    if (conFoco) {
      const mismo = [...pestanas.querySelectorAll('[data-foco]')].find((nodo) => nodo.dataset.foco === conFoco);
      if (mismo) mismo.focus();
    }
    pintarCierre();
  }

  function pintar() {
    pintarPestanas();
    pintarVivo();
    const actual = terminales.get(activa);
    for (const entrada of terminales.values()) {
      const visible = entrada === actual;
      entrada.terminal.nodo.hidden = !visible;
      if (visible && dentro) entrada.terminal.mostrar();
      else entrada.terminal.ocultar();
    }
    vacio.hidden = Boolean(actual);
    // La sesión que se ve es otra (o de otro proyecto): que app.js ponga al día lo suyo.
    const clave = actual ? `${actual.id}/${actual.datos.proyecto}` : '';
    if (dentro && clave !== avisada) {
      avisada = clave;
      alCambiarDeSesion(actual ? actual.datos : null);
    }
    if (!actual) {
      luz.className = LUZ_APAGADA;
      titulo.textContent = t('Sesión');
      astro.parentElement.hidden = true;
      pie.hidden = true;
      return;
    }
    const { datos } = actual;
    titulo.textContent = datos.titulo;
    astro.parentElement.hidden = false;
    astro.style.backgroundColor = colorDeProyecto(datos.proyecto);
    astro.style.color = colorDeProyecto(datos.proyecto);
    deProyecto.textContent = datos.proyecto;
    if (!datos.viva) {
      luz.className = LUZ_APAGADA;
      let motivo = '';
      if (datos.codigo != null) motivo = ` (${datos.codigo < 0 ? t('señal {n}', { n: -datos.codigo }) : t('código {n}', { n: datos.codigo })})`;
      pie.textContent = t('La sesión terminó{motivo}. Cierra la pestaña cuando quieras.', { motivo });
      pie.hidden = false;
    } else if (!conectado) {
      luz.className = LUZ_CAIDA;
      pie.textContent = t('Se ha perdido la conexión con ManAgents. Reintentando…');
      pie.hidden = false;
    } else {
      luz.className = LUZ_VIVA;
      pie.hidden = true;
    }
  }

  // ---------- Altas y bajas ----------

  function crear(datos) {
    const entrada = { id: datos.id, datos, vivo: null, cola: [], enviando: false, tamano: null, midiendo: false, confirmando: null, terminal: null, planeta: null };
    entrada.terminal = crearTerminal({
      filas: datos.filas,
      columnas: datos.columnas,
      alTeclear: (texto) => teclear(entrada, texto),
      alCambiarTamano: (filas, columnas) => redimensionar(entrada, filas, columnas),
    });
    entrada.terminal.nodo.classList.add('absolute', 'inset-0');
    entrada.terminal.nodo.hidden = true;
    hueco.append(entrada.terminal.nodo);
    terminales.set(datos.id, entrada);
    planetaSuyo(entrada);
    return entrada;
  }

  // Si la activa ya no está (y no es una que está por llegar), pasa a serlo su vecina.
  function elegirSiFalta(vecina = null) {
    if (terminales.has(activa) || (activa && activa === esperada)) return;
    const ids = [...terminales.keys()];
    activa = vecina && terminales.has(vecina) ? vecina : (ids[ids.length - 1] || null);
  }

  function quitar(id) {
    const entrada = terminales.get(id);
    if (!entrada) return;
    const ids = [...terminales.keys()];
    const lugar = ids.indexOf(id);
    clearTimeout(entrada.confirmando);
    entrada.terminal.destruir();
    terminales.delete(id);
    if (id === activa) {
      activa = null;
      elegirSiFalta(ids[lugar + 1] || ids[lugar - 1]);
      if (activa) guardado('managents-terminal', activa);
    }
    pintar();
    if (dentro && activa) terminales.get(activa).terminal.enfocar();
    alCambiar();
    if (!terminales.size && !esperada) alQuedarVacio();
  }

  function terminar(entrada, codigo = null) {
    if (!entrada.datos.viva) return;
    entrada.datos = { ...entrada.datos, viva: false, codigo };
    entrada.cola.length = 0;
    clearTimeout(entrada.confirmando);
    entrada.confirmando = null;
    pintar();
    alCambiar();
  }

  // ---------- Hacia el servidor: teclas, tamaño y cierre ----------

  // Una cola por terminal y un solo envío en vuelo: las teclas llegan en el orden en que se pulsaron.
  function teclear(entrada, texto) {
    if (!entrada.datos.viva || !texto) return;
    entrada.cola.push(texto);
    enviar(entrada);
  }

  async function enviar(entrada) {
    if (entrada.enviando) return;
    entrada.enviando = true;
    try {
      while (entrada.cola.length) {
        let texto = entrada.cola.join('');
        entrada.cola.length = 0;
        if (texto.length > TROZO) {
          let corte = TROZO;
          const ultimo = texto.charCodeAt(corte - 1);
          if (ultimo >= 0xd800 && ultimo <= 0xdbff) corte -= 1; // sin partir un carácter de dos mitades
          entrada.cola.push(texto.slice(corte));
          texto = texto.slice(0, corte);
        }
        await api('/api/terminal', { id: entrada.id, accion: 'teclas', datos: texto });
      }
    } catch (error) {
      entrada.cola.length = 0;
      if (error.estado === 404 || error.estado === 409) {
        terminar(entrada);
        avisar(t('Esa sesión ya terminó: lo último que escribiste no llegó.'), true);
      } else fallo(error);
    } finally {
      entrada.enviando = false;
    }
  }

  // El tamaño que vale es el último: si hay un envío en vuelo, el siguiente lleva el más reciente.
  async function redimensionar(entrada, filas, columnas) {
    entrada.tamano = { filas, columnas };
    if (entrada.midiendo) return;
    entrada.midiendo = true;
    try {
      while (entrada.tamano && entrada.datos.viva) {
        const tamano = entrada.tamano;
        entrada.tamano = null;
        await api('/api/terminal', { id: entrada.id, accion: 'tamano', ...tamano });
      }
    } catch {
      // La terminal ya no está o ese tamaño no vale: no hay nada que avisar.
    } finally {
      entrada.midiendo = false;
    }
  }

  // Cerrar una sesión viva pide dos pulsaciones: la primera cambia el aspa por «¿Cerrar?».
  function pedirCierre(entrada) {
    if (entrada.datos.viva && !entrada.confirmando) {
      entrada.confirmando = setTimeout(() => { entrada.confirmando = null; pintarPestanas(); }, CONFIRMAR);
      pintarPestanas();
      return;
    }
    clearTimeout(entrada.confirmando);
    entrada.confirmando = null;
    api('/api/terminal', { id: entrada.id, accion: 'cerrar' })
      .then(() => quitar(entrada.id))
      .catch((error) => {
        if (error.estado === 404) quitar(entrada.id);
        else { pintarPestanas(); fallo(error); }
      });
  }

  // ---------- Desde el servidor: el flujo ----------

  function atender(suceso) {
    if (suceso.t === 'salida') {
      const entrada = terminales.get(suceso.id);
      if (entrada) entrada.terminal.escribir(bytesDe(suceso.d));
    } else if (suceso.t === 'alta') {
      const conocida = terminales.get(suceso.terminal.id);
      if (conocida) {
        // Viene una foto nueva de una terminal que ya se estaba pintando: se empieza de cero.
        conocida.datos = suceso.terminal;
        conocida.terminal.reiniciar(suceso.terminal.filas, suceso.terminal.columnas);
      } else crear(suceso.terminal);
      if (suceso.terminal.id === esperada) esperada = null;
      // Mientras llega la foto no se elige nada: la pestaña recordada puede venir más abajo.
      if (foto) foto.add(suceso.terminal.id);
      else elegirSiFalta();
      pintar();
      alCambiar();
    } else if (suceso.t === 'vivo') {
      const entrada = terminales.get(suceso.id);
      if (!entrada) return;
      const acabaElTurno = Boolean(entrada.vivo && entrada.vivo.trabajando) && !suceso.vivo.trabajando;
      entrada.vivo = suceso.vivo;
      // Tras un `/clear` la sesión de Claude Code es otra: la terminal pasa a ser la de esa.
      const sesion = suceso.vivo.sesion;
      const otra = Boolean(sesion) && sesion !== entrada.datos.sesion;
      if (otra) {
        planetaSuyo(entrada);
        entrada.datos = { ...entrada.datos, sesion };
      }
      if (suceso.id === activa) pintarVivo();
      if (otra) alCambiar();
      // Al acabar un turno la sesión puede haber tocado las tareas: si se están viendo, se releen.
      if (acabaElTurno && suceso.id === activa && viendoTareas()) alVerTareas();
      if (acabaElTurno) alAcabarTurno();
    } else if (suceso.t === 'fin') {
      const entrada = terminales.get(suceso.id);
      if (entrada) terminar(entrada, suceso.codigo);
    } else if (suceso.t === 'baja') {
      quitar(suceso.id);
    } else if (suceso.t === 'al_dia') {
      const vistas = foto || new Set();
      foto = null;
      for (const id of [...terminales.keys()]) if (!vistas.has(id)) quitar(id);
      elegirSiFalta();
      pintar();
      alDia();
    }
  }

  async function leerFlujo() {
    let fallos = 0;
    for (;;) {
      let respuesta = null;
      try {
        respuesta = await fetch('/api/terminales/flujo', { headers: { 'X-ManAgents-Token': llave }, cache: 'no-store' });
      } catch {
        // ManAgents no responde: se reintenta.
      }
      if (respuesta && respuesta.status === 403) {
        alPerderLlave();
        return;
      }
      if (respuesta && respuesta.ok && respuesta.body) {
        fallos = 0;
        conectado = true;
        foto = new Set();
        pintar();
        try {
          const lector = respuesta.body.getReader();
          const descodificador = new TextDecoder();
          let resto = '';
          for (;;) {
            const { value, done } = await lector.read();
            if (done) break;
            resto += descodificador.decode(value, { stream: true });
            let salto = resto.indexOf('\n');
            while (salto >= 0) {
              const linea = resto.slice(0, salto);
              resto = resto.slice(salto + 1);
              if (linea) atender(JSON.parse(linea));
              salto = resto.indexOf('\n');
            }
          }
        } catch {
          // El flujo se ha cortado a medias: se vuelve a pedir y llega una foto nueva.
        }
        conectado = false;
        pintar();
      }
      await esperar(REINTENTOS[Math.min(fallos, REINTENTOS.length - 1)]);
      fallos += 1;
    }
  }

  // ---------- Lo que usa app.js ----------

  // Vale aunque el alta de esa terminal no haya llegado todavía por el flujo.
  function mostrar(id) {
    activa = id;
    esperada = terminales.has(id) ? null : id;
    guardado('managents-terminal', id);
    pintar();
    if (dentro && terminales.has(id)) terminales.get(id).terminal.enfocar();
  }

  function entrar() {
    dentro = true;
    avisada = null;
    elegirSiFalta();
    pintar();
    if (viendoTareas()) alVerTareas();
    enfocar();
  }

  function enfocar() {
    const actual = terminales.get(activa);
    if (dentro && actual) actual.terminal.enfocar();
  }

  // Con una búsqueda puesta, la columna enseña las tareas; al quitarla, vuelve a lo que enseñaba.
  function buscar(si) {
    if (buscando === si) return;
    buscando = si;
    pintarColumna();
  }

  // Cuántas tareas abiertas tiene el proyecto de la sesión que se ve (null: no tiene ficha).
  function anotarTareas(abiertas) {
    cuentaDeTareas.hidden = abiertas == null;
    cuentaDeTareas.textContent = abiertas == null ? '' : abiertas;
  }

  function salir() {
    dentro = false;
    pintar();
  }

  ensanchar(ancha);
  pintar();
  leerFlujo();
  setInterval(() => { if (dentro && !document.hidden) columna.pintar(terminales.get(activa)?.vivo || null); }, REFRESCO);

  return {
    vista,
    pestanas,
    listo,
    abiertas: () => [...terminales.values()].map((entrada) => entrada.datos),
    // Los planetas que tienen una terminal viva, y la sesión que hay en ella.
    planetasAbiertos: () => new Map([...terminales.values()].filter((entrada) => entrada.datos.viva && entrada.datos.sesion)
      .map((entrada) => [planetaSuyo(entrada), entrada.datos.sesion])),
    mostrar,
    entrar,
    salir,
    enfocar,
    buscar,
    anotarTareas,
  };
}
