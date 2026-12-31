import { expect, test, vi } from "vitest";
import { corregir, type Elemento } from "../src/datos";
import { barraInvertida, conBarraNormal, insertar } from "../src/escribir";
import { recortar } from "../src/recortar";

function caja(valor: string, desde = valor.length, hasta = desde): HTMLTextAreaElement {
  const c = document.createElement("textarea");
  c.value = valor;
  c.setSelectionRange(desde, hasta);
  return c;
}

test("propone la barra buena, sin tocar las divisiones", () => {
  expect(conBarraNormal("/sqrt{2}+/alpha/sqrt3")).toEqual(["sqrt", "alpha"]);
  expect(conBarraNormal("a/b + 1/x + m/s")).toEqual([]);
  const c = caja("/sqrt{2}+/sqrt{3}");
  barraInvertida(c)[0]!.querySelector("button")!.click();
  expect(c.value).toBe(String.raw`\sqrt{2}+\sqrt{3}`);
});

test("las teclas meten la orden en el cursor o alrededor de lo elegido", () => {
  const c = caja("x+y", 2);
  insertar(c, "\\sqrt{", "}", false);
  expect([c.value, c.selectionStart]).toEqual([String.raw`x+\sqrt{}y`, 8]);
  const f = caja("a+b", 0, 3);
  insertar(f, "\\frac{", "}{}", false);
  expect([f.value, f.selectionStart]).toEqual([String.raw`\frac{a+b}{}`, 11]);
  const t = caja("sea ");
  insertar(t, "\\sqrt{", "}", true);
  expect(t.value).toBe(String.raw`sea $\sqrt{}$`);
});

const trazos = [{ puntos: [[1000, 500], [3000, 1500]] as [number, number][], color: "#000000", grosor: 37 }];

test("sin tocarlo no hay recorte; al mover una esquina se mide desde la tinta", () => {
  const cambio = vi.fn();
  const r = recortar(trazos, null, cambio);
  expect(r.valor()).toBeNull();
  const abajo = r.elemento.querySelectorAll<HTMLElement>(".esquina")[3]!;
  for (let i = 0; i < 25; i++) abajo.dispatchEvent(new KeyboardEvent("keydown", { key: "ArrowLeft" }));
  // la mitad del ancho total, 2000 de tinta y 120 de margen a cada lado
  expect(r.valor()).toEqual([-120, -120, 1000, 1120]);
  expect(cambio).toHaveBeenCalledTimes(25);
  expect(recortar(trazos, r.valor(), cambio).valor()).toEqual(r.valor());
  for (let i = 0; i < 99; i++) abajo.dispatchEvent(new KeyboardEvent("keydown", { key: "ArrowLeft" }));
  expect(r.valor()![2]).toBeGreaterThan(r.valor()![0]);
});

test("el recorte solo se guarda en los dibujos", () => {
  const e: Elemento = { tipo: "frase", texto: "ab", confianza: 0.5, otra: "", color: "", trazos };
  expect(corregir(e, "dibujo", "", [0, 0, 9, 9]).recorte).toEqual([0, 0, 9, 9]);
  expect(corregir({ ...e, tipo: "dibujo", recorte: [0, 0, 9, 9] }, "dibujo", "").recorte).toEqual([0, 0, 9, 9]);
  expect(corregir({ ...e, recorte: [0, 0, 9, 9] }, "formula", "x").recorte).toBeNull();
});
