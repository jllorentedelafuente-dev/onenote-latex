// @vitest-environment node
import { PDFDocument, PDFName } from "pdf-lib";
import { expect, test } from "vitest";
import { unir } from "../src/union";

async function pdf(hojas: number): Promise<Uint8Array> {
  const d = await PDFDocument.create();
  for (let i = 0; i < hojas; i++) d.addPage([595.28, 841.89]);
  return d.save();
}
const parte = async (titulo: string, hojas: number) => ({ titulo, detalle: "Óptica · 3 dic 2026", pdf: await pdf(hojas) });

test("índice, todas las hojas y un enlace a la primera de cada página", async () => {
  const { pdf: junto, hojas } = await unir("Parcial", [await parte("Lentes", 2), await parte("Espejos", 1)]);
  const d = await PDFDocument.load(junto);
  expect([d.getPageCount(), hojas]).toEqual([4, 4]);
  expect(d.getTitle()).toBe("Parcial");
  const enlaces = d.getPage(0).node.Annots()!;
  const destinos = [0, 1].map((i) => String((d.context.lookup(enlaces.get(i)) as never as { get(n: PDFName): { get(i: number): unknown } }).get(PDFName.of("Dest")).get(0)));
  expect(destinos).toEqual([d.getPage(1), d.getPage(3)].map((h) => String(h.ref)));
});

test("títulos con griegas, símbolos raros o larguísimos no lo impiden", async () => {
  const raros = ["Límite ε → 0", "∇×E y 你好 😀", "a".repeat(500), ""];
  const { hojas } = await unir("Σ".repeat(200), await Promise.all(raros.map((t) => parte(t, 1))));
  expect(hojas).toBe(5);
});

test("con muchas páginas el índice ocupa varias hojas", async () => {
  const una = await parte("Tema", 1);
  expect((await unir("Curso", Array.from({ length: 60 }, () => una))).hojas).toBe(63);
});
