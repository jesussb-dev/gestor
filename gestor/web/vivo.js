// «En vivo», una de las dos caras de la columna del modo sesión (la otra son las tareas del
// proyecto; las pestañas las pone sesion.js): lo que la sesión que se ve toca ahora mismo.
// Arriba, el hueco de la órbita (lo pinta escena.js, fondo incluido: aro = contexto, lunas =
// archivos, rombos = skills); debajo, las mismas cosas en lista. Sin WebGL, en vez del hueco va
// el medidor plano de la maqueta B, con su título.
// Los datos llegan por el flujo de las terminales (suceso `vivo`); aquí solo se pintan, como texto.

import { h } from './md.js';
import { ACCIONES, t, plural, cifra as conMiles, enMiles } from './idioma.js';

const ROTULO = 'flex items-baseline justify-between gap-3 text-[0.72rem] font-semibold tracking-[0.14em] text-tinta-3 uppercase';
const DETALLE = 'font-normal tracking-normal normal-case tabular-nums';
const CHIP = 'inline-flex max-w-full items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[0.82rem] whitespace-nowrap';
const CHIP_USADA = `${CHIP} border-violeta/45 bg-violeta/12 text-tinta`;
const CHIP_AHORA = `${CHIP} border-verde bg-verde/14 text-tinta`;
const CHIP_SIN_USAR = `${CHIP} border-niebla/15 text-tinta-3`;
const FILA = 'grid grid-cols-[auto_minmax(0,1fr)_auto] items-center gap-2.5 rounded-lg px-2 py-1';
const FILA_AHORA = `${FILA} bg-oro/10 outline outline-oro/40`;
const PUNTO_EDITADO = 'size-2 rounded-full bg-oro';
const PUNTO_LEIDO = 'size-2 rounded-full bg-enlace/75';
const TRAMO_LARGO = 38; // caracteres de ruta a partir de los cuales se recorta por la izquierda

// «20 s», «4 min», «2 h»: cuánto hace de un momento que viene en segundos de reloj.
function hace(momento) {
  const segundos = Math.max(0, Date.now() / 1000 - momento);
  if (segundos < 60) return `${Math.max(1, Math.floor(segundos))} s`;
  if (segundos < 3600) return `${Math.floor(segundos / 60)} min`;
  return `${Math.floor(segundos / 3600)} h`;
}

// De una ruta larga se ve el final, que es lo que la distingue.
function abreviar(ruta) {
  if (ruta.length <= TRAMO_LARGO) return ruta;
  const tramos = ruta.split('/');
  let corta = tramos.pop();
  while (tramos.length && corta.length + tramos[tramos.length - 1].length + 1 <= TRAMO_LARGO - 2) corta = `${tramos.pop()}/${corta}`;
  return `…/${corta}`;
}

const ESTADOS = { editado: t('editado'), creado: t('creado'), leido: t('leído') };

function detalleDeArchivo(archivo) {
  if (archivo.ahora) return `${ACCIONES[archivo.accion] || t('tocando')}…`;
  const veces = archivo.estado === 'editado' ? archivo.veces > 0 : archivo.veces > 1; // «editado ×1», pero no «leído ×1»
  return `${ESTADOS[archivo.estado] || archivo.estado}${veces ? ` ×${archivo.veces}` : ''} · ${hace(archivo.ultimo)}`;
}

// con3d: hay escena, y el hueco de arriba es suyo. Devuelve el nodo de esta cara, el hueco
// (`ancla`) con la capa de sus rótulos, y `pintar(vivo)` con lo último que se sabe de la sesión.
export function crearColumnaVivo({ con3d }) {
  const luz = h('span', { clase: 'size-2 rounded-full bg-tinta-3' });
  const estado = h('span', { clase: 'text-tinta-2' }, t('En vivo'));
  // Cuánto creció el contexto en el último turno: con la órbita va al final de la leyenda.
  const aumento = h('span', { clase: 'ml-auto tabular-nums text-tinta-3' });
  const cinta = h('p', { clase: 'pointer-events-none absolute inset-x-0 top-0 flex items-center gap-2 px-3.5 pt-2.5 text-xs' }, luz, estado, !con3d && aumento);

  // ----- Arriba: la órbita, o el medidor plano si no hay 3D -----
  const capa = h('div', { clase: 'capa pointer-events-none absolute inset-0 overflow-hidden', 'aria-hidden': 'true' });
  const cifra = h('strong', { clase: 'text-4xl leading-none font-medium tabular-nums' }, '—');
  const lleno = h('span', { clase: 'absolute inset-y-0 left-0 rounded-full bg-linear-to-r from-verde to-oro shadow-[0_0_12px_rgba(242,193,78,0.5)]' });
  const raya = h('span', { clase: 'absolute -top-1 -bottom-1 left-3/4 w-0.5 rounded-full bg-coral' });
  const marcaAviso = h('span', { clase: 'absolute left-3/4 -translate-x-1/2 text-coral' });
  const tope = h('span', { clase: 'absolute right-0' });
  const plano = h('div', { clase: 'px-4 pt-10 pb-4' },
    h('p', { clase: 'flex items-baseline gap-2' }, cifra, h('span', { clase: 'text-tinta-2' }, t('tokens de contexto'))),
    h('p', { clase: 'relative mt-3 h-2 rounded-full bg-niebla/15' }, lleno, raya),
    h('p', { clase: 'relative mt-1.5 h-4 text-xs tabular-nums text-tinta-3' }, h('span', { clase: 'absolute left-0' }, '0'), marcaAviso, tope));
  const ancla = con3d
    ? h('div', {
      clase: 'orbita-viva relative aspect-[360/226] max-h-[42dvh] w-full flex-none cursor-grab touch-pan-y border-b border-niebla/12 select-none',
      role: 'img',
    }, capa)
    : h('div', { clase: 'relative flex-none border-b border-niebla/15 bg-panel/75' }, cinta, plano);

  // ----- Debajo: skills y archivos -----
  const leyenda = h('p', { clase: 'flex flex-none gap-4 text-xs text-tinta-3' },
    h('span', { clase: 'inline-flex items-center gap-1.5' }, h('i', { clase: PUNTO_EDITADO }), t('editado')),
    h('span', { clase: 'inline-flex items-center gap-1.5' }, h('i', { clase: PUNTO_LEIDO }), t('leído')),
    h('span', { clase: 'inline-flex items-center gap-1.5' }, h('i', { clase: 'size-2 rotate-45 bg-violeta' }), 'skill'),
    con3d && aumento);
  const cuentaDeSkills = h('span', { clase: DETALLE });
  const chips = h('div', { clase: 'mt-2 flex flex-wrap gap-1.5' });
  const cuentaDeArchivos = h('span', { clase: DETALLE });
  const archivos = h('ul', { clase: 'mt-1.5 grid gap-0.5' });
  const cuerpo = h('div', {
    clase: 'flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto bg-panel/75 px-4 pt-3 pb-4 backdrop-blur-xl backdrop-saturate-150',
  },
    con3d && leyenda,
    h('section', { 'aria-label': 'Skills' }, h('h3', { clase: ROTULO }, 'Skills', cuentaDeSkills), chips),
    h('section', { 'aria-label': t('Archivos') }, h('h3', { clase: ROTULO }, t('Archivos'), cuentaDeArchivos), archivos));

  const nodo = h('div', { clase: 'flex min-h-0 flex-1 flex-col', role: 'tabpanel', 'aria-label': t('En vivo') }, ancla, cuerpo);

  function pintarSkills(skills) {
    const usadas = skills ? skills.usadas : [];
    const otras = skills ? skills.otras : [];
    const cargadas = skills ? skills.cargadas : 0;
    cuentaDeSkills.textContent = cargadas || usadas.length
      ? `${plural(usadas.length, t('usada'), t('usadas'))}${cargadas ? ` · ${plural(cargadas, t('cargada'), t('cargadas'))}` : ''}`
      : '';
    const resto = cargadas - usadas.length - otras.length;
    chips.replaceChildren(...[
      ...usadas.map((skill) => h('span', { clase: skill.ahora ? CHIP_AHORA : CHIP_USADA, title: skill.nombre },
        skill.ahora && h('i', { clase: 'size-1.5 animate-pulse rounded-full bg-verde' }),
        h('span', { clase: 'truncate' }, skill.nombre),
        skill.veces > 1 && h('em', { clase: 'text-xs text-tinta-2 not-italic' }, `×${skill.veces}`),
        h('em', { clase: 'text-xs text-tinta-3 not-italic' }, skill.ahora ? t('ahora') : t('hace {tiempo}', { tiempo: hace(skill.ultimo) })))),
      ...otras.map((nombre) => h('span', { clase: CHIP_SIN_USAR, title: nombre }, h('span', { clase: 'truncate' }, nombre))),
      resto > 0 && h('span', { clase: CHIP_SIN_USAR, title: t('{resto} skills más, cargadas y sin usar', { resto }) }, `+${resto}`),
      !usadas.length && !cargadas && h('p', { clase: 'text-sm text-tinta-3' }, skills === null ? t('Esta herramienta no avisa de sus skills.') : t('Las skills aparecen con el primer turno de la sesión.')),
    ].filter(Boolean));
  }

  function pintarArchivos(datos) {
    const lista = datos ? datos.lista : [];
    cuentaDeArchivos.textContent = datos && (datos.editados || datos.leidos)
      ? `${plural(datos.editados, t('editado'), t('editados'))} · ${plural(datos.leidos, t('leído'), t('leídos'))}`
      : '';
    if (!lista.length) {
      archivos.replaceChildren(h('li', { clase: 'text-sm text-tinta-3' },
        t('Aún no ha tocado ningún archivo. Aparecen aquí cuando la sesión los lee o los edita (cuenta desde que se abrió en el panel).')));
      return;
    }
    archivos.replaceChildren(...lista.map((archivo) => h('li', { clase: archivo.ahora ? FILA_AHORA : FILA, title: archivo.ruta },
      h('i', { clase: `${archivo.estado === 'leido' ? PUNTO_LEIDO : PUNTO_EDITADO}${archivo.ahora ? ' animate-pulse shadow-[0_0_9px_currentColor]' : ''}` }),
      h('code', { clase: 'truncate text-[0.82rem] text-tinta' }, abreviar(archivo.ruta)),
      h('em', { clase: `text-xs whitespace-nowrap not-italic tabular-nums ${archivo.ahora ? 'text-oro' : 'text-tinta-3'}` }, detalleDeArchivo(archivo)))));
    const oculto = (datos.editados + datos.leidos) - lista.length;
    if (oculto > 0) archivos.append(h('li', { clase: 'px-2 pt-1 text-xs text-tinta-3' }, t('y {oculto} más', { oculto })));
  }

  function pintar(vivo) {
    const trabajando = Boolean(vivo && vivo.trabajando);
    luz.className = trabajando
      ? 'size-2 animate-pulse rounded-full bg-verde shadow-[0_0_9px_rgba(92,200,184,0.95)]'
      : 'size-2 rounded-full bg-tinta-3';
    estado.textContent = trabajando ? t('En vivo · trabajando') : t('En vivo');
    aumento.textContent = vivo && vivo.aumento ? t('+{tokens} en el último turno', { tokens: enMiles(vivo.aumento) }) : '';

    if (con3d) {
      const partes = vivo && vivo.contexto != null
        ? [t('{n} tokens de contexto', { n: conMiles(vivo.contexto) }), t('aviso a los {tokens}', { tokens: enMiles(vivo.aviso) })]
        : [t('Sesión sin turnos todavía')];
      ancla.setAttribute('aria-label', t('Órbita en vivo. {partes}. El aro es el contexto, las lunas son los archivos y los rombos, las skills.', { partes: partes.join(', ') }));
    } else {
      const contexto = vivo ? vivo.contexto : null;
      const avisoEn = vivo ? vivo.aviso : 150000;
      const maximo = avisoEn / 0.75;
      cifra.textContent = contexto == null ? '—' : enMiles(contexto);
      lleno.style.width = `${contexto ? Math.max(1.5, Math.min(100, (contexto / maximo) * 100)) : 0}%`;
      marcaAviso.textContent = t('aviso {tokens}', { tokens: enMiles(avisoEn) });
      tope.textContent = enMiles(maximo);
    }
    pintarSkills(vivo && vivo.skills);
    pintarArchivos(vivo && vivo.archivos);
  }

  pintar(null);
  return { nodo, ancla: con3d ? ancla : null, capa: con3d ? capa : null, pintar };
}
