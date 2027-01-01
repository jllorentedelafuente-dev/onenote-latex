import { expect, test } from "vitest";
import { dibujar, dudoso, LatexNoValido, problema } from "../src/formula";
import { MACROS, ORDENES } from "../src/ordenes";

test("explica qué está mal", () => {
  const casos: [string, RegExp][] = [
    ["", /vacío/], [String.raw`\input{x}`, /\\input/], [String.raw`\frac{a}{b`, /cerrar/], ["a}", /Sobra/],
    [String.raw`\left(a`, /right/], [String.raw`\begin{cases}a`, /end\{cases\}/], ["a%b", /%/], ["año", /ñ/],
    [String.raw`\begin{document}\end{document}`, /entorno/],
  ];
  for (const [latex, motivo] of casos) expect(problema("formula", latex)).toMatch(motivo);
  expect(problema("frase", "si $x")).toMatch(/\$/);
  expect(problema("frase", String.raw`si $\write$ no`)).toMatch(/write/);
});

test("acepta y dibuja lo que se usa en los apuntes", async () => {
  const buenas = [
    String.raw`a_{0}^{\cancel{3}2}`, String.raw`\textcolor{tintaE71225}{r+2}`, String.raw`\overset{L}{\nrightarrow}`,
    String.raw`f(x)=\begin{cases}x & \text{si } x\geq 0\\ 0 & \text{ñ}\end{cases}`,
    String.raw`\lim_{x\to 0}\frac{\partial^{2}f}{\partial x^{2}}`,
  ];
  const sitio = document.createElement("div");
  for (const latex of buenas) {
    expect(problema("formula", latex)).toBe("");
    await dibujar(sitio, "formula", latex);
    expect(sitio.querySelector(".katex")).not.toBeNull();
  }
  await dibujar(sitio, "frase", "para <b>todo</b> $x$");
  expect(sitio.querySelector("b")).toBeNull();
  expect(sitio.textContent).toContain("para <b>todo</b>");
});

test("lo que no se puede representar no llega a sustituir lo anterior", async () => {
  const sitio = document.createElement("div");
  sitio.textContent = "antes";
  await expect(dibujar(sitio, "formula", String.raw`\frac{a}`)).rejects.toBeInstanceOf(LatexNoValido);
  expect(sitio.textContent).toBe("antes");
});

test("KaTeX conoce casi todas las órdenes admitidas", async () => {
  const { default: katex } = await import("katex");
  const estructura = /^(begin|end|hline|limits|nolimits|left|right|not|substack|rm|bf|[bB]igg?[lr]?)$/;
  const desconocidas = [...ORDENES].filter((o) => {
    if (estructura.test(o)) return false;
    return ["", "{a}", "{a}{b}"].every((resto) => {
      try {
        katex.renderToString(`\\${o}${resto}`, { throwOnError: true, strict: false, macros: { ...MACROS } });
        return false;
      } catch {
        return true;
      }
    });
  });
  expect(desconocidas).toEqual([]);
});

test("misma regla de duda que en el margen del PDF", () => {
  const e = { tipo: "formula" as const, texto: "a", confianza: 1, otra: "", color: "", trazos: [] };
  expect(dudoso(e)).toBe(false);
  expect(dudoso({ ...e, confianza: 0.8 })).toBe(true);
  expect(dudoso({ ...e, texto: "" })).toBe(true);
  expect(dudoso({ ...e, tipo: "dibujo", texto: "" })).toBe(false);
});
