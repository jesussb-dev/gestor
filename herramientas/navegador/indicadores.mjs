// Las tarjetas de cifras de la cabina (sesiones, tareas abiertas y costes), en todos los proyectos y a varios
// tamaños de ventana y de letra: falla si algún texto se sale del hueco de su tarjeta o pisa a otro.
// node indicadores.mjs <carpeta de trabajo> [tamaños]   (con la demostración, y su registro en demo.log; ver LEEME.md)
import { readFileSync } from 'node:fs';
import { conectar } from './cdp.mjs';

const P = process.argv[2];
if (!P) throw new Error('Falta la carpeta de trabajo (ver LEEME.md)');
const direccion = readFileSync(`${P}/demo.log`, 'utf8').match(/http:\/\/127\.0\.0\.1:\d+\/\S*#t=[\w-]+/)[0].replace('#', '?escena=no#'); // sin escena va mucho más rápido y las tarjetas miden lo mismo
const c = await conectar(Number(process.env.PUERTO_CHROME || 9333));
const medida = `(() => {
  const tarjetas = [...document.querySelectorAll('[data-indicadores] > div')];
  return tarjetas.map((tarjeta) => {
    const r = tarjeta.getBoundingClientRect(), e = getComputedStyle(tarjeta);
    const derecha = r.right - parseFloat(e.borderRightWidth) - parseFloat(e.paddingRight);
    const paso = document.createTreeWalker(tarjeta, NodeFilter.SHOW_TEXT), textos = [];
    for (let n = paso.nextNode(); n; n = paso.nextNode()) {
      const rango = document.createRange(); rango.selectNodeContents(n);
      for (const q of rango.getClientRects()) textos.push({ n, texto: n.data, q });
    }
    const dibujos = [...tarjeta.querySelectorAll('svg, [role=img]')].map((n) => ({ n, texto: '(dibujo)', q: n.getBoundingClientRect() }));
    const todo = [...textos, ...dibujos];
    return {
      ancho: Math.round(r.width), titulo: textos[0]?.texto,
      sale: todo.filter(({ q }) => q.right > derecha + 1).map(({ texto, q }) => [texto, Math.round(q.right - derecha), Math.round(q.right - r.right)]),
      pisa: dibujos.flatMap((d) => textos.filter(({ q }) => q.left < d.q.right - 1 && q.right > d.q.left + 1 && q.top < d.q.bottom - 1 && q.bottom > d.q.top + 1).map(({ texto }) => texto)),
    };
  });
})()`;
const PESTANAS = `[...document.querySelectorAll('#proyectos button[title]:not([data-foco])')]`;
const TAMANOS = '1920x1080x16,1500x950x16,1366x768x16,1280x800x16,1024x768x16,768x1024x16,400x850x16,360x740x16,320x740x16,1920x1080x24,1500x950x24,1280x800x24,1024x768x24,768x1024x24,400x850x24,360x740x24,400x850x32';
let mal = 0;
for (const [ancho, alto, letra] of (process.argv[3] || TAMANOS).split(',').map((t) => t.split('x').map(Number))) {
  await c.tamano(ancho, alto);
  await c.enviar('Page.setFontSizes', { fontSizes: { standard: letra, fixed: letra } });
  await c.ir(direccion);
  await c.hasta(`document.querySelectorAll('[data-indicadores] > div').length > 0`, 20000, 'tarjetas a la vista');
  await c.evaluar('document.fonts.ready.then(() => 1)');
  const proyectos = await c.evaluar(`${PESTANAS}.map((b) => b.childNodes[1].data)`);
  let malas = 0, medidas = 0, estrecha = Infinity;
  for (const [i, nombre] of proyectos.entries()) {
    await c.evaluar(`${PESTANAS}[${i}].click()`);
    await c.hasta(`document.querySelector('[data-indicadores]')?.dataset.indicadores === ${JSON.stringify(nombre)}`, 10000, `las tarjetas de ${nombre}`);
    const tarjetas = await c.evaluar(medida);
    medidas += tarjetas.length;
    estrecha = Math.min(estrecha, ...tarjetas.map((t) => t.ancho));
    const conFallo = tarjetas.filter((t) => t.sale.length || t.pisa.length);
    for (const t of conFallo) console.log('  ', nombre, JSON.stringify(t));
    if (i === 0 || (conFallo.length && !malas)) {
      await c.evaluar(`document.querySelector('[data-indicadores]').scrollIntoView({ block: 'center' })`);
      await c.captura(`${P}/indicadores-${ancho}-${letra}.png`);
    }
    malas += conFallo.length;
  }
  mal += malas;
  console.log(malas ? 'MAL ' : 'bien', `${ancho}x${alto} letra ${letra} · ${proyectos.length} proyectos, ${medidas} tarjetas, la más estrecha de ${estrecha} px`);
}
console.log(mal ? `${mal} tarjetas mal` : 'todas las tarjetas bien');
process.exit(mal ? 1 : 0);
