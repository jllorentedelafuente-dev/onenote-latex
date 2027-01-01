import { describe, expect, test } from "vitest";
import { vigente, type Elemento, type Recuadro, type Trazo } from "../src/datos";
import { cambios, repetidas, resolver } from "../src/repetidas";

const duda = (texto: string, otra: string, mas: Partial<Elemento> = {}): Elemento => ({
  tipo: "formula", texto, otra, confianza: 0.8, color: "", trazos: [], ...mas,
});

describe("dudas repetidas", () => {
  test("junta el mismo par en los dos sentidos y pone primero lo más leído", () => {
    const e = [duda("\\theta+1", "0+1"), duda("a=\\theta", "a=0"), duda("0x", "\\theta x"), duda("v", "V")];
    expect(repetidas(e)).toEqual([{ opciones: ["\\theta", "0"], veces: 3, donde: [0, 1, 2] }]);
  });

  test("cuarenta dudas iguales se resuelven con una sola elección", () => {
    const e = Array.from({ length: 40 }, (_, k) => duda(`x_{${k}}=\\theta r`, `x_${k}=\\sigma r`));
    const [d] = repetidas(e);
    expect(d!.veces).toBe(40);
    const hechas = e.map((x) => resolver(x, d!, "\\sigma"));
    expect(hechas.every((x) => x.revisado && x.confianza === 1 && !x.otra)).toBe(true);
    expect(hechas[7]).toMatchObject({ texto: "x_{7}=\\sigma r", antes: "x_{7}=\\theta r" });
    expect(repetidas(hechas)).toEqual([]);
  });

  test("lo que tiene otra duda sigue en duda, pero solo por lo demás", () => {
    const e = [duda("v+a", "V+b"), duda("v", "V")];
    const d = repetidas(e)[0]!;
    const r = resolver(e[0]!, d, "V");
    expect(r).toMatchObject({ texto: "V+a", otra: "V+b", confianza: 0.8 });
    expect(r.revisado).toBeUndefined();
    const falta = duda("v=1", "-V=1");
    expect(resolver(falta, d, "v").revisado).toBeUndefined();
  });

  test("solo cambia el símbolo dudoso, no los iguales que sí coinciden", () => {
    const d = { opciones: ["v", "V"] as [string, string], veces: 2, donde: [0] };
    expect(resolver(duda("v_1+v_2", "v_1+V_2"), d, "V").texto).toBe("v_1+V_2");
  });

  test("se puede poner un tercer símbolo, con el espacio que haga falta", () => {
    const d = { opciones: ["v", "V"] as [string, string], veces: 2, donde: [0] };
    expect(resolver(duda("vt", "Vt"), d, "\\nu")).toMatchObject({ texto: "\\nu t", revisado: true });
    expect(resolver(duda("la v es", "la V es", { tipo: "frase" }), d, "\\nu").texto).toBe("la $\\nu$ es");
    expect(resolver(duda("$v$ sube", "$V$ sube", { tipo: "frase" }), d, "\\nu").texto).toBe("$\\nu$ sube");
  });

  test("llaves, espacios y órdenes gemelas no son diferencias; la estructura no se cambia de golpe", () => {
    expect(cambios("u_{r} \\to \\varphi", "u_r\\rightarrow\\phi")).toEqual({ pares: [], solo: true });
    expect(cambios("x^2", "x_2")).toEqual({ pares: [], solo: false });
    expect(cambios("abcdef", "uvwxyz").pares).toEqual([]);
  });

  test("no toca lo revisado, los dibujos ni lo que no se pudo leer", () => {
    const e = [duda("v", "V", { revisado: true }), duda("", "V"), duda("v", "V", { tipo: "dibujo" })];
    expect(repetidas(e)).toEqual([]);
    const d = { opciones: ["v", "V"] as [string, string], veces: 2, donde: [0] };
    expect(e.map((x) => resolver(x, d, "V"))).toEqual(e);
  });
});

describe("un recuadro corregido sigue a la lectura en lo que no se ha tocado", () => {
  const trazo = (x: number): Trazo => ({ puntos: [[x, 0], [x, 9]], color: "#000000", grosor: 37 });
  const caja = (...elementos: Elemento[]): Recuadro => ({ nombre: "P1", renglones: [{ apartado: "", elementos }] });
  const ver = (guardado: Recuadro, leido: Recuadro) =>
    vigente("h", leido, { formato: 1, recuadros: { h: guardado } }).renglones[0]!.elementos.map((e) => e.texto);

  test("lo que no se pudo leer aparece cuando por fin se lee", () => {
    const sinLeer = duda("", "", { confianza: 0, trazos: [trazo(1), trazo(2)] });
    const mio = duda("z", "", { revisado: true, confianza: 1, trazos: [trazo(3)] });
    const leido = caja(duda("a", "", { confianza: 1, trazos: [trazo(1)] }), duda("b", "c", { trazos: [trazo(2)] }), duda("y", "", { trazos: [trazo(3)] }));
    expect(ver(caja(sinLeer, mio), leido)).toEqual(["a", "b", "z"]);
    expect(ver(caja(sinLeer, mio), caja(sinLeer))).toEqual(["", "z"]);
  });

  test("una duda a medio resolver no se pierde", () => {
    const aMedias = duda("V+a", "V+b", { trazos: [trazo(1)] });
    expect(ver(caja(aMedias), caja(duda("v+a", "V+b", { trazos: [trazo(1)] })))).toEqual(["V+a"]);
    expect(ver(caja(duda("v", "V", { trazos: [trazo(1)] })), caja(duda("v", "", { confianza: 1, trazos: [trazo(1)] })))).toEqual(["v"]);
  });
});
