// Modo sesión: las terminales que el panel tiene abiertas, cada una en su pestaña, y a su lado
// la columna «En vivo» de la que se está viendo (vivo.js; la órbita la pinta escena.js).
// Lee el flujo del servidor (una línea JSON por suceso) y pinta lo que llega. Hacia el servidor
// solo van el identificador de la terminal y la acción; las teclas son la única excepción a
// «el navegador no envía órdenes», y solo llegan a una terminal que el propio panel abrió.

import { h, icono } from './md.js';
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

const PESTANA = 'inline-flex shrink-0 items-center rounded-full border border-transparent text-tinta-2 transition-colors hover:bg-niebla/8 hover:text-tinta data-[activa=true]:border-oro/55 data-[activa=true]:bg-oro/12 data-[activa=true]:text-tinta data-[viva=false]:opacity-60';
const ELEGIR = 'inline-flex max-w-64 items-center gap-2 rounded-l-full py-1 pr-1 pl-3 font-semibold whitespace-nowrap';
const CIERRE = 'mr-1 grid h-6 min-w-6 place-items-center rounded-full px-1 text-tinta-3 transition-colors hover:bg-niebla/15 hover:text-tinta';
const CIERRE_SEGURO = 'mr-1 grid h-6 place-items-center rounded-full bg-coral/20 px-2 text-xs font-bold text-coral transition-colors hover:bg-coral/30';
const VOLVER = 'inline-flex shrink-0 items-center gap-1.5 rounded-full border border-niebla/30 bg-niebla/8 py-1 pr-3 pl-2 text-sm font-semibold text-tinta transition-colors hover:border-oro hover:text-oro';
const OTRA = 'grid size-7 shrink-0 place-items-center self-center rounded-full border border-dashed border-niebla/30 text-tinta-2 transition-colors hover:border-oro hover:text-oro';
const LUZ_VIVA = 'size-2 shrink-0 rounded-full bg-verde shadow-[0_0_9px_rgba(92,200,184,0.95)]';
const LUZ_APAGADA = 'size-2 shrink-0 rounded-full bg-tinta-3';
const LUZ_CAIDA = 'size-2 shrink-0 rounded-full bg-coral shadow-[0_0_9px_rgba(255,107,74,0.95)]';
const DE_CABECERA = 'grid size-7 shrink-0 place-items-center rounded-lg text-tinta-3 transition-colors hover:bg-niebla/12 hover:text-tinta';
const CIERRE_DE_CABECERA = 'grid h-7 shrink-0 place-items-center rounded-lg bg-coral/20 px-2 text-xs font-bold text-coral transition-colors hover:bg-coral/30';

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
export function crearModoSesion({
  llave, api, avisar, fallo, guardado, clases, escena, alCambiar, alQuedarVacio, alPerderLlave, alVolver, nueva,
}) {
  const terminales = new Map(); // id → entrada, en el orden en que se abrieron
  let activa = guardado('gestor-terminal') || null;
  let ancha = guardado('gestor-ancha') === '1'; // la terminal a todo lo ancho, sin «En vivo»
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
  const hueco = h('div', { clase: 'relative min-h-0 flex-1 bg-abismo' });
  const vacio = h('p', { clase: 'absolute inset-0 grid place-items-center text-tinta-3' }, 'Abriendo la sesión…');
  const pie = h('p', { clase: 'flex-none border-t border-niebla/15 px-5 py-2 text-sm text-tinta-2', role: 'status', hidden: true });
  hueco.append(vacio);
  const panel = h('section', {
    clase: `${clases.PANEL} h-[calc(100dvh-6.5rem)] overflow-hidden cabina:h-auto`,
    'aria-label': 'Sesión',
  },
    h('header', { clase: 'flex flex-none items-center gap-3 border-b border-niebla/15 py-2 pr-2.5 pl-5' },
      luz, titulo,
      h('span', { clase: 'inline-flex shrink-0 items-center gap-1.5 rounded-full border border-niebla/20 bg-niebla/5 px-2.5 py-0.5 text-xs text-tinta-2' }, astro, deProyecto),
      detalle,
      h('span', { clase: 'ml-auto hidden shrink-0 text-xs text-tinta-3 2xl:block' },
        h('kbd', { clase: 'rounded-md border border-niebla/30 px-1.5 font-mono' }, 'Ctrl+Mayús+C'), ' copia la selección'),
      h('span', { clase: 'ml-auto flex shrink-0 items-center gap-0.5 2xl:ml-2' }, botonAncho, botonCierre)),
    hueco, pie);
  // La terminal y, a su lado (debajo en pantallas estrechas), lo que la sesión toca.
  const vista = h('div', {
    clase: 'grid min-h-0 min-w-0 grid-cols-1 gap-4 p-4 cabina:grid-rows-[minmax(0,1fr)] cabina:px-5 cabina:pb-5 cabina:data-[ancha=false]:grid-cols-[minmax(0,1fr)_clamp(21rem,27%,34rem)]',
    hidden: true,
  }, panel, columna.nodo);

  function pintarCierre() {
    const actual = terminales.get(activa);
    const confirmando = Boolean(actual && actual.confirmando);
    botonCierre.hidden = !actual;
    botonCierre.className = confirmando ? CIERRE_DE_CABECERA : DE_CABECERA;
    botonCierre.replaceChildren(confirmando ? '¿Cerrar?' : icono(ASPA, 15));
    const rotulo = confirmando ? 'Confirmar el cierre de la sesión' : 'Cerrar la sesión';
    botonCierre.title = rotulo;
    botonCierre.setAttribute('aria-label', rotulo);
  }

  // «En vivo» de la sesión que se ve: la columna, el modelo y la rama de la cabecera, y la órbita.
  function pintarVivo() {
    const actual = terminales.get(activa);
    const vivo = actual ? actual.vivo : null;
    columna.pintar(vivo);
    detalle.textContent = [vivo && vivo.modelo, vivo && vivo.rama && `rama ${vivo.rama}`].filter(Boolean).join(' · ');
    if (!escena) return;
    if (!dentro) escena.orbitar(null);
    else if (actual) {
      escena.orbitar({ ancla: columna.ancla, capa: columna.capa }, {
        id: actual.datos.sesion || actual.id,
        contexto: vivo ? vivo.contexto : null,
        aviso: vivo ? vivo.aviso : 150000,
        archivos: vivo ? vivo.archivos.lista : [],
        skills: vivo ? vivo.skills.usadas : [],
      });
    }
  }

  function ensanchar(si) {
    ancha = si;
    guardado('gestor-ancha', si ? '1' : '0');
    vista.dataset.ancha = si ? 'true' : 'false';
    columna.nodo.hidden = si;
    const rotulo = si ? 'Mostrar «En vivo»' : 'Terminal a todo lo ancho';
    botonAncho.replaceChildren(icono(si ? ESTRECHAR : ENSANCHAR, 15));
    botonAncho.title = rotulo;
    botonAncho.setAttribute('aria-label', rotulo);
    botonAncho.setAttribute('aria-pressed', si ? 'true' : 'false');
    const actual = terminales.get(activa);
    if (dentro && actual) actual.terminal.enfocar();
  }

  function pintarPestanas() {
    const conFoco = document.activeElement && document.activeElement.dataset ? document.activeElement.dataset.foco : null;
    const volver = h('button', { clase: VOLVER, type: 'button', 'data-foco': 'volver', on: { click: () => alVolver() } },
      icono(ATRAS, 14), 'Cabina');
    const otra = h('button', {
      clase: OTRA, type: 'button', 'data-foco': 'otra',
      'aria-label': 'Otra sesión del proyecto elegido', title: 'Otra sesión del proyecto elegido',
    }, icono(MAS, 14));
    otra.addEventListener('click', () => nueva(otra));

    const fichas = [...terminales.values()].map((entrada) => {
      const { datos } = entrada;
      const punto = h('span', { clase: 'size-2 shrink-0 rounded-full shadow-[0_0_8px_currentColor]' });
      punto.style.backgroundColor = colorDeProyecto(datos.proyecto);
      punto.style.color = colorDeProyecto(datos.proyecto);
      return h('div', {
        clase: PESTANA, 'data-activa': entrada.id === activa ? 'true' : 'false', 'data-viva': datos.viva ? 'true' : 'false',
        title: datos.viva ? `${datos.titulo} · ${datos.proyecto}` : `${datos.titulo} · ${datos.proyecto} (terminada)`,
      },
        h('button', {
          clase: ELEGIR, type: 'button', 'data-foco': `elegir-${entrada.id}`,
          'aria-current': entrada.id === activa ? 'true' : null,
          on: { click: () => { mostrar(entrada.id); } },
        }, punto, h('span', { clase: 'truncate' }, datos.titulo)),
        h('button', {
          clase: entrada.confirmando ? CIERRE_SEGURO : CIERRE, type: 'button', 'data-foco': `cerrar-${entrada.id}`,
          'aria-label': entrada.confirmando ? `Confirmar el cierre de ${datos.titulo}` : `Cerrar ${datos.titulo}`,
          on: { click: () => pedirCierre(entrada) },
        }, entrada.confirmando ? '¿Cerrar?' : icono(ASPA, 12)));
    });

    pestanas.replaceChildren(volver, ...fichas, otra);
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
    if (!actual) {
      luz.className = LUZ_APAGADA;
      titulo.textContent = 'Sesión';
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
      if (datos.codigo != null) motivo = datos.codigo < 0 ? ` (señal ${-datos.codigo})` : ` (código ${datos.codigo})`;
      pie.textContent = `La sesión terminó${motivo}. Cierra la pestaña cuando quieras.`;
      pie.hidden = false;
    } else if (!conectado) {
      luz.className = LUZ_CAIDA;
      pie.textContent = 'Se ha perdido la conexión con el gestor. Reintentando…';
      pie.hidden = false;
    } else {
      luz.className = LUZ_VIVA;
      pie.hidden = true;
    }
  }

  // ---------- Altas y bajas ----------

  function crear(datos) {
    const entrada = { id: datos.id, datos, vivo: null, cola: [], enviando: false, tamano: null, midiendo: false, confirmando: null, terminal: null };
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
      if (activa) guardado('gestor-terminal', activa);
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
        avisar('Esa sesión ya terminó: lo último que escribiste no llegó.', true);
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
      entrada.vivo = suceso.vivo;
      // Tras un `/clear` la sesión de Claude Code es otra: la terminal pasa a ser la de esa.
      const sesion = suceso.vivo.sesion;
      const otra = Boolean(sesion) && sesion !== entrada.datos.sesion;
      if (otra) entrada.datos = { ...entrada.datos, sesion };
      if (suceso.id === activa) pintarVivo();
      if (otra) alCambiar();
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
        respuesta = await fetch('/api/terminales/flujo', { headers: { 'X-Gestor-Token': llave }, cache: 'no-store' });
      } catch {
        // El gestor no responde: se reintenta.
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
    guardado('gestor-terminal', id);
    pintar();
    if (dentro && terminales.has(id)) terminales.get(id).terminal.enfocar();
  }

  function entrar() {
    dentro = true;
    elegirSiFalta();
    pintar();
    const actual = terminales.get(activa);
    if (actual) actual.terminal.enfocar();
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
    mostrar,
    entrar,
    salir,
  };
}
