/** Dudas que se repiten: el mismo par de símbolos («v» o «V») en muchas expresiones, para resolverlo una sola vez. */
import type { Elemento } from "./datos";
import { problema } from "./formula";

interface Pieza {
  texto: string;
  /** Lo que se compara: dos formas de escribir lo mismo tienen la misma clave. */
  clave: string;
  desde: number;
  hasta: number;
}

/** Un símbolo de la primera lectura donde la segunda pone otro. */
interface Cambio {
  a: Pieza;
  b: Pieza;
}

export interface Duda {
  /** Los dos símbolos, el más leído primero. */
  opciones: [string, string];
  veces: number;
  /** En qué expresiones, por su posición en la lista. */
  donde: number[];
}

const IGUALES: Record<string, string> = {
  "\\varphi": "\\phi",
  "\\implies": "\\Rightarrow",
  "\\Longrightarrow": "\\Rightarrow",
  "\\to": "\\rightarrow",
  "\\longrightarrow": "\\rightarrow",
  "\\iff": "\\Leftrightarrow",
  "\\le": "\\leq",
  "\\ge": "\\geq",
  "\\ne": "\\neq",
  "\\dfrac": "\\frac",
  "\\tfrac": "\\frac",
};
// no se ven por sí solas, o piden algo detrás: no son «un símbolo por otro»
const INVISIBLES = new Set(["{", "}", "\\left", "\\right", "\\,", "\\;", "\\:", "\\!", "\\ ", "\\quad", "\\qquad"]);
const ESTRUCTURA = /^(?:[\^_&$]|\\[^A-Za-z]|\\(?:begin|end|[dtc]?frac|sqrt|text\w*|math\w+|operatorname|hat|bar|vec|d?dot|tilde|over\w+|under\w+|wide\w+|stackrel|[dt]?binom|boxed|[bx]?cancel|boldsymbol|not|substack|pmod|limits|nolimits|rm|bf|hline|displaystyle|textstyle|x\w+arrow|[bB]igg?[lr]?|acute|grave|breve|check|mathring))$/;

function piezas(latex: string): Pieza[] {
  return [...latex.matchAll(/\\[A-Za-z]+|\\[^]|[^\s\\]/gu)]
    .map((m) => ({ texto: m[0], clave: IGUALES[m[0]] ?? m[0], desde: m.index, hasta: m.index + m[0].length }))
    .filter((p) => !INVISIBLES.has(p.texto));
}

/** En qué se distinguen. `solo` dice si todo son símbolos cambiados uno por uno. */
export function cambios(una: string, otra: string): { pares: Cambio[]; solo: boolean } {
  const [a, b] = [piezas(una), piezas(otra)];
  const largo = Array.from({ length: a.length + 1 }, () => new Uint16Array(b.length + 1));
  for (let i = a.length - 1; i >= 0; i--) {
    for (let j = b.length - 1; j >= 0; j--) {
      largo[i]![j] = a[i]!.clave === b[j]!.clave ? largo[i + 1]![j + 1]! + 1 : Math.max(largo[i + 1]![j]!, largo[i]![j + 1]!);
    }
  }
  const pares: Cambio[] = [];
  let solo = true;
  for (let i = 0, j = 0; i < a.length || j < b.length; ) {
    const [i0, j0] = [i, j];
    while ((i < a.length || j < b.length) && !(i < a.length && j < b.length && a[i]!.clave === b[j]!.clave)) {
      if (j >= b.length || (i < a.length && largo[i + 1]![j]! >= largo[i]![j + 1]!)) i++;
      else j++;
    }
    // un tramo largo distinto no es un símbolo por otro: es otra lectura
    if (i - i0 !== j - j0 || i - i0 > 2) solo = false;
    else {
      for (let k = 0; k < i - i0; k++) {
        const par = { a: a[i0 + k]!, b: b[j0 + k]! };
        if (ESTRUCTURA.test(par.a.texto) || ESTRUCTURA.test(par.b.texto)) solo = false;
        else pares.push(par);
      }
    }
    i++;
    j++;
  }
  return { pares, solo };
}

const par = (x: string, y: string) => [x, y].sort().join(" ");

/** Las que salen al menos dos veces, de más a menos repetida. */
export function repetidas(elementos: Elemento[]): Duda[] {
  const grupos = new Map<string, { cuenta: Map<string, number>; veces: number; donde: Set<number> }>();
  elementos.forEach((e, i) => {
    if (e.revisado || e.tipo === "dibujo" || !e.texto || !e.otra) return;
    for (const { a, b } of cambios(e.texto, e.otra).pares) {
      const clave = par(a.clave, b.clave);
      const g = grupos.get(clave) ?? { cuenta: new Map([[a.clave, 0], [b.clave, 0]]), veces: 0, donde: new Set<number>() };
      g.cuenta.set(a.clave, g.cuenta.get(a.clave)! + 1);
      g.veces++;
      g.donde.add(i);
      grupos.set(clave, g);
    }
  });
  return [...grupos.values()]
    .filter((g) => g.veces > 1)
    .sort((x, y) => y.veces - x.veces)
    .map((g) => ({
      opciones: [...g.cuenta].sort((x, y) => y[1] - x[1]).map(([s]) => s) as [string, string],
      veces: g.veces,
      donde: [...g.donde],
    }));
}

function poner(latex: string, sitios: Pieza[], nuevo: string, enTexto: boolean): string {
  let salida = latex;
  for (const p of [...sitios].sort((x, y) => y.desde - x.desde)) {
    const detras = salida.slice(p.hasta);
    // en un texto, un símbolo matemático va entre signos $
    if (enTexto && nuevo.startsWith("\\") && salida.slice(0, p.desde).split("$").length % 2 === 1) {
      salida = `${salida.slice(0, p.desde)}$${nuevo}$${detras}`;
      continue;
    }
    const aire = /\\[A-Za-z]+$/.test(nuevo) && /^[A-Za-z]/.test(detras) ? " " : "";
    salida = salida.slice(0, p.desde) + nuevo + aire + detras;
  }
  return salida;
}

/**
 * La expresión con ese símbolo ya decidido. Si era lo único en duda, queda revisada; si no, sigue en duda por lo demás.
 * Devuelve la misma si no tiene esa duda o si el resultado no se pudiera componer.
 */
export function resolver(e: Elemento, duda: Duda, nuevo: string): Elemento {
  if (e.revisado || e.tipo === "dibujo" || !e.texto || !e.otra) return e;
  const { pares, solo } = cambios(e.texto, e.otra);
  const clave = par(...duda.opciones);
  const suyos = pares.filter((p) => par(p.a.clave, p.b.clave) === clave);
  if (!suyos.length) return e;
  const texto = poner(e.texto, suyos.map((p) => p.a), nuevo, e.tipo === "frase");
  const otra = poner(e.otra, suyos.map((p) => p.b), nuevo, e.tipo === "frase");
  if (problema(e.tipo, texto)) return e;
  const acabada = solo && suyos.length === pares.length;
  return {
    ...e,
    texto,
    ...(acabada ? { otra: "", confianza: 1, revisado: true } : { otra }),
    ...(texto !== e.texto && { antes: e.antes ?? e.texto }),
  };
}
