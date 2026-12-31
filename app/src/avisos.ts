import type { Estado } from "./datos";

export const DIA = 86400;
/** Las guías están en el mismo sitio que la app: usuario.github.io/repositorio → github.com/usuario/repositorio. */
export function guias(sitio: { hostname: string; pathname: string } = location): string {
  const usuario = sitio.hostname.split(".")[0];
  const repositorio = sitio.pathname.split("/")[1] || "onenote-latex";
  return `https://github.com/${usuario}/${repositorio}/blob/main/docs/guias`;
}

export interface Aviso {
  titulo: string;
  texto: string;
  guia?: string;
}

const fecha = new Intl.DateTimeFormat("es", { weekday: "long", hour: "2-digit", minute: "2-digit" });
const dia = new Intl.DateTimeFormat("es", { day: "numeric", month: "long" });

/** Lo que el usuario debe saber o hacer, lo más urgente primero. `ahora` en segundos. */
export function avisos(e: Estado, ahora: number): Aviso[] {
  const salida: Aviso[] = [];
  if (ahora - e.ultima > DIA) {
    salida.push({
      titulo: "La sincronización está parada",
      texto:
        "Lleva más de 24 horas sin completarse. Entra en GitHub, abre «Actions» y «Sincronizar», y pulsa " +
        "«Enable workflow» si aparece. Si ya estaba activa, vuelve a autorizar el acceso a Microsoft.",
      guia: `${guias()}/mantenimiento.md`,
    });
  }
  for (const [quien, nombre] of [
    ["microsoft", "Microsoft"],
    ["claude", "Claude"],
  ] as const) {
    const caduca = e.caducan[quien];
    if (caduca === undefined || caduca - ahora > 14 * DIA) continue;
    const cuando = dia.format(new Date(caduca * 1000));
    salida.push({
      titulo: `Hay que renovar el acceso a ${nombre}`,
      texto: caduca > ahora ? `Caduca el ${cuando}.` : `Caducó el ${cuando}.`,
      guia: `${guias()}/credenciales.md`,
    });
  }
  if (e.aviso === "uso_extra") {
    salida.push({
      titulo: "Lectura detenida",
      texto: "Tu cuenta de Claude permite gastar por encima del plan, o no se puede saber. Desactiva el uso extra.",
      guia: `${guias()}/mantenimiento.md`,
    });
  }
  if (e.aviso === "limite" && e.espera_hasta > ahora) {
    salida.push({
      titulo: "Lectura en espera",
      texto:
        `Se ha llegado al 80 % del límite ${e.limite === "semanal" ? "semanal" : "de 5 horas"} de Claude. ` +
        `Se renueva el ${fecha.format(new Date(e.espera_hasta * 1000))}.`,
    });
  }
  if (e.secciones_omitidas) {
    const una = e.secciones_omitidas === 1;
    salida.push({
      titulo: una ? "Una sección no se puede abrir" : `${e.secciones_omitidas} secciones no se pueden abrir`,
      texto: "OneNote no las entrega. Suele pasar con las protegidas por contraseña.",
    });
  }
  if (e.cuadernos_ilegibles) {
    const uno = e.cuadernos_ilegibles === 1;
    salida.push({
      titulo: uno ? "Un cuaderno de GoodNotes no se puede abrir" : `${e.cuadernos_ilegibles} cuadernos de GoodNotes no se pueden abrir`,
      texto: "Puede que se estuviera copiando. Si sigue así, ábrelo en GoodNotes y escribe algo para que lo copie otra vez.",
      guia: `${guias()}/goodnotes.md`,
    });
  }
  return salida;
}

const relativo = new Intl.RelativeTimeFormat("es", { numeric: "auto" });

export function hace(momento: number, ahora: number): string {
  const s = Math.max(0, ahora - momento);
  if (s < 90) return "hace un momento";
  if (s < 5400) return relativo.format(-Math.round(s / 60), "minute");
  if (s < DIA) return relativo.format(-Math.round(s / 3600), "hour");
  return relativo.format(-Math.round(s / DIA), "day");
}
