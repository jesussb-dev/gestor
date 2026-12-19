// «En vivo» de OpenCode: apunta lo que hace cada sesión del panel, en el mismo formato de líneas
// que `gestor/gancho.py` escribe para Claude Code (lo lee `gestor/vivo.py`).
//
// Es un plugin de OpenCode (formato `server()`, el que acepta la 1.19.6) que el panel carga solo en
// su sesión, con `OPENCODE_CONFIG_CONTENT`. Si falta `GESTOR_AVISOS` no hace nada. No copia el
// contenido de los ficheros ni lo que escribe la persona. Nunca estorba a la sesión: un fallo al
// apuntar se descarta.
import { appendFileSync, existsSync } from "node:fs";

const AVISOS = process.env.GESTOR_AVISOS;
// Las herramientas de OpenCode que tocan un fichero, con el nombre que ya entiende `vivo.py`.
const HERRAMIENTAS = { read: "Read", edit: "Edit", write: "Write" };

function apuntar(linea) {
  try {
    appendFileSync(AVISOS, JSON.stringify({ ...linea, t: Math.round(Date.now()) / 1000 }) + "\n");
  } catch {}
}

export default {
  id: "gestor-en-vivo",
  async server() {
    if (!AVISOS) return {};
    const contextos = new Map(); // mensaje → último contexto apuntado
    return {
      event: async ({ event }) => {
        try {
          if (event.type === "session.created") {
            // La de un subagente es hija de la que se ve: no es otra conversación.
            const sesion = event.properties && event.properties.info;
            if (sesion && !sesion.parentID) apuntar({ s: "inicio", origen: "startup", sesion: sesion.id });
          }
          else if (event.type === "session.idle") apuntar({ s: "fin" });
          else if (event.type === "message.updated") {
            const mensaje = event.properties && event.properties.info;
            const total = mensaje && mensaje.tokens && mensaje.tokens.total;
            // Solo un mensaje del asistente ya acabado trae el contexto de verdad.
            if (mensaje && mensaje.role === "assistant" && mensaje.time && mensaje.time.completed && total > 0 && contextos.get(mensaje.id) !== total) {
              contextos.set(mensaje.id, total);
              apuntar({ s: "uso", contexto: total, modelo: mensaje.modelID });
            }
          }
        } catch {}
      },
      "chat.message": async () => apuntar({ s: "peticion" }),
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
