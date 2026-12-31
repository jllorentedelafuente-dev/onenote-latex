import { afterEach, expect, test, vi } from "vitest";
import { CuadernoNoValido, nombreDeCuaderno, OneDrive } from "../src/almacen";
import type { Sesion } from "../src/sesion";

const sesion = { permiso: async () => "permiso" } as unknown as Sesion;
const responder = (datos: unknown, status = 200) => {
  const red = vi.fn(async (_url: string, _opciones?: RequestInit) => new Response(JSON.stringify(datos), { status }));
  vi.stubGlobal("fetch", red);
  return red;
};
afterEach(() => vi.unstubAllGlobals());

test("el nombre del cuaderno se conserva, sin lo que OneDrive no admite", () => {
  const de = (name: string, size = 1) => nombreDeCuaderno({ name, size });
  expect(de("Física I.goodnotes")).toBe("Física I.goodnotes");
  expect(de("a/b:c*?.GOODNOTES")).toBe("a b c.goodnotes");
  expect(de("...goodnotes")).toBe("Cuaderno.goodnotes");
  expect(() => de("apuntes.pdf")).toThrow(CuadernoNoValido);
  expect(() => de("grande.goodnotes", 300_000_000)).toThrow("250 MB");
});

test("se sube a la carpeta que mira la sincronización, con el nombre codificado", async () => {
  const red = responder({}, 201);
  const archivo = new File(["x"], "50% de C#.goodnotes");
  await new OneDrive(sesion).subirCuaderno(archivo);
  const [url, opciones] = red.mock.calls[0]!;
  expect(url).toBe(
    "https://graph.microsoft.com/v1.0/me/drive/special/approot:/goodnotes/50%25%20de%20C%23.goodnotes:/content",
  );
  expect(opciones).toMatchObject({ method: "PUT", body: archivo });
});

test("la carpeta se enseña como se ve en OneDrive", async () => {
  responder({ name: "Apuntes", parentReference: { path: "/drive/root:/Aplicaciones%20m%C3%ADas" } });
  expect(await new OneDrive(sesion).carpetaDeCuadernos()).toBe("Aplicaciones mías/Apuntes/goodnotes");
  responder({ name: "Apuntes" });
  expect(await new OneDrive(sesion).carpetaDeCuadernos()).toBe("Apuntes/goodnotes");
});
