import { expect, test } from "vitest";
import { normalizar } from "../src/texto";

test("la búsqueda ignora mayúsculas y tildes, compuestas o no", () => {
  expect(normalizar("Práctica Óptica")).toBe("practica optica");
  expect(normalizar("Pra\u0301ctica")).toBe(normalizar("PRÁCTICA"));
});
