/** Comprueba y dibuja LaTeX. Lo que aquí se acepta debe aceptarlo también el programa del PDF. */
import { ENTORNOS, MACROS, ORDENES } from "./ordenes";
import type { Elemento, Tipo } from "./datos";

export class LatexNoValido extends Error {}

const COLOR = /\\textcolor\{tinta([0-9A-F]{6})\}(?=\s*\{)/g;
const ESPANOL = /[áéíóúüñçÁÉÍÓÚÜÑ¿¡ºª]/g;

/** Devuelve qué está mal, o nada si se puede componer. */
export function problema(tipo: Tipo, texto: string): string {
  if (tipo === "dibujo") return "";
  if (!texto.trim()) return "Está vacío.";
  if (tipo === "formula") return problemaDeFormula(texto);
  const partes = texto.replace(COLOR, "").split("$");
  if (partes.length % 2 === 0) return "Falta un signo $: cada fórmula va entre dos.";
  for (let i = 1; i < partes.length; i += 2) {
    const mal = problemaDeFormula(partes[i]!);
    if (mal) return mal;
  }
  return "";
}

function problemaDeFormula(latex: string): string {
  let t = latex.replace(
    /(\\text\s*\{)([^{}\\]*)(?=\})/g,
    (_, antes: string, dentro: string) => antes + dentro.replace(ESPANOL, "a"),
  );
  t = t.replace(COLOR, "");
  if (!t.trim()) return "Hay una fórmula vacía.";
  const raro = /[%#~$]|\^\^|[^\x20-\x7e\n]/.exec(t);
  if (raro) return `El carácter «${raro[0]}» no se admite en una fórmula.`;
  t = t.replaceAll("\\\\", "  ");
  for (const [, orden] of t.matchAll(/\\([A-Za-z]+)/g)) {
    if (!ORDENES.has(orden!)) return `No se admite la orden \\${orden}.`;
  }
  const signo = /\\[^A-Za-z{}\\|,;:! ]|\\$/.exec(t);
  if (signo) return `No se admite «${signo[0]}».`;
  const pila: string[] = [];
  for (const [, que, entorno] of t.matchAll(/\\(begin|end)\s*\{\s*([^{}]*?)\s*\}/g)) {
    if (!ENTORNOS.has(entorno!)) return `No se admite el entorno «${entorno}».`;
    if (que === "begin") pila.push(entorno!);
    else if (pila.pop() !== entorno) return `Falta \\begin{${entorno}}.`;
  }
  if (pila.length) return `Falta \\end{${pila.pop()}}.`;
  const cuantos = (patron: RegExp) => [...t.matchAll(patron)].length;
  if (cuantos(/\\(?:begin|end)\b/g) !== cuantos(/\\(?:begin|end)\s*\{/g)) return "Falta el nombre de un entorno.";
  if (cuantos(/\\left(?![a-z])/g) !== cuantos(/\\right(?![a-z])/g)) return "Falta un \\left o un \\right.";
  let hondo = 0;
  for (const [llave] of t.matchAll(/(?<!\\)[{}]/g)) {
    hondo += llave === "{" ? 1 : -1;
    if (hondo < 0) return "Sobra una llave }.";
  }
  return hondo ? "Falta cerrar una llave }." : "";
}

/** La misma regla que marca las dudas en el margen del PDF. */
export function dudoso(e: Elemento): boolean {
  if (e.leer) return false; // todavía no hay nada que revisar
  return e.confianza < 0.9 || problema(e.tipo, e.texto) !== "";
}

/** Dibuja la expresión en `donde`. Lanza `LatexNoValido`, con el motivo, si no se puede. */
export async function dibujar(donde: HTMLElement, tipo: Tipo, texto: string): Promise<void> {
  const { default: katex } = await import("katex");
  const mal = problema(tipo, texto);
  if (mal) throw new LatexNoValido(mal);
  const nuevo = document.createElement("span");
  const partes = tipo === "frase" ? texto.split("$") : ["", texto];
  const conColor = texto.search(COLOR) >= 0;
  try {
    partes.forEach((p, i) => {
      if (i % 2 === 0) {
        nuevo.append(conColor ? p.replace(COLOR, "").replace(/[{}]/g, "") : p);
        return;
      }
      const sitio = document.createElement("span");
      katex.render(p.replace(COLOR, "\\textcolor{#$1}"), sitio, {
        displayMode: tipo === "formula",
        throwOnError: true,
        trust: false,
        strict: false,
        macros: { ...MACROS },
        maxSize: 20,
        maxExpand: 200,
      });
      nuevo.append(sitio);
    });
  } catch {
    throw new LatexNoValido("LaTeX no entiende esta expresión.");
  }
  donde.replaceChildren(nuevo);
}
