/** Los archivos que deja la sincronización en OneDrive y lo que la app calcula con ellos. */
import { normalizar } from "./texto";

export type Situacion = "pendiente" | "hecha" | "omitida" | "error";

export interface Pagina {
  id: string;
  titulo: string;
  ruta: string[];
  creada: number;
  cambio: number;
  version: string;
  correcciones: string;
  estado: Situacion;
  dudas: number;
  eliminada: boolean;
}

export interface Estado {
  paginas: Record<string, { error?: number }>;
  ultima: number;
  espera_hasta: number;
  aviso: string;
  limite?: string;
  uso?: Record<string, number>;
  lector?: { ejemplos?: number; cambio?: number; anterior?: boolean; orden?: string };
  secciones_omitidas: number;
  cuadernos_ilegibles?: number;
  /** Lo último publicado: `hora` es la misma para todas las de una sincronización. */
  actividad?: { id: string; hora: number; leida: boolean }[];
  lote?: number;
  caducan: Record<string, number>;
}

export interface Trazo {
  puntos: [number, number][];
  color: string;
  grosor: number;
}

/** La parte de un dibujo que se copia, medida desde la esquina de su tinta: izquierda, arriba, derecha y abajo. */
export type Recorte = [number, number, number, number];

export type Tipo = "formula" | "frase" | "dibujo";

export interface Elemento {
  tipo: Tipo;
  texto: string;
  confianza: number;
  otra: string;
  color: string;
  revisado?: boolean;
  antes?: string;
  recorte?: Recorte | null;
  /** Las partes de una misma expresión separada comparten esta marca, para poder juntarlas otra vez. */
  separado?: string;
  /** Texto apartado de su dibujo que nadie ha escrito: lo lee la sincronización y lo guarda con este nombre. */
  leer?: string;
  /** La expresión tal como estaba antes de separarla. */
  original?: Elemento;
  trazos: Trazo[];
}

export interface Recuadro {
  nombre: string;
  anterior?: string;
  fecha?: string;
  renglones: { apartado: string; elementos: Elemento[] }[];
}

export interface Correcciones {
  formato: 1;
  recuadros: Record<string, Recuadro>;
}

export const ELIMINADOS = "Eliminados";
const alfabeto = new Intl.Collator("es", { numeric: true });

export interface Rama {
  nombre: string;
  ruta: string[];
  ramas: Rama[];
  paginas: Pagina[];
}

const GOODNOTES = "GoodNotes";

/** Lo último primero, salvo en un cuaderno de GoodNotes: ese va por su número de página. */
export function enOrden(paginas: Pagina[]): Pagina[] {
  const cuaderno = paginas.every((p) => p.ruta[p.eliminada ? 1 : 0] === GOODNOTES);
  return [...paginas].sort((a, b) => (cuaderno ? alfabeto.compare(a.titulo, b.titulo) : b.creada - a.creada));
}

/** Cuadernos, grupos y secciones, con «Eliminados» siempre al final. */
export function arbol(paginas: Pagina[]): Rama {
  const raiz: Rama = { nombre: "", ruta: [], ramas: [], paginas: [] };
  for (const p of paginas) {
    let rama = raiz;
    for (const nombre of p.ruta) {
      let hija = rama.ramas.find((r) => r.nombre === nombre);
      if (!hija) {
        hija = { nombre, ruta: [...rama.ruta, nombre], ramas: [], paginas: [] };
        rama.ramas.push(hija);
      }
      rama = hija;
    }
    rama.paginas.push(p);
  }
  const ordenar = (r: Rama, esRaiz: boolean) => {
    r.ramas.sort((a, b) => {
      const fin = esRaiz ? Number(a.nombre === ELIMINADOS) - Number(b.nombre === ELIMINADOS) : 0;
      return fin || alfabeto.compare(a.nombre, b.nombre);
    });
    r.paginas = enOrden(r.paginas);
    r.ramas.forEach((hija) => ordenar(hija, false));
  };
  ordenar(raiz, true);
  return raiz;
}

export function buscar(paginas: Pagina[], texto: string): Pagina[] {
  const palabras = normalizar(texto).split(/\s+/).filter(Boolean);
  return paginas
    .filter((p) => {
      const titulo = normalizar(p.titulo);
      return palabras.every((x) => titulo.includes(x));
    })
    .sort((a, b) => b.creada - a.creada);
}

/** `versiones` dice cuál es la última corrección guardada de cada página. */
export function correccionPendiente(p: Pagina, versiones: Record<string, string>): boolean {
  const guardada = versiones[p.id];
  return guardada !== undefined && guardada !== p.correcciones && !p.eliminada;
}

/** Lo que ha hecho cada sincronización, la última primero, y lo que espera turno en el orden en que se hará. */
export function actividad(paginas: Pagina[], estado: Estado | null, versiones: Record<string, string> = {}) {
  const de = new Map(paginas.map((p) => [p.id, p]));
  const pasadas = new Map<number, { pagina: Pagina; leida: boolean }[]>();
  for (const { id, hora, leida } of [...(estado?.actividad ?? [])].reverse()) {
    const pagina = de.get(id);
    if (!pagina) continue;
    if (!pasadas.has(hora)) pasadas.set(hora, []);
    pasadas.get(hora)!.unshift({ pagina, leida });
  }
  const corregida = (p: Pagina) => correccionPendiente(p, versiones);
  const reciente = (p: Pagina) => Math.max(p.cambio, p.creada);
  const espera = paginas
    .filter((p) => !p.eliminada && (p.estado === "pendiente" || corregida(p)))
    .sort((a, b) => Number(corregida(b)) - Number(corregida(a)) || reciente(b) - reciente(a));
  return { pasadas: [...pasadas].map(([hora, hechas]) => ({ hora, hechas })).sort((a, b) => b.hora - a.hora), espera };
}

const MOTIVOS: Record<number, string> = {
  12: "Claude no ha respondido",
  20: "la tinta no se puede leer",
  21: "el cuaderno de GoodNotes no se puede leer",
  30: "Microsoft no la entrega",
  31: "ha fallado la conexión con Microsoft",
};

export function situacion(p: Pagina, estado: Estado | null): string {
  if (p.estado === "omitida") return "Sin tinta";
  if (p.estado === "pendiente") return p.version ? "Actualización pendiente" : "Pendiente";
  if (p.estado === "error") {
    const codigo = estado?.paginas[p.id]?.error ?? 0;
    return `Error: ${MOTIVOS[codigo] ?? `código ${codigo}`}. Se reintenta cada día`;
  }
  return p.dudas ? (p.dudas === 1 ? "1 duda" : `${p.dudas} dudas`) : "";
}

export function esCorrecciones(x: unknown): x is Correcciones {
  const c = x as Correcciones | null;
  return !!c && c.formato === 1 && typeof c.recuadros === "object" && c.recuadros !== null;
}

/** El recuadro tal como quedará: lo corregido manda sobre lo leído. `partes` es lo leído del texto separado de su dibujo. */
export function vigente(huella: string, leido: Recuadro, c: Correcciones, partes: Record<string, Recuadro> = {}): Recuadro {
  const guardado = c.recuadros[huella];
  const corregido = guardado && alDia(guardado, leido);
  if (!corregido?.renglones.some((f) => f.elementos.some((e) => e.leer && partes[e.leer]))) return corregido ?? leido;
  const poner = (e: Elemento): Elemento[] => {
    const leidos = e.leer && partes[e.leer]?.renglones.flatMap((f) => f.elementos);
    if (!leidos) return [e];
    return leidos.map((x, i) => ({ ...x, separado: e.separado, ...(i ? {} : { original: e.original }) }));
  };
  return { ...corregido, renglones: corregido.renglones.map((f) => ({ ...f, elementos: f.elementos.flatMap(poner) })) };
}

const claro = (e: Elemento) => e.confianza >= 0.9;

/** En un recuadro corregido, lo que no se ha tocado sigue a la lectura si esta ya es clara (`actualizar` en correcciones.py). */
function alDia(corregido: Recuadro, leido: Recuadro): Recuadro {
  const clave = (t: Trazo) => JSON.stringify([t.color, t.puntos]);
  const leidos = leido.renglones.flatMap((f) => f.elementos).filter((e) => e.trazos.length).map((e) => ({ e, suyos: e.trazos.map(clave) }));
  const juntar = (r: Recuadro, { e: nuevo, suyos }: (typeof leidos)[number]): Recuadro => {
    const tinta = new Set(suyos);
    const rotos = r.renglones.flatMap((f) => f.elementos).filter((e) => e.trazos.some((t) => tinta.has(clave(t))));
    const misma = new Set(rotos.flatMap((e) => e.trazos.map(clave)));
    if (rotos.length < 2 || rotos.some((e) => e.revisado) || misma.size !== tinta.size) return r;
    const filas = r.renglones.map((f) => ({ ...f, elementos: f.elementos.flatMap((e) => (e === rotos[0] ? [nuevo] : rotos.includes(e) ? [] : [e])) }));
    return { ...r, renglones: filas.filter((f) => f.elementos.length || f.apartado) };
  };
  // lo que una raya que tacha dejó cortado a trozos, ya leído entero
  const entero = leidos.filter((x) => x.e.texto.includes("cancel")).reduce(juntar, corregido);
  const poner = (e: Elemento): Elemento[] => {
    if (e.revisado || e.leer || !e.trazos.length) return [e];
    const suyos = new Set(e.trazos.map(clave));
    const nuevos = leidos.filter((x) => x.suyos.every((t) => suyos.has(t)));
    if (new Set(nuevos.flatMap((x) => x.suyos)).size !== suyos.size) return [e];
    if (!e.texto.includes("cancel") && nuevos.some(({ e: x }) => x.texto.includes("cancel"))) return nuevos.map((x) => x.e);
    if ((e.texto && claro(e)) || e.tipo === "dibujo") return [e];
    const clara = nuevos.every(({ e: x }) => claro(x) && (x.texto || x.tipo === "dibujo"));
    return clara || (!e.texto && nuevos.some(({ e: x }) => x.texto)) ? nuevos.map((x) => x.e) : [e];
  };
  const renglones = entero.renglones.map((f) => ({ ...f, elementos: f.elementos.flatMap(poner) }));
  const igual = entero === corregido && renglones.every((f, i) => f.elementos.length === corregido.renglones[i]!.elementos.length && f.elementos.every((e, k) => e === corregido.renglones[i]!.elementos[k]));
  return igual ? corregido : { ...corregido, renglones };
}

export function corregir(e: Elemento, tipo: Tipo, texto: string, recorte = e.recorte): Elemento {
  const nuevo: Elemento = { ...e, tipo, texto, confianza: 1, otra: "", revisado: true, recorte: (tipo === "dibujo" && recorte) || null };
  // lo que se leyó mal dice qué símbolos conviene enseñar al lector
  delete nuevo.leer;
  if (texto !== e.texto && e.texto) nuevo.antes = e.antes ?? e.texto;
  return nuevo;
}
