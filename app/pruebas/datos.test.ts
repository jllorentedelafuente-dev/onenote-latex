import { describe, expect, test } from "vitest";
import { avisos, DIA, guias, hace } from "../src/avisos";
import { actividad, arbol, buscar, correccionPendiente, corregir, enOrden, situacion, vigente, type Elemento, type Estado, type Pagina } from "../src/datos";

const pagina = (cambios: Partial<Pagina>): Pagina => ({
  id: "a", titulo: "Práctica de óptica", ruta: ["Física", "Óptica"], creada: 1, cambio: 0, version: "v1",
  correcciones: "", estado: "hecha", dudas: 0, eliminada: false, ...cambios,
});
const AHORA = 1_800_000_000;
const estado = (cambios: Partial<Estado>): Estado => ({
  paginas: {}, ultima: AHORA - 60, espera_hasta: 0, aviso: "", secciones_omitidas: 0, caducan: {}, ...cambios,
});

describe("biblioteca", () => {
  test("la jerarquía es la de OneNote y «Eliminados» va al final", () => {
    const raiz = arbol([
      pagina({ ruta: ["Eliminados", "Física", "Óptica"] }),
      pagina({ ruta: ["Física", "Curso 10", "Óptica"] }),
      pagina({ ruta: ["Física", "Curso 2", "Óptica"] }),
      pagina({ ruta: ["Zoología", "Aves"] }),
    ]);
    expect(raiz.ramas.map((r) => r.nombre)).toEqual(["Física", "Zoología", "Eliminados"]);
    expect(raiz.ramas[0]!.ramas.map((r) => r.nombre)).toEqual(["Curso 2", "Curso 10"]);
    expect(raiz.ramas[0]!.ramas[0]!.ramas[0]!.paginas).toHaveLength(1);
  });

  test("un cuaderno de GoodNotes va por número de página y lo demás por fecha", () => {
    const n = (k: number, ruta: string[]) => pagina({ titulo: `A, página ${k}`, creada: k, ruta });
    const titulos = (ruta: string[]) => enOrden([n(10, ruta), n(2, ruta), n(1, ruta)]).map((p) => p.creada);
    expect(titulos(["GoodNotes", "A"])).toEqual([1, 2, 10]);
    expect(titulos(["Física", "A"])).toEqual([10, 2, 1]);
  });

  test("buscar «practica» encuentra «Práctica de óptica»", () => {
    const todas = [pagina({}), pagina({ titulo: "Lentes" })];
    expect(buscar(todas, "practica").map((p) => p.titulo)).toEqual(["Práctica de óptica"]);
    expect(buscar(todas, "OPTI pract")).toHaveLength(1);
    expect(buscar(todas, "nada")).toHaveLength(0);
  });

  test("una corrección está pendiente hasta que el PDF la incluye", () => {
    expect(correccionPendiente(pagina({}), {})).toBe(false);
    expect(correccionPendiente(pagina({ correcciones: "c1" }), { a: "c2" })).toBe(true);
    expect(correccionPendiente(pagina({ correcciones: "c2" }), { a: "c2" })).toBe(false);
    expect(correccionPendiente(pagina({ eliminada: true }), { a: "c2" })).toBe(false);
  });

  test("cada página dice cómo está", () => {
    expect(situacion(pagina({ dudas: 2 }), null)).toBe("2 dudas");
    expect(situacion(pagina({ estado: "omitida" }), null)).toBe("Sin tinta");
    expect(situacion(pagina({ estado: "error" }), estado({ paginas: { a: { error: 20 } } }))).toContain("tinta");
  });
});

describe("avisos", () => {
  test("sin nada que decir no hay avisos", () => {
    expect(avisos(estado({ caducan: { microsoft: AHORA + 15 * DIA } }), AHORA)).toEqual([]);
  });

  test("más de 24 horas sin sincronizar: qué hacer", () => {
    const [aviso] = avisos(estado({ ultima: AHORA - DIA - 1 }), AHORA);
    expect(aviso!.titulo).toContain("parada");
    expect(aviso!.texto).toContain("Enable workflow");
    expect(aviso!.guia).toMatch(/^https:\/\/github\.com\//);
  });

  test("caducidad a menos de 14 días", () => {
    const titulos = (dias: number) => avisos(estado({ caducan: { claude: AHORA + dias * DIA } }), AHORA).map((a) => a.titulo);
    expect(titulos(13)).toEqual(["Hay que renovar el acceso a Claude"]);
    expect(titulos(-1)).toHaveLength(1);
    expect(titulos(15)).toEqual([]);
  });

  test("en espera dice qué límite es y cuándo se renueva", () => {
    const e = estado({ aviso: "limite", limite: "semanal", espera_hasta: AHORA + 3600 });
    expect(avisos(e, AHORA)[0]!.texto).toMatch(/80 % del límite semanal.*renueva el \S+/);
    expect(avisos(e, AHORA + 7200)).toEqual([]);
  });

  test("cuadernos de GoodNotes que no se abren", () => {
    expect(avisos(estado({ cuadernos_ilegibles: 0 }), AHORA)).toEqual([]);
    expect(avisos(estado({ cuadernos_ilegibles: 1 }), AHORA)[0]!.titulo).toContain("Un cuaderno de GoodNotes");
    expect(avisos(estado({ cuadernos_ilegibles: 2 }), AHORA)[0]!.titulo).toContain("2 cuadernos");
  });

  test("las guías se buscan en el repositorio de la propia app", () => {
    expect(guias({ hostname: "alguien.github.io", pathname: "/onenote-latex/" })).toBe(
      "https://github.com/alguien/onenote-latex/blob/main/docs/guias",
    );
  });

  test("tiempo transcurrido", () => {
    expect(hace(AHORA - 5, AHORA)).toBe("hace un momento");
    expect(hace(AHORA - 7200, AHORA)).toBe("hace 2 horas");
  });
});

describe("correcciones", () => {
  const e: Elemento = { tipo: "formula", texto: "x=9", confianza: 0.8, otra: "x=4", color: "", trazos: [] };

  test("corregir quita la duda y recuerda lo que se leyó mal al principio", () => {
    const una = corregir(e, "formula", "x=4");
    expect(una).toMatchObject({ texto: "x=4", confianza: 1, otra: "", revisado: true, antes: "x=9" });
    expect(corregir(una, "formula", "x=5").antes).toBe("x=9");
    expect(corregir(e, "formula", "x=9").antes).toBeUndefined();
  });

  test("lo corregido manda sobre lo leído, recuadro a recuadro", () => {
    const [leido, bueno] = [{ nombre: "P5", renglones: [] }, { nombre: "P5", fecha: "hoy", renglones: [] }];
    const c = { formato: 1 as const, recuadros: { h1: bueno } };
    expect(vigente("h1", leido, c)).toBe(bueno);
    expect(vigente("h2", leido, c)).toBe(leido);
  });
});

test("la actividad agrupa por sincronización y ordena lo que espera como lo hará ella", () => {
  const paginas = [
    pagina({ id: "a" }), pagina({ id: "b" }), pagina({ id: "vieja", estado: "pendiente", creada: 2 }),
    pagina({ id: "nueva", estado: "pendiente", creada: 9 }), pagina({ id: "fuera", estado: "pendiente", eliminada: true }),
  ];
  const e = estado({ actividad: [
    { id: "a", hora: 100, leida: true }, { id: "b", hora: 200, leida: false }, { id: "a", hora: 200, leida: true }, { id: "borrada", hora: 200, leida: true },
  ] });
  const { pasadas, espera } = actividad(paginas, e, { a: "c1" });
  expect(pasadas.map((p) => [p.hora, p.hechas.map((x) => [x.pagina.id, x.leida])])).toEqual([[200, [["b", false], ["a", true]]], [100, [["a", true]]]]);
  expect(espera.map((p) => p.id)).toEqual(["a", "nueva", "vieja"]);
  expect(actividad(paginas, null).pasadas).toEqual([]);
});
