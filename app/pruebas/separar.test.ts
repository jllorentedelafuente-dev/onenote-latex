import { describe, expect, test } from "vitest";
import { corregir, vigente, type Elemento, type Recuadro, type Trazo } from "../src/datos";
import { dudoso } from "../src/formula";
import { juntar, marcoInicial, releer, repartir, separar } from "../src/separar";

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

describe("sin escribir el texto", () => {
  const cuadro = (...elementos: Elemento[]): Recuadro => ({ nombre: "P1", renglones: [{ apartado: "", elementos }] });
  const [texto, dibujo] = separar(e, marcoInicial(e.trazos), null) as [Elemento, Elemento];
  const guardado = JSON.parse(JSON.stringify({ formato: 1, recuadros: { h: cuadro(texto, dibujo) } }));

  test("queda pedido, sin contar como duda ni como revisado", () => {
    expect(texto.leer).toMatch(/^[0-9a-f-]{8,40}$/);
    expect([texto.texto, texto.revisado, texto.antes, dudoso(texto)]).toEqual(["", false, undefined, false]);
    expect([dibujo.leer, dibujo.original, dibujo.revisado]).toEqual([undefined, undefined, true]);
    expect(vigente("h", cuadro(e), guardado, {})).toBe(guardado.recuadros.h);
  });

  test("lo leído ocupa su sitio, se puede corregir y se puede volver a juntar", () => {
    const leido: Elemento = { ...texto, texto: "sea $b$", confianza: 0.8, otra: "sea $6$" };
    delete leido.leer, delete leido.original, delete leido.separado;
    const partes = { [texto.leer!]: cuadro(leido, { ...leido, texto: "y" }) };
    const suyos = vigente("h", cuadro(e), guardado, partes).renglones[0]!.elementos;
    expect(suyos.map((x) => [x.texto, x.tipo, x.leer])).toEqual([["sea $b$", "frase", undefined], ["y", "frase", undefined], ["", "dibujo", undefined]]);
    expect(dudoso(suyos[0]!)).toBe(true);
    const bueno = corregir(suyos[0]!, "frase", "sea $a$");
    expect([bueno.antes, bueno.revisado]).toEqual(["sea $b$", true]);
    expect(juntar([bueno, ...suyos.slice(1)], texto.separado!)).toEqual([e]);
  });

  test("escribirlo a mano antes de que se lea quita la petición", () => {
    expect(corregir(texto, "frase", "hola").leer).toBeUndefined();
  });
});

test("volver a leer pide la tinta entera y lo leído ocupa su sitio", () => {
  const malo: Elemento = { ...e, revisado: true, antes: "q" };
  const pedido = releer(malo);
  expect([pedido.texto, pedido.revisado, pedido.antes, pedido.trazos, dudoso(pedido)]).toEqual(["", false, undefined, e.trazos, false]);
  const cuadro = (x: Elemento): Recuadro => ({ nombre: "P1", renglones: [{ apartado: "", elementos: [x] }] });
  const c = { formato: 1 as const, recuadros: { h: cuadro(pedido) } };
  const leido: Elemento = { ...e, texto: "\\cancel{ab}", confianza: 1, otra: "" };
  expect(vigente("h", cuadro(e), c, {}).renglones[0]!.elementos[0]!.leer).toBe(pedido.leer);
  const [sale] = vigente("h", cuadro(e), c, { [pedido.leer!]: cuadro(leido) }).renglones[0]!.elementos;
  expect([sale!.texto, sale!.leer, sale!.separado]).toEqual(["\\cancel{ab}", undefined, undefined]);
});

test("en un recuadro corregido, lo tachado sigue a la lectura que sí ve el tachado", () => {
  const cuadro = (x: Elemento): Recuadro => ({ nombre: "P1", renglones: [{ apartado: "", elementos: [x] }] });
  const nuevo: Elemento = { ...e, texto: "\\cancel{ab}", confianza: 0.8 };
  for (const viejo of [{ ...e, confianza: 1 }, { ...e, tipo: "dibujo" as const, texto: "", confianza: 1 }]) {
    const ver = (x: Elemento) => vigente("h", cuadro(nuevo), { formato: 1, recuadros: { h: cuadro(x) } }).renglones[0]!.elementos[0]!.texto;
    expect(ver(viejo)).toBe(nuevo.texto);
    expect(ver({ ...viejo, revisado: true })).toBe(viejo.texto);
  }
});

test("lo que un tachado dejó cortado a trozos se ve entero cuando se ha leído entero", () => {
  const [a, b, c] = [letra(0), letra(300), letra(600)];
  const parte = (texto: string, trazos: Trazo[]): Elemento => ({ ...e, texto, trazos, confianza: 1, otra: "" });
  const fila = (...elementos: Elemento[]) => ({ apartado: "", elementos });
  const entero = parte("\\cancel{abc}", [a!, b!, c!]);
  const leido: Recuadro = { nombre: "P1", renglones: [fila(entero)] };
  const ver = (...filas: Recuadro["renglones"]) =>
    vigente("h", leido, { formato: 1, recuadros: { h: { nombre: "P1", renglones: filas } } }).renglones.map((f) => f.elementos.map((x) => x.texto));
  const pedido = { ...parte("", [c!]), leer: "abcdef12-0000-4000-8000-000000000000" };
  expect(ver(fila(parte("a", [a!]), parte("\\cancel{b}", [b!])), fila(pedido))).toEqual([["\\cancel{abc}"]]);
  expect(ver(fila({ ...parte("a", [a!]), revisado: true }, parte("b", [b!]), parte("c", [c!])))).toEqual([["a", "b", "c"]]);
});
