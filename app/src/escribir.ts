/** Ayudas para escribir LaTeX con el teclado del iPad, donde \ y las llaves están escondidas. */
import { boton, h } from "./dom";
import { ORDENES } from "./ordenes";

const TECLAS: [string, string, string, string][] = [
  ["√", "Raíz", "\\sqrt{", "}"],
  ["a⁄b", "Fracción", "\\frac{", "}{}"],
  ["xⁿ", "Exponente", "^{", "}"],
  ["xₙ", "Subíndice", "_{", "}"],
  ["∫", "Integral", "\\int ", ""],
  ["x̸", "Tachado", "\\cancel{", "}"],
  ["{ }", "Llaves", "{", "}"],
  ["\\", "Barra invertida", "\\", ""],
];

/** Mete la orden donde está el cursor; si hay algo seleccionado, queda dentro. */
export function insertar(caja: HTMLTextAreaElement, antes: string, despues: string, enFrase: boolean): void {
  const [desde, hasta] = [caja.selectionStart, caja.selectionEnd];
  const elegido = caja.value.slice(desde, hasta);
  // en un texto, las fórmulas van entre signos $
  const fuera = enFrase && antes !== "\\" && caja.value.slice(0, desde).split("$").length % 2 === 1 && !elegido.includes("$");
  const inicio = (fuera ? "$" : "") + antes;
  caja.setRangeText(inicio + elegido + despues + (fuera ? "$" : ""), desde, hasta);
  // con algo dentro, el cursor pasa al siguiente hueco: el denominador, o el final
  const hueco = !elegido ? 0 : elegido.length + (despues === "}{}" ? 2 : despues.length);
  caja.setSelectionRange(desde + inicio.length + hueco, desde + inicio.length + hueco);
  caja.focus();
  caja.dispatchEvent(new Event("input"));
}

export function teclas(caja: HTMLTextAreaElement, enFrase: () => boolean): HTMLElement {
  return h(
    "div",
    { class: "teclas", role: "toolbar", "aria-label": "Insertar" },
    ...TECLAS.map(([rotulo, nombre, antes, despues]) => {
      const b = boton(rotulo, () => insertar(caja, antes, despues, enFrase()));
      b.setAttribute("aria-label", nombre);
      return b;
    }),
  );
}

/** «/sqrt» en vez de «\sqrt». Solo se propone: en «1/pi» la barra puede ser una división. */
export function conBarraNormal(texto: string): string[] {
  return [...new Set([...texto.matchAll(/\/([A-Za-z]{2,})/g)].map((m) => m[1]!).filter((x) => ORDENES.has(x)))];
}

export function barraInvertida(caja: HTMLTextAreaElement): HTMLElement[] {
  return conBarraNormal(caja.value).map((orden) =>
    h(
      "p",
      {},
      "En LaTeX las órdenes empiezan por \\. ",
      boton(`Cambiar /${orden} por \\${orden}`, () => {
        caja.value = caja.value.replace(new RegExp(`/${orden}(?![A-Za-z])`, "g"), () => `\\${orden}`);
        caja.focus();
        caja.dispatchEvent(new Event("input"));
      }, "enlace"),
    ),
  );
}
