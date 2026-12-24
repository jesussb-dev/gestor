// El idioma de la página. El catálogo llega del servidor (`/textos.js`, que compone `servidor.py` con
// `managents/textos/`) antes de pintar nada; como en Python, la clave es el propio texto en español.
// Cambiarlo recarga la página: las terminales viven en el servidor y siguen donde estaban.

import { IDIOMA, IDIOMAS, REGION, TEXTOS, CAMPOS_DE_BITACORA, ENCARGOS } from './textos.js';

export { IDIOMA, IDIOMAS, REGION, CAMPOS_DE_BITACORA, ENCARGOS };

// El texto en el idioma elegido, con sus `{huecos}` rellenos.
export function t(texto, huecos) {
  const traducido = Object.hasOwn(TEXTOS, texto) ? TEXTOS[texto] : texto;
  return huecos ? traducido.replace(/\{(\w+)\}/g, (todo, nombre) => (nombre in huecos ? huecos[nombre] : todo)) : traducido;
}

// Lo mismo con nodos en los huecos: la lista de trozos, en el orden que pida cada idioma.
export const enTrozos = (texto, nodos) => t(texto).split(/\{(\w+)\}/).map((trozo, i) => (i % 2 ? nodos[trozo] : trozo));

export const plural = (n, uno, varios) => `${n} ${n === 1 ? uno : varios}`;
export const cifra = (n) => n.toLocaleString(REGION);
const conDecimales = (n, cuantos) => n.toLocaleString(REGION, { minimumFractionDigits: cuantos, maximumFractionDigits: cuantos });
export const enMilesConDecimal = (tokens) => `${conDecimales(tokens / 1000, 1)}k`;
export const enDolares = (coste) => t('{cifra} $', { cifra: conDecimales(coste, 2) });
export const aLaHora = (fecha) => fecha.toLocaleTimeString(REGION, { hour: '2-digit', minute: '2-digit' });

export function enMiles(tokens) {
  if (tokens < 1000) return String(tokens);
  return tokens < 10000 ? enMilesConDecimal(tokens) : `${Math.round(tokens / 1000)}k`;
}

// Lo que se le está haciendo a un archivo ahora mismo, tal como lo nombra `vivo.py`.
export const ACCIONES = { leyendo: t('leyendo'), editando: t('editando'), escribiendo: t('escribiendo') };
