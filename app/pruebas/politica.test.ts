import { readdirSync, readFileSync } from "node:fs";
import { expect, test } from "vitest";
import { icono } from "../herramientas/icono";
import { POLITICA, trabajador } from "../herramientas/instalable";

test("la política de contenido no deja ejecutar ni pedir nada ajeno", () => {
  expect(POLITICA).toContain("default-src 'none'");
  expect(POLITICA).not.toMatch(/unsafe|data:|\s\*(\s|;)/);
  const conexiones = /connect-src ([^;]*)/.exec(POLITICA)![1]!.split(" ").slice(1);
  for (const c of conexiones) expect(new URL(c.replace("*", "x")).hostname).toMatch(/(microsoft|microsoftonline|1drv|microsoftpersonalcontent)\.com$/);
});

test("el código no inserta HTML ni ejecuta textos", () => {
  for (const f of readdirSync("src")) {
    expect(readFileSync(`src/${f}`, "utf8"), f).not.toMatch(/innerHTML|outerHTML|insertAdjacentHTML|document\.write|eval\(|new Function/);
  }
});

test("el icono es un PNG del tamaño pedido", () => {
  const png = icono(180);
  expect(png.subarray(1, 4).toString()).toBe("PNG");
  expect(png.readUInt32BE(16)).toBe(180);
});

test("el programa que guarda la app para usarla sin conexión se puede ejecutar", () => {
  const codigo = trabajador(["./", "assets/index-a_B-1.js"], "v1");
  expect(() => new Function("self", "caches", codigo)).not.toThrow();
  const patron = /= pagina && (\/.+\/)\.exec/.exec(codigo)![1]!;
  expect(new RegExp(patron.slice(1, -1)).test('src="./assets/index-a_B-1.js"')).toBe(true);
  expect(codigo).toContain('cache: "reload"'); // sin esto se mezclan dos versiones y queda en blanco
});
