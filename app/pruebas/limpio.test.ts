import { PDFDocument, StandardFonts } from "pdf-lib";
import { expect, test } from "vitest";
import { pdfLimpio, quitarMarcas, texLimpio } from "../src/limpio";

const MARCA = "0.9 0.45 0 rg 0.9 0.45 0 RG\n/F48 10.9091 Tf [12093(?)]TJ\n0 g 0 G\n";

test("quita la marca y deja su hueco, sin tocar otras interrogaciones", () => {
  const texto = `BT /F8 10 Tf [(\\277Y ahora?)]TJ [(?)]TJ\n${MARCA}/F52 10.9 Tf [-14883(z)]TJ ET`;
  const limpio = quitarMarcas(texto, () => 543.1);
  expect(limpio).toContain("[12093 -543.1 ]TJ\n0 g 0 G\n/F52 10.9 Tf [-14883(z)]TJ");
  expect(limpio).toContain("[(\\277Y ahora?)]TJ [(?)]TJ");
  expect(quitarMarcas(MARCA + MARCA, () => 500)).not.toContain("(?)");
});

test("si la letra no se repite, usa la última elegida", () => {
  const pedidas: string[] = [];
  const texto = `/F47 10 Tf [(a)]TJ/F48 10.9 Tf [(P1)]TJ ET\n${MARCA.replace("/F48 10.9091 Tf", "")}`;
  expect(quitarMarcas(texto, (l) => (pedidas.push(l), 5))).toContain("[12093 -5 ]TJ");
  expect(pedidas).toEqual(["F48"]);
});

test("si la marca cambiara de forma, avisa en vez de exportarla", () => {
  expect(() => quitarMarcas(MARCA.replace("(?)", "<3F>"), () => 500)).toThrow("marcas");
});

test("un PDF sin marcas se comparte tal cual", async () => {
  const d = await PDFDocument.create();
  const letra = await d.embedFont(StandardFonts.Helvetica);
  d.addPage().drawText("hola?", { font: letra });
  const pdf = await d.save();
  expect(await pdfLimpio(pdf)).toBe(pdf);
});

test("el LaTeX exportado tampoco las lleva, pero conserva la definición", () => {
  const tex = "\\newcommand{\\duda}{x}\n\\begin{document}\n\\duda $y$\\par";
  const limpio = new TextDecoder().decode(texLimpio(new TextEncoder().encode(tex)));
  expect(limpio).toBe("\\newcommand{\\duda}{x}\n\\begin{document}\n$y$\\par");
});
