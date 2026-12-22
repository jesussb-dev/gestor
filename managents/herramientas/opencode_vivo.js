// «En vivo» de OpenCode: apunta lo que hace cada sesión del panel, en el mismo formato de líneas
// que `managents/gancho.py` escribe para Claude Code (lo lee `managents/vivo.py`).
//
// Es un plugin de OpenCode (formato `server()`, el que acepta la 1.19.6) que el panel carga solo en
// su sesión, con `OPENCODE_CONFIG_CONTENT`. Si falta `MANAGENTS_AVISOS` no hace nada. No copia el
// contenido de los ficheros ni lo que escribe la persona. Un fallo al apuntar se descarta.
//
// Solo estorba a la sesión en un caso: si un mensaje va a ir a un modelo que no es el que pidió el
// panel (`MANAGENTS_MODELO`). La interfaz de OpenCode cambia uno que no vale por otro, que puede ser
// gratuito y quedarse con el código del proyecto. Se corta el primer envío; el siguiente pasa.
import { appendFileSync, existsSync } from "node:fs";

const AVISOS = process.env.MANAGENTS_AVISOS;
// Las herramientas de OpenCode que tocan un fichero, con el nombre que ya entiende `vivo.py`.
const HERRAMIENTAS = { read: "Read", edit: "Edit", write: "Write" };

const MODELO = process.env.MANAGENTS_MODELO;
const FRENO = process.env.MANAGENTS_FRENO || "ManAgents: {modelo} ≠ {pedido}"; // en el idioma del panel

function apuntar(linea) {
  try {
    appendFileSync(AVISOS, JSON.stringify({ ...linea, t: Math.round(Date.now()) / 1000 }) + "\n");
  } catch {}
}

export default {
  id: "managents-en-vivo",
  async server({ client } = {}) {
    if (!AVISOS) return {};
    const contextos = new Map(); // mensaje → último contexto apuntado
    const hijas = new Set(); // sesiones de subagentes: pueden tener su propio modelo
    const avisados = new Set(); // modelos distintos del pedido de los que ya se avisó
    const cortadas = new Map(); // sesión → por qué no sale su último mensaje
    const vistas = new Set(); // sesiones de las que ya se sabe si son hijas

    // Los datos de una sesión según OpenCode (unos 5 ms), o null si no contesta.
    async function preguntar(id) {
      try {
        return (await client.session.get({ path: { id } })).data || null;
      } catch {
        return null;
      }
    }

    // Un subagente retomado tras cerrar y abrir OpenCode no repite su `session.created`: se pregunta. Si
    // no contesta, se toma por la conversación, que es la que se frena.
    async function esHija(id) {
      if (!vistas.has(id) && !hijas.has(id)) {
        vistas.add(id);
        const sesion = await preguntar(id);
        if (sesion && sesion.parentID) hijas.add(id);
      }
      return hijas.has(id);
    }

    return {
      event: async ({ event }) => {
        try {
          if (event.type === "session.created") {
            // La de un subagente es hija de la que se ve: no es otra conversación.
            const { info, sessionID } = event.properties || {};
            const sesion = info || (sessionID && (await preguntar(sessionID)));
            if (sesion && sesion.parentID) hijas.add(sesion.id);
            else if (sesion) apuntar({ s: "inicio", origen: "startup", sesion: sesion.id });
          }
          else if (event.type === "session.idle") {
            // El fin de un subagente no es el del turno: la conversación sigue.
            if (!hijas.has(event.properties && event.properties.sessionID)) apuntar({ s: "fin" });
          }
          else if (event.type === "message.updated") {
            const mensaje = event.properties && event.properties.info;
            if (mensaje && hijas.has(mensaje.sessionID)) return; // su contexto y su modelo son otros
            const total = mensaje && mensaje.tokens && mensaje.tokens.total;
            // Solo un mensaje del asistente ya acabado trae el contexto de verdad.
            if (mensaje && mensaje.role === "assistant" && mensaje.time && mensaje.time.completed && total > 0 && contextos.get(mensaje.id) !== total) {
              contextos.set(mensaje.id, total);
              apuntar({ s: "uso", contexto: total, modelo: mensaje.modelID });
            }
          }
        } catch {}
      },
      // Salta una vez por mensaje, antes de pedir nada a ningún modelo. Aquí solo se decide: si el error
      // sale de este gancho, la interfaz de la 1.19.6 borra el mensaje y no enseña por qué.
      "chat.message": async (entrada, salida) => {
        if (await esHija(entrada.sessionID)) return; // un subagente: ni es otro turno ni se frena
        apuntar({ s: "peticion" });
        const elegido = (salida && salida.message && salida.message.model) || entrada.model;
        const modelo = elegido && `${elegido.providerID}/${elegido.modelID}`;
        cortadas.delete(entrada.sessionID);
        if (!MODELO || !modelo || modelo === MODELO || avisados.has(modelo)) return;
        avisados.add(modelo);
        cortadas.set(entrada.sessionID, FRENO.replace("{modelo}", () => modelo).replace("{pedido}", () => MODELO));
      },
      // Antes de cada petición a un modelo, también la del título, que lleva lo escrito y sale primero.
      "chat.params": async (entrada) => {
        const motivo = cortadas.get(entrada.sessionID);
        if (motivo) throw new Error(motivo);
      },
      "tool.execute.before": async (entrada, salida) => {
        try {
          const herramienta = HERRAMIENTAS[entrada.tool];
          const ruta = salida && salida.args && salida.args.filePath;
          if (!herramienta || typeof ruta !== "string") return;
          const linea = { s: "antes", h: herramienta, id: entrada.callID, ruta };
          if (herramienta === "Write" && !existsSync(ruta)) linea.nuevo = true;
          apuntar(linea);
        } catch {}
      },
      "tool.execute.after": async (entrada) => {
        try {
          const herramienta = HERRAMIENTAS[entrada.tool];
          const ruta = entrada.args && entrada.args.filePath;
          if (herramienta && typeof ruta === "string") apuntar({ s: "despues", h: herramienta, id: entrada.callID, ruta });
        } catch {}
      },
    };
  },
};
