// La leyenda de la escena de la cabina, a varios tamaños de ventana y de letra: da una vuelta entera a la cámara y
// cuenta los rótulos y los planetas que quedan debajo de ella, los rótulos que corta el borde y los que
// pisan «Arrastra para girar». Acaba con código 1 si hay alguno.
// node leyenda.mjs <carpeta de trabajo> [tamaños]   (con la demostración, y su registro en demo.log; ver LEEME.md)
// Los tamaños, para medir solo algunos o repartirlos entre varios Chrome: 1500x950x16,400x850x24
import { readFileSync } from 'node:fs';
import { conectar } from './cdp.mjs';

const P = process.argv[2];
if (!P) throw new Error('Falta la carpeta de trabajo (ver LEEME.md)');
const direccion = readFileSync(`${P}/demo.log`, 'utf8').match(/http:\/\/127\.0\.0\.1:\d+\/\S*#t=[\w-]+/)[0];
const c = await conectar(Number(process.env.PUERTO_CHROME || 9333));
const raton = (type, x, y) => c.enviar('Input.dispatchMouseEvent', { type, x, y, button: 'left', buttons: type === 'mouseReleased' ? 0 : 1, clickCount: 1 });
const cuadros = () => c.evaluar('new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(() => requestAnimationFrame(() => r(1)))))');
const medida = `(() => {
  const visor = document.querySelector('.visor'), l = visor.querySelector('ul').getBoundingClientRect(), g = visor.querySelector('p').getBoundingClientRect(), v = visor.getBoundingClientRect();
  const pisa = (r, q = l) => r.left < q.right && r.right > q.left && r.top < q.bottom && r.bottom > q.top;
  const rotulos = [...visor.querySelectorAll('.cifra-cuerpo, .marca-anillo')].filter((n) => !n.hidden && n.textContent);
  const limite = visor.querySelector('.marca-anillo.limite').getBoundingClientRect();
  return {
    visor: [v.width, v.height].map(Math.round).join('x'), leyenda: [l.width, l.height].map(Math.round).join('x'),
    debajo: rotulos.filter((n) => pisa(n.getBoundingClientRect())).map((n) => n.textContent),
    girar: rotulos.filter((n) => pisa(n.getBoundingClientRect(), g)).length, // sobre «Arrastra para girar»
    // El centro del planeta: su rótulo suele empezar a su derecha y 8 px más arriba (\`cuadro\`, en escena.js).
    planetas: rotulos.filter((n) => n.matches('.cifra-cuerpo')).filter((n) => { const r = n.getBoundingClientRect(); return pisa({ left: r.left - 16, right: r.left - 8, top: r.top + 4, bottom: r.top + 12 }); }).length,
    fuera: rotulos.filter((n) => { const r = n.getBoundingClientRect(); return r.right > v.right + 1 || r.bottom > v.bottom + 1 || r.top < v.top - 1 || r.left < v.left - 1; }).length,
    aro: Math.round(limite.left - 6 - (v.left + v.width / 2)),
  };
})()`;
const PASOS = 24;
const TAMANOS = '1920x1080x16,1500x950x16,1366x768x16,1280x800x16,1024x768x16,768x1024x16,400x850x16,1920x1080x24,1500x950x24,400x850x24';
let mal = 0;
for (const [ancho, alto, letra] of (process.argv[3] || TAMANOS).split(',').map((t) => t.split('x').map(Number))) {
  await c.tamano(ancho, alto);
  await c.enviar('Page.setFontSizes', { fontSizes: { standard: letra, fixed: letra } });
  await c.ir(direccion);
  await c.hasta(`document.querySelectorAll('.visor .cifra-cuerpo:not([hidden])').length > 0`, 20000, 'planetas a la vista');
  await c.evaluar(`document.querySelector('.visor').scrollIntoView({ block: 'center' })`);
  // La elevación tiene topes: arrastrando de más se llega a ellos desde cualquier vista.
  for (const [vista, dy] of [['de partida', 0], ['rasante', -400], ['cenital', 400]]) {
    const [x, y] = await c.evaluar(`(() => { const v = document.querySelector('.visor').getBoundingClientRect(); return [v.left + 12, v.top + 12]; })()`);
    let debajo = 0, planetas = 0, fuera = 0, girar = 0, m;
    for (let i = 0; i < PASOS; i += 1) {
      await raton('mousePressed', x, y);
      await raton('mouseMoved', x + 1047 / PASOS, y + (i ? 0 : dy));
      await raton('mouseReleased', x + 1047 / PASOS, y + (i ? 0 : dy));
      await cuadros();
      m = await c.evaluar(medida);
      if ((m.debajo.length || m.fuera) && !debajo && !fuera && !dy) await c.captura(`${P}/leyenda-${ancho}-${letra}.png`);
      debajo += m.debajo.length; planetas += m.planetas; fuera += m.fuera; girar += m.girar;
    }
    if (!dy && !debajo && !fuera) await c.captura(`${P}/leyenda-${ancho}-${letra}.png`);
    const falla = debajo || planetas || fuera || girar;
    mal += falla ? 1 : 0;
    console.log(falla ? 'MAL ' : 'bien', `${ancho}x${alto} letra ${letra}`, vista.padEnd(10), `visor ${m.visor} leyenda ${m.leyenda} aro ${m.aro} · debajo: ${debajo} rótulos, ${planetas} planetas · fuera: ${fuera} · sobre «Arrastra»: ${girar}`);
  }
}
console.log(mal ? `${mal} vistas mal` : 'todas las vistas bien');
process.exit(mal ? 1 : 0);
