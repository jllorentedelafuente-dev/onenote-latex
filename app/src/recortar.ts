/** Elegir con el dedo qué parte de un dibujo se copia al PDF. */
import type { Recorte, Trazo } from "./datos";
import { boton, h, MARGEN_TINTA, tinta } from "./dom";

const MINIMO = 0.06; // parte del ancho o del alto por debajo de la cual no se deja encoger
const ESQUINAS = [
  ["Esquina de arriba a la izquierda", 0, 1],
  ["Esquina de arriba a la derecha", 2, 1],
  ["Esquina de abajo a la izquierda", 0, 3],
  ["Esquina de abajo a la derecha", 2, 3],
] as const;

export function recortar(
  trazos: Trazo[],
  inicial: Recorte | null | undefined,
  alCambiar: () => void,
  ayuda = "Arrastra las esquinas para recortar. Lo que quede fuera no saldrá en el PDF.",
  conEntero = true,
): { elemento: HTMLElement; valor(): Recorte | null } {
  let [x0, y0, x1, y1] = [Infinity, Infinity, -Infinity, -Infinity];
  for (const [x, y] of trazos.flatMap((t) => t.puntos)) {
    [x0, y0, x1, y1] = [Math.min(x0, x), Math.min(y0, y), Math.max(x1, x), Math.max(y1, y)];
  }
  const [ancho, alto] = [x1 - x0 + 2 * MARGEN_TINTA, y1 - y0 + 2 * MARGEN_TINTA];
  const medidas = [ancho, alto, ancho, alto];
  // en partes del dibujo, de 0 a 1, para que valga con cualquier tamaño de pantalla
  let marco = inicial ? inicial.map((v, i) => (v + MARGEN_TINTA) / medidas[i]!) : [0, 0, 1, 1];

  const caja = h("div", { class: "marco-recorte" });
  const lienzo = h("div", { class: "lienzo" }, tinta(trazos, "Tinta original"), caja);
  // ampliado hasta llenar el sitio: en una tinta pequeña las esquinas quedarían juntas para el dedo
  lienzo.style.width = `min(100%, ${(38 * ancho) / alto}vh)`;
  const entero = boton("Usar entero", () => ((marco = [0, 0, 1, 1]), pintar(), alCambiar()), "enlace");
  const elemento = h(
    "div",
    { class: "recorte" },
    h("div", { class: "papel" }, lienzo),
    h("div", { class: "recorte-pie" }, h("small", {}, ayuda), conEntero && entero),
  );

  function pintar(): void {
    const [izquierda, arriba, derecha, abajo] = marco as Recorte;
    caja.style.left = `${izquierda * 100}%`;
    caja.style.top = `${arriba * 100}%`;
    caja.style.width = `${(derecha - izquierda) * 100}%`;
    caja.style.height = `${(abajo - arriba) * 100}%`;
    entero.disabled = valor() === null;
  }

  function valor(): Recorte | null {
    if (!trazos.length || marco.every((v, i) => Math.abs(v - (i < 2 ? 0 : 1)) < 0.002)) return null;
    return marco.map((v, i) => Math.round(v * medidas[i]! - MARGEN_TINTA)) as Recorte;
  }

  /** Mueve los lados indicados sin salirse ni cruzarse. */
  function mover(desde: number[], lados: readonly number[], dx: number, dy: number): void {
    const nuevo = [...desde];
    if (lados.length === 4) {
      const [mx, my] = [Math.max(-desde[0]!, Math.min(1 - desde[2]!, dx)), Math.max(-desde[1]!, Math.min(1 - desde[3]!, dy))];
      marco = desde.map((v, i) => v + (i % 2 ? my : mx));
    } else {
      for (const i of lados) {
        const v = desde[i]! + (i % 2 ? dy : dx);
        nuevo[i] = i < 2 ? Math.max(0, Math.min(desde[i + 2]! - MINIMO, v)) : Math.min(1, Math.max(desde[i - 2]! + MINIMO, v));
      }
      marco = nuevo;
    }
    pintar();
  }

  function arrastrable(e: HTMLElement, lados: readonly number[]): void {
    let origen: { x: number; y: number; marco: number[] } | null = null;
    e.addEventListener("pointerdown", (ev) => {
      ev.stopPropagation();
      e.setPointerCapture(ev.pointerId);
      origen = { x: ev.clientX, y: ev.clientY, marco };
    });
    e.addEventListener("pointermove", (ev) => {
      if (!origen) return;
      const r = lienzo.getBoundingClientRect();
      mover(origen.marco, lados, (ev.clientX - origen.x) / r.width, (ev.clientY - origen.y) / r.height);
    });
    const soltar = () => {
      if (origen) alCambiar();
      origen = null;
    };
    e.addEventListener("pointerup", soltar);
    e.addEventListener("pointercancel", soltar);
  }

  arrastrable(caja, [0, 1, 2, 3]);
  for (const [nombre, x, y] of ESQUINAS) {
    const asa = h("button", { type: "button", class: `esquina ${x ? "derecha" : ""} ${y === 3 ? "abajo" : ""}`, "aria-label": nombre });
    arrastrable(asa, [x, y]);
    asa.addEventListener("keydown", (ev) => {
      const paso = { ArrowLeft: [-0.02, 0], ArrowRight: [0.02, 0], ArrowUp: [0, -0.02], ArrowDown: [0, 0.02] }[ev.key];
      if (!paso) return;
      ev.preventDefault();
      mover(marco, [x, y], paso[0]!, paso[1]!);
      alCambiar();
    });
    caja.append(asa);
  }
  pintar();
  return { elemento, valor };
}
