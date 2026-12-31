type Hijo = Node | string | false | null | undefined;

interface Propiedades {
  class?: string;
  onclick?: (e: MouseEvent) => void;
  [atributo: string]: unknown;
}

/** Crea un elemento. Los textos se ponen siempre como texto, nunca como HTML. */
export function h<K extends keyof HTMLElementTagNameMap>(
  nombre: K,
  propiedades: Propiedades = {},
  ...hijos: Hijo[]
): HTMLElementTagNameMap[K] {
  const e = document.createElement(nombre);
  for (const [k, v] of Object.entries(propiedades)) {
    if (v === undefined || v === false || v === null) continue;
    if (k.startsWith("on")) e.addEventListener(k.slice(2), v as EventListener);
    else e.setAttribute(k, v === true ? "" : String(v));
  }
  e.append(...hijos.filter((x): x is Node | string => x !== false && x !== null && x !== undefined));
  return e;
}

const SVG = "http://www.w3.org/2000/svg";

const ICONOS: Record<string, string> = {
  menu: "M4 6h16M4 12h16M4 18h16",
  buscar: "M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14M16 16l5 5",
  compartir: "M12 15V3m0 0L8 7m4-4 4 4M5 11v9h14v-9",
  mas: "M12 5v14M5 12h14",
  menos: "M5 12h14",
  atras: "M15 5l-7 7 7 7",
  cerrar: "M6 6l12 12M18 6L6 18",
  mover: "M5 9h14M5 15h14",
  bien: "M5 12.5l4.5 4.5L19 7.5",
  sincronizar: "M20 7v5h-5M4 17v-5h5M19 12a7.5 7.5 0 0 0-13-4M5 12a7.5 7.5 0 0 0 13 4",
  carpeta: "M3 6h6l2 2h10v11H3z",
  papelera: "M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13",
};

export function icono(nombre: keyof typeof ICONOS & string): SVGElement {
  const svg = document.createElementNS(SVG, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("class", "icono");
  const trazo = document.createElementNS(SVG, "path");
  trazo.setAttribute("d", ICONOS[nombre]!);
  svg.append(trazo);
  return svg;
}

export function boton(texto: string, alPulsar: (e: MouseEvent) => void, clase = "", dibujo = ""): HTMLButtonElement {
  return h("button", { type: "button", class: clase, onclick: alPulsar }, dibujo && icono(dibujo), texto);
}

/** Un botón que solo enseña un dibujo; el nombre lo lee VoiceOver. */
export function botonIcono(nombre: string, dibujo: string, alPulsar: (e: MouseEvent) => void): HTMLButtonElement {
  return h("button", { type: "button", class: "solo-icono", "aria-label": nombre, onclick: alPulsar }, icono(dibujo));
}

export const MARGEN_TINTA = 120;

/** La tinta original. Los datos vienen de OneDrive: solo se usan como números y colores comprobados. */
export function tinta(trazos: { puntos: [number, number][]; color: string; grosor: number }[], nombre: string, recorte?: number[] | null): SVGElement {
  const svg = document.createElementNS(SVG, "svg");
  svg.setAttribute("class", "tinta");
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", nombre);
  let [x0, y0, x1, y1] = [Infinity, Infinity, -Infinity, -Infinity];
  for (const t of trazos) {
    for (const [x, y] of t.puntos) {
      [x0, y0, x1, y1] = [Math.min(x0, x), Math.min(y0, y), Math.max(x1, x), Math.max(y1, y)];
    }
    const linea = document.createElementNS(SVG, "polyline");
    const puntos = t.puntos.length > 1 ? t.puntos : [...t.puntos, ...t.puntos];
    linea.setAttribute("points", puntos.map(([x, y]) => `${Number(x)},${Number(y)}`).join(" "));
    linea.setAttribute("stroke", /^#[0-9A-F]{6}$/.test(t.color) ? t.color : "#000000");
    linea.setAttribute("stroke-width", String(Number(t.grosor) || 37));
    svg.append(linea);
  }
  if (!trazos.length) return svg;
  const m = recorte ? 0 : MARGEN_TINTA;
  if (recorte) [x0, y0, x1, y1] = [x0 + recorte[0]!, y0 + recorte[1]!, x0 + recorte[2]!, y0 + recorte[3]!];
  const [ancho, alto] = [x1 - x0 + 2 * m, y1 - y0 + 2 * m];
  svg.setAttribute("viewBox", `${x0 - m} ${y0 - m} ${ancho} ${alto}`);
  svg.setAttribute("width", String(Math.round(ancho / 14))); // a la medida en que se escribe
  svg.setAttribute("height", String(Math.round(alto / 14)));
  return svg;
}
