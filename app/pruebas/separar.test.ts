import { expect, test } from "vitest";
import type { Elemento, Trazo } from "../src/datos";
import { juntar, marcoInicial, repartir, separar } from "../src/separar";

const trazo = (...puntos: [number, number][]): Trazo => ({ puntos, color: "#000000", grosor: 37 });
const letra = (x: number, y = 1000) => trazo([x, y], [x + 100, y + 200]);
const grande = trazo([3000, 200], [5000, 200], [5000, 2000], [3000, 200]);
const etiqueta = letra(4500, 700);
const e: Elemento = {
  tipo: "formula", texto: "ab", confianza: 0.4, otra: "ac", color: "", trazos: [letra(0), grande, letra(300), etiqueta],
};

test("el marco empieza en el dibujo y se lleva sus etiquetas", () => {
  expect(repartir(e.trazos, marcoInicial(e.trazos))).toEqual({ dibujo: [grande, etiqueta], texto: [letra(0), letra(300)] });
  expect(repartir(e.trazos, null).texto).toEqual([]);
});

test("se separa en texto y dibujo sin perder trazos, y se puede deshacer", () => {
  const [texto, dibujo] = separar(e, marcoInicial(e.trazos), "sea $a$");
  expect([texto!.tipo, texto!.texto, texto!.antes, texto!.revisado]).toEqual(["frase", "sea $a$", "ab", true]);
  expect([dibujo!.tipo, dibujo!.texto, dibujo!.antes, dibujo!.trazos.length]).toEqual(["dibujo", "", undefined, 2]);
  const otro = { ...e, texto: "x" };
  const [junta, resto] = juntar([texto!, dibujo!, otro], texto!.separado!);
  expect([junta!.trazos.length, junta!.texto, junta!.separado]).toEqual([4, "sea $a$", undefined]);
  expect(resto).toBe(otro);
});

test("se guardan en el orden en que se leen", () => {
  const tipos = (trazos: Trazo[]) => separar({ ...e, trazos }, marcoInicial(trazos), "a").map((x) => x.tipo);
  expect(tipos([grande, letra(7000)])).toEqual(["dibujo", "frase"]);
  expect(tipos([grande, letra(3000, 4000)])).toEqual(["dibujo", "frase"]);
  expect(tipos([grande, letra(4000, -900)])).toEqual(["frase", "dibujo"]);
});
