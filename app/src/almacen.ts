/** De dónde lee la app: OneDrive o la biblioteca de muestra. Y la copia que queda en el iPad. */
import type { Sesion } from "./sesion";

export interface Almacen {
  leer(ruta: string): Promise<Uint8Array | null>;
  escribir(ruta: string, texto: string): Promise<void>;
  /** Los archivos de una carpeta, sin extensión, con una marca que cambia con su contenido. */
  versiones(carpeta: string): Promise<Record<string, string>>;
  /** Deja un cuaderno donde la sincronización busca los de GoodNotes. */
  subirCuaderno(archivo: File): Promise<void>;
  /** La carpeta de OneDrive donde GoodNotes tiene que dejar sus copias, tal como se escribe allí. */
  carpetaDeCuadernos(): Promise<string>;
}

export class SinConexion extends Error {}
export class SesionCaducada extends Error {}
export class FalloDeMicrosoft extends Error {
  /** `donde` se enseña en el aviso: dice qué ha fallado, sin nombres ni direcciones. */
  constructor(readonly donde: string) {
    super();
  }
}

let bloqueado = "";
globalThis.document?.addEventListener("securitypolicyviolation", (e) => {
  if (e.effectiveDirective === "connect-src") bloqueado = URL.canParse(e.blockedURI) ? new URL(e.blockedURI).hostname : "otro";
});

const APP = "https://graph.microsoft.com/v1.0/me/drive/special/approot";
const RAIZ = `${APP}:/`;
const CUADERNOS = "goodnotes";
const CUADERNO_MAX = 250_000_000; // más no lo admite Microsoft de una vez
const RUTA = /^[a-z0-9]+(?:[-_.][a-z0-9]+)*(?:\/[a-z0-9]+(?:[-_.][a-z0-9]+)*)*$/;

export class CuadernoNoValido extends Error {}

/** El nombre se conserva, porque será el título. Fuera lo que OneDrive no admite. */
export function nombreDeCuaderno(archivo: { name: string; size: number }): string {
  const m = /^(.*)\.goodnotes$/i.exec(archivo.name.normalize("NFC"));
  if (!m) throw new CuadernoNoValido("Ese archivo no es un cuaderno de GoodNotes.");
  if (archivo.size > CUADERNO_MAX) throw new CuadernoNoValido("El cuaderno pasa de 250 MB. Divídelo en GoodNotes.");
  const nombre = m[1]!.replace(/["*:<>?/\\|\p{Cc}]/gu, " ").replace(/\s+/g, " ").replace(/^[\s.~]+|[\s.]+$/g, "").slice(0, 150);
  return `${nombre || "Cuaderno"}.goodnotes`;
}

function comprobar(ruta: string): string {
  if (!RUTA.test(ruta)) throw new Error("Ruta no admitida");
  return ruta;
}

export async function pedir(url: string, opciones?: RequestInit): Promise<Response> {
  try {
    return await fetch(url, { cache: "no-store", credentials: "omit", referrerPolicy: "no-referrer", ...opciones });
  } catch {
    await new Promise((listo) => setTimeout(listo)); // el aviso del bloqueo llega después
    if (bloqueado) throw new FalloDeMicrosoft(`bloqueado ${bloqueado}`);
    throw new SinConexion();
  }
}

export class OneDrive implements Almacen {
  constructor(private sesion: Sesion) {}

  private async graph(url: string, opciones: RequestInit = {}): Promise<Response> {
    for (let vez = 0; ; vez++) {
      const permiso = await this.sesion.permiso(vez > 0);
      const r = await pedir(url, { ...opciones, headers: { Authorization: `Bearer ${permiso}` } });
      if (r.ok || r.status === 404) return r;
      if (r.status === 401 && vez === 0) continue;
      if (r.status === 401) throw new SesionCaducada();
      if ((r.status === 429 || r.status >= 500) && vez < 3) {
        const segundos = Math.min(Number(r.headers.get("Retry-After")) || 2 ** vez, 20);
        await new Promise((listo) => setTimeout(listo, segundos * 1000));
        continue;
      }
      const codigo = await r.json().then((d) => String(d?.error?.code ?? ""), () => "");
      throw new FalloDeMicrosoft(`graph ${r.status} ${codigo.replace(/[^\w.]/g, "").slice(0, 40)}`.trim());
    }
  }

  async leer(ruta: string): Promise<Uint8Array | null> {
    // un navegador no puede seguir la redirección de /content: se pide la dirección y se descarga sin permiso
    // sin $select: con él, algunas cuentas personales no devuelven la dirección
    const r = await this.graph(`${RAIZ}${comprobar(ruta)}`);
    if (r.status === 404) return null;
    const datos = (await r.json()) as Record<string, unknown>;
    const direccion = datos["@microsoft.graph.downloadUrl"] ?? datos["@content.downloadUrl"];
    if (typeof direccion !== "string" || !direccion.startsWith("https://")) throw new FalloDeMicrosoft("sin dirección");
    const archivo = await pedir(direccion);
    if (!archivo.ok) throw new FalloDeMicrosoft(`descarga ${archivo.status}`);
    return new Uint8Array(await archivo.arrayBuffer());
  }

  async escribir(ruta: string, texto: string): Promise<void> {
    const r = await this.graph(`${RAIZ}${comprobar(ruta)}:/content`, { method: "PUT", body: texto });
    if (!r.ok) throw new FalloDeMicrosoft(`guardar ${r.status}`);
  }

  async subirCuaderno(archivo: File): Promise<void> {
    const nombre = encodeURIComponent(nombreDeCuaderno(archivo));
    const r = await this.graph(`${RAIZ}${CUADERNOS}/${nombre}:/content`, { method: "PUT", body: archivo });
    if (!r.ok) throw new FalloDeMicrosoft(`subir ${r.status}`);
  }

  async carpetaDeCuadernos(): Promise<string> {
    const datos = (await (await this.graph(APP)).json()) as { name?: string; parentReference?: { path?: string } };
    const dentro = datos.parentReference?.path?.split("root:")[1] ?? "";
    let encima = dentro;
    try {
      encima = decodeURIComponent(dentro);
    } catch {
      // ya venía sin codificar
    }
    return [...encima.split("/"), datos.name ?? "", CUADERNOS].filter(Boolean).join("/");
  }

  async versiones(carpeta: string): Promise<Record<string, string>> {
    const salida: Record<string, string> = {};
    let url: string | undefined = `${RAIZ}${comprobar(carpeta)}:/children?$select=name,cTag&$top=200`;
    while (url) {
      if (!url.startsWith("https://graph.microsoft.com/")) throw new FalloDeMicrosoft("lista");
      const r = await this.graph(url);
      if (r.status === 404) return {};
      const datos = (await r.json()) as { value: { name: string; cTag?: string }[]; "@odata.nextLink"?: string };
      for (const a of datos.value) if (a.cTag) salida[a.name.replace(/\.json$/, "")] = a.cTag;
      url = datos["@odata.nextLink"];
    }
    return salida;
  }
}

/** Páginas inventadas que vienen con la app. Lo que se corrige se olvida al cerrarla. */
export class Muestra implements Almacen {
  private escritos = new Map<string, string>();

  async leer(ruta: string): Promise<Uint8Array | null> {
    const escrito = this.escritos.get(comprobar(ruta));
    if (escrito !== undefined) return new TextEncoder().encode(escrito);
    const r = await pedir(`ejemplo/${ruta}`);
    if (!r.ok || r.headers.get("Content-Type")?.startsWith("text/html")) return null;
    return new Uint8Array(await r.arrayBuffer());
  }

  async escribir(ruta: string, texto: string): Promise<void> {
    this.escritos.set(comprobar(ruta), texto);
  }

  async subirCuaderno(archivo: File): Promise<void> {
    nombreDeCuaderno(archivo);
  }

  async carpetaDeCuadernos(): Promise<string> {
    return `Aplicaciones/Apuntes/${CUADERNOS}`;
  }

  async versiones(carpeta: string): Promise<Record<string, string>> {
    const suyos = [...this.escritos.keys()].filter((r) => r.startsWith(`${carpeta}/`));
    return Object.fromEntries(suyos.map((r) => [r.slice(carpeta.length + 1).replace(/\.json$/, ""), "nueva"]));
  }
}

const COPIAS = "apuntes";

/** Lo ya abierto, para leerlo sin conexión. Se borra entero al cerrar sesión. */
export class Copias {
  private url(ruta: string): string {
    return new URL(`copia/${ruta}`, document.baseURI).href;
  }

  async leer(ruta: string): Promise<Uint8Array | null> {
    try {
      const r = await (await caches.open(COPIAS)).match(this.url(ruta));
      return r ? new Uint8Array(await r.arrayBuffer()) : null;
    } catch {
      return null;
    }
  }

  async guardar(ruta: string, datos: Uint8Array): Promise<void> {
    try {
      await (await caches.open(COPIAS)).put(this.url(ruta), new Response(datos.slice()));
    } catch {
      // sin sitio o en una ventana privada: solo se pierde la lectura sin conexión
    }
  }

  /** De una página solo se guarda una versión, y nada de las que ya no están en el índice. */
  async limpiar(vigentes: Map<string, string>): Promise<void> {
    try {
      const cache = await caches.open(COPIAS);
      for (const peticion of await cache.keys()) {
        const partes = /\/copia\/paginas\/([^/]+)\/([^/]+)\//.exec(peticion.url);
        if (partes && vigentes.get(partes[1]!) !== partes[2]) await cache.delete(peticion);
      }
    } catch {
      // se intentará la próxima vez
    }
  }

  async borrar(): Promise<void> {
    if ("caches" in globalThis) await caches.delete(COPIAS);
  }
}

export function deJson<T>(datos: Uint8Array): T {
  return JSON.parse(new TextDecoder().decode(datos)) as T;
}
