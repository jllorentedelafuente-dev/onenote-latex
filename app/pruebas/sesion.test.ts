import { beforeEach, expect, test, vi } from "vitest";
import { OneDrive, SesionCaducada, SinConexion } from "../src/almacen";
import { Sesion } from "../src/sesion";

const red = vi.fn<typeof fetch>();
const json = (datos: unknown, status = 200) => new Response(JSON.stringify(datos), { status });
const permiso = () => json({ access_token: "permiso", expires_in: 3600, refresh_token: "larga" });
const cuerpo = (n: number) => new URLSearchParams(String(red.mock.calls[n]![1]!.body));

beforeEach(() => {
  localStorage.clear();
  red.mockReset();
  vi.stubGlobal("fetch", red);
  history.replaceState(null, "", "/");
});

async function entrar(): Promise<{ sesion: Sesion; url: URL }> {
  let destino = "";
  const sesion = new Sesion("app-1", (url) => (destino = url));
  await sesion.entrar();
  return { sesion, url: new URL(destino) };
}

test("pide solo el permiso de su carpeta, en la página de Microsoft y con PKCE", async () => {
  const { url } = await entrar();
  expect(url.origin + url.pathname).toBe("https://login.microsoftonline.com/consumers/oauth2/v2.0/authorize");
  expect(url.searchParams.get("scope")).toBe("https://graph.microsoft.com/Files.ReadWrite.AppFolder offline_access");
  expect(url.href).not.toContain("Notes");
  expect(url.searchParams.get("code_challenge_method")).toBe("S256");
  expect(red).not.toHaveBeenCalled(); // nada antes de entrar
});

test("al volver canjea el código una sola vez y lo quita de la dirección", async () => {
  const { sesion, url } = await entrar();
  history.replaceState(null, "", `/#code=abc&state=${url.searchParams.get("state")}`);
  red.mockImplementation(async () => permiso());
  expect(await sesion.terminar()).toBe("");
  expect(location.hash).toBe("");
  expect(cuerpo(0).get("code")).toBe("abc");
  expect(sesion.abierta).toBe(true);
  expect(await sesion.permiso()).toBe("permiso");
  expect(red).toHaveBeenCalledTimes(1);
});

test("rechaza una respuesta que no ha pedido", async () => {
  const { sesion } = await entrar();
  history.replaceState(null, "", "/#code=abc&state=otro");
  expect(await sesion.terminar()).toMatch(/no vale/);
  expect(red).not.toHaveBeenCalled();
  expect(sesion.abierta).toBe(false);
});

test("si caduca avisa, pero no olvida que hay algo guardado; al cerrar sesión lo borra todo", async () => {
  localStorage.setItem("apuntes.credencial", "vieja");
  localStorage.setItem("apuntes.dentro", "si");
  red.mockImplementation(async () => json({ error: "invalid_grant" }, 400));
  const sesion = new Sesion("app-1");
  await expect(sesion.permiso()).rejects.toBeInstanceOf(SesionCaducada);
  expect(localStorage.getItem("apuntes.credencial")).toBeNull();
  expect(sesion.abierta).toBe(true);
  sesion.cerrar();
  expect(localStorage.length).toBe(0);
});

test("sin red no se pierde la sesión", async () => {
  localStorage.setItem("apuntes.credencial", "larga");
  red.mockRejectedValue(new TypeError("sin red"));
  await expect(new Sesion("app-1").permiso()).rejects.toBeInstanceOf(SinConexion);
  expect(localStorage.getItem("apuntes.credencial")).toBe("larga");
});

test("OneDrive: el permiso solo viaja a Graph, y varias descargas lo renuevan una vez", async () => {
  localStorage.setItem("apuntes.credencial", "larga");
  red.mockImplementation(async (url) => {
    const u = String(url);
    if (u.endsWith("/token")) return permiso();
    if (u.startsWith("https://graph.microsoft.com/")) return json({ "@microsoft.graph.downloadUrl": "https://x.files.1drv.com/f" });
    return new Response("hola");
  });
  const almacen = new OneDrive(new Sesion("app-1"));
  await Promise.all([almacen.leer("indice.json"), almacen.leer("estado.json")]);
  const llamadas = red.mock.calls.map(([url, o]) => ({ url: String(url), con: JSON.stringify(o?.headers ?? {}) }));
  expect(llamadas.filter((l) => l.url.endsWith("/token"))).toHaveLength(1);
  for (const l of llamadas) expect(l.con.includes("permiso")).toBe(l.url.startsWith("https://graph.microsoft.com/"));
  await expect(almacen.leer("../otra")).rejects.toThrow("Ruta");
});

test("un fallo dice dónde ha sido, sin nombres ni direcciones", async () => {
  localStorage.setItem("apuntes.credencial", "larga");
  const nube = new OneDrive(new Sesion("app-1"));
  red.mockResolvedValueOnce(permiso()).mockResolvedValueOnce(json({ error: { code: "accessDenied", message: "privado" } }, 403));
  await expect(nube.leer("indice.json")).rejects.toMatchObject({ donde: "graph 403 accessDenied" });
  red.mockResolvedValueOnce(json({ id: "1" }));
  await expect(nube.leer("indice.json")).rejects.toMatchObject({ donde: "sin dirección" });
});
