import { expect, test } from "vitest";
import { marcar, piezas } from "../src/diferencias";
import { dibujar } from "../src/formula";
import type { Tipo } from "../src/datos";

async function rojo(tipo: Tipo, a: string, b: string): Promise<[string, string]> {
  const sitios = await Promise.all([a, b].map(async (t) => {
    const s = document.createElement("div");
    await dibujar(s, tipo, t);
    return s;
  }));
  const texto = sitios.map((s) => s.textContent);
  marcar(piezas(sitios[0]!), piezas(sitios[1]!));
  expect(sitios.map((s) => s.textContent)).toEqual(texto); // marcar no cambia lo escrito
  return sitios.map((s) => [...s.querySelectorAll(".distinto")].map((e) => e.textContent || "—").join(" ")) as [string, string];
}

test.each<[Tipo, string, string, string, string]>([
  ["formula", "z=y+5", "z=y+3", "5", "3"],
  ["formula", "x^{2}+1", "x_{2}+1", "2", "2"],
  ["formula", "x^{2}", "x2", "2", "2"],
  ["formula", "a_{1}^{2}", "a^{2}", "1", ""],
  ["formula", String.raw`\frac{a}{b}+c`, String.raw`\frac{b}{b}+c`, "a", "b"],
  ["formula", String.raw`\cancel{x}`, "x", "—", ""],
  ["formula", String.raw`\sin x`, String.raw`\sin x`, "", ""],
  ["formula", String.raw`\textcolor{tintaE71225}{r}`, String.raw`\Gamma`, "r", "Γ"],
  ["frase", "para todo $x>0$", "para toda $x>0$", "todo", "toda"],
])("%s: %s / %s", async (tipo, a, b, enA, enB) => {
  expect(await rojo(tipo, a, b)).toEqual([enA, enB]);
});
