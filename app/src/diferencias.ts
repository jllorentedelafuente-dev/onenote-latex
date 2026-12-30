/** Marca en qué se diferencian dos lecturas ya dibujadas: símbolo a símbolo en las fórmulas, palabra a palabra en el texto. */

interface Pieza {
  clave: string;
  en: Element;
}

const RAYAS = ".frac-line, .overline-line, .underline-line, svg";

/** Dónde está: «2» como exponente, como subíndice o en un denominador no es el mismo «2». */
function lugar(e: Element, raiz: Element): string {
  const salida: string[] = [];
  for (let a: Element | null = e; a && a !== raiz; a = a.parentElement) {
    const caja = a.parentElement;
    if (!caja?.classList.contains("vlist")) continue;
    const de = caja.closest(".msupsub, .mfrac, .mtable");
    if (!de || de.classList.contains("mtable") || de.querySelector(".vlist") !== caja) continue;
    const i = [...caja.children].indexOf(a);
    if (de.classList.contains("mfrac")) salida.push(`f${i}`);
    else salida.push(caja.closest(".vlist-t2") && de.contains(caja.closest(".vlist-t2")) && i === 0 ? "sub" : "sup");
  }
  return salida.join();
}

/** Separa lo dibujado en piezas que se pueden marcar una a una. */
export function piezas(raiz: Element): Pieza[] {
  const salida: Pieza[] = [];
  const recorrer = (nodo: Node, formula: boolean) => {
    if (nodo instanceof Element) {
      if (nodo.classList.contains("katex-mathml")) return;
      if (nodo.matches(RAYAS)) {
        const clase = nodo instanceof SVGElement ? "svg" : nodo.classList[0]!;
        return void salida.push({ clave: `${clase} ${lugar(nodo, raiz)}`, en: nodo });
      }
      for (const hijo of [...nodo.childNodes]) recorrer(hijo, formula || nodo.classList.contains("katex-html"));
      return;
    }
    const texto = nodo.textContent ?? "";
    const trozos = formula ? [...texto] : texto.split(/(\s+)/);
    const nuevos = trozos.filter(Boolean).map((t) => {
      if (/^[\s\u200b\u2060]*$/.test(t)) return document.createTextNode(t);
      const en = document.createElement("span");
      en.textContent = t;
      salida.push({ clave: t, en });
      return en;
    });
    const desde = salida.length - nuevos.filter((n) => n instanceof Element).length;
    (nodo as ChildNode).replaceWith(...nuevos);
    for (const p of salida.slice(desde)) p.clave += ` ${lugar(p.en, raiz)}`;
  };
  recorrer(raiz, false);
  return salida;
}

/** Marca en las dos lo que no tienen en común. */
export function marcar(a: Pieza[], b: Pieza[]): void {
  const largo = Array.from({ length: a.length + 1 }, () => new Uint16Array(b.length + 1));
  for (let i = a.length - 1; i >= 0; i--) {
    for (let j = b.length - 1; j >= 0; j--) {
      largo[i]![j] =
        a[i]!.clave === b[j]!.clave ? largo[i + 1]![j + 1]! + 1 : Math.max(largo[i + 1]![j]!, largo[i]![j + 1]!);
    }
  }
  for (const p of [...a, ...b]) p.en.classList.add("distinto");
  for (let i = 0, j = 0; i < a.length && j < b.length; ) {
    if (a[i]!.clave === b[j]!.clave) {
      a[i++]!.en.classList.remove("distinto");
      b[j++]!.en.classList.remove("distinto");
    } else if (largo[i + 1]![j]! >= largo[i]![j + 1]!) i++;
    else j++;
  }
}
