/** Entra con Microsoft. La contraseña se escribe en su página: la app solo recibe un permiso para su carpeta. */
import { FalloDeMicrosoft, pedir, SesionCaducada } from "./almacen";

const MICROSOFT = "https://login.microsoftonline.com/consumers/oauth2/v2.0";
export const PERMISOS = "https://graph.microsoft.com/Files.ReadWrite.AppFolder offline_access";
const INTENTO = "apuntes.entrada";
const CREDENCIAL = "apuntes.credencial";
const DENTRO = "apuntes.dentro"; // sigue puesto si la credencial caduca: lo guardado se puede leer
const DURA = 10 * 60_000; // lo que se espera a que el usuario entre

function base64url(datos: Uint8Array): string {
  return btoa(String.fromCharCode(...datos))
    .replaceAll("+", "-")
    .replaceAll("/", "_")
    .replace(/=+$/, "");
}

const azar = () => base64url(crypto.getRandomValues(new Uint8Array(48)));

export class Sesion {
  private vale = "";
  private hasta = 0;
  private pidiendo: Promise<string> | null = null;

  constructor(
    private aplicacion: string,
    private ir: (url: string) => void = (url) => location.assign(url),
  ) {}

  get abierta(): boolean {
    return localStorage.getItem(DENTRO) !== null;
  }

  private get vuelta(): string {
    return new URL(".", location.href).href.split(/[?#]/)[0]!;
  }

  async entrar(): Promise<void> {
    const estado = azar();
    const clave = azar();
    const resumen = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(clave));
    localStorage.setItem(INTENTO, JSON.stringify({ estado, clave, desde: Date.now() }));
    const datos = new URLSearchParams({
      client_id: this.aplicacion,
      response_type: "code",
      redirect_uri: this.vuelta,
      response_mode: "fragment", // así el código no llega al servidor de la página
      scope: PERMISOS,
      state: estado,
      code_challenge: base64url(new Uint8Array(resumen)),
      code_challenge_method: "S256",
    });
    this.ir(`${MICROSOFT}/authorize?${datos}`);
  }

  /** Si se vuelve de la página de Microsoft, termina de entrar. Devuelve un mensaje si no se ha podido. */
  async terminar(): Promise<string> {
    const datos = new URLSearchParams(location.hash.slice(1));
    if (!datos.has("state")) return "";
    history.replaceState(null, "", this.vuelta);
    const intento = JSON.parse(localStorage.getItem(INTENTO) ?? "{}") as Record<string, unknown>;
    localStorage.removeItem(INTENTO);
    const vigente = Date.now() - Number(intento["desde"] ?? 0) < DURA;
    if (!vigente || datos.get("state") !== intento["estado"]) return "Esa entrada ya no vale. Inténtalo otra vez.";
    const codigo = datos.get("code");
    if (!codigo) return "Microsoft no ha dado permiso.";
    try {
      await this.canjear({
        grant_type: "authorization_code",
        code: codigo,
        redirect_uri: this.vuelta,
        code_verifier: String(intento["clave"]),
      });
      return "";
    } catch {
      return "No se ha podido entrar. Inténtalo otra vez.";
    }
  }

  /** El permiso de una hora, renovado si hace falta. */
  async permiso(otro = false): Promise<string> {
    if (!otro && this.vale && Date.now() < this.hasta) return this.vale;
    // varias descargas a la vez no deben renovarlo varias veces
    this.pidiendo ??= this.renovar().finally(() => (this.pidiendo = null));
    return this.pidiendo;
  }

  private async renovar(): Promise<string> {
    const credencial = localStorage.getItem(CREDENCIAL);
    if (!credencial) throw new SesionCaducada();
    return this.canjear({ grant_type: "refresh_token", refresh_token: credencial });
  }

  private async canjear(datos: Record<string, string>): Promise<string> {
    const cuerpo = new URLSearchParams({ client_id: this.aplicacion, scope: PERMISOS, ...datos });
    const r = await pedir(`${MICROSOFT}/token`, { method: "POST", body: cuerpo });
    if (r.status === 400 || r.status === 401) {
      this.vale = "";
      localStorage.removeItem(CREDENCIAL);
      throw new SesionCaducada();
    }
    if (!r.ok) throw new FalloDeMicrosoft(`entrada ${r.status}`);
    const d = (await r.json()) as { access_token: string; expires_in: number; refresh_token?: string };
    this.vale = d.access_token;
    this.hasta = Date.now() + (d.expires_in - 300) * 1000;
    localStorage.setItem(DENTRO, "si");
    if (d.refresh_token) localStorage.setItem(CREDENCIAL, d.refresh_token);
    return this.vale;
  }

  cerrar(): void {
    this.vale = "";
    for (const nombre of [INTENTO, CREDENCIAL, DENTRO]) localStorage.removeItem(nombre);
  }
}
