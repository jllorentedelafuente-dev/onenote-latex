import { Copias, CuadernoNoValido, deJson, FalloDeMicrosoft, Muestra, OneDrive, SesionCaducada, SinConexion, type Almacen } from "./almacen";
import { avisos, hace } from "./avisos";
import { APLICACION } from "./configuracion";
import {
  actividad,
  arbol,
  buscar,
  correccionPendiente,
  ELIMINADOS,
  enOrden,
  esCorrecciones,
  situacion,
  type Correcciones,
  type Estado,
  type Pagina,
  type Rama,
  type Recuadro,
} from "./datos";
import { crearConjunto, nombreDeArchivo } from "./conjunto";
import { boton, botonIcono, h, icono } from "./dom";
import { dibujar } from "./formula";
import { FORMULAS, FRASES } from "./hoja";
import { revision } from "./revision";
import { Sesion } from "./sesion";
import { Visor } from "./visor";

const CADA = 5 * 60_000;
type Modo = "pdf" | "comparar" | "original" | "revisar";
const MODOS: [Modo, string][] = [
  ["pdf", "PDF"],
  ["comparar", "Comparar"],
  ["original", "Original"],
];

export async function iniciar(raiz: HTMLElement): Promise<void> {
  const sesion = new Sesion(APLICACION);
  const error = await sesion.terminar();
  if (sesion.abierta) new Biblioteca(raiz, new OneDrive(sesion), new Copias(), sesion);
  else portada(raiz, sesion, error);
}

export function portada(raiz: HTMLElement, sesion: Sesion, error = ""): void {
  const entrar = boton("Entrar con Microsoft", () => void sesion.entrar(), "principal grande");
  entrar.disabled = !APLICACION;
  raiz.replaceChildren(
    h(
      "main",
      { class: "portada" },
      h("div", { class: "marca", "aria-hidden": "true" }, "∫"),
      h("h1", {}, "Apuntes"),
      h("p", {}, "Tus notas de OneNote y GoodNotes, pasadas a LaTeX."),
      error && h("p", { class: "error", role: "alert" }, error),
      entrar,
      !APLICACION && h("small", {}, "La entrada se activará cuando la aplicación esté registrada en Microsoft."),
      boton("Ver una muestra", () => new Biblioteca(raiz, new Muestra(), null, null), "enlace"),
    ),
  );
}

class Biblioteca {
  private paginas: Pagina[] = [];
  private estado: Estado | null = null;
  private versiones: Record<string, string> = {};
  private problema: "" | "sin-conexion" | "caducada" | "fallo" = "";
  private donde = "";
  private cargado = false;
  private seccion: string[] | null = null;
  private busqueda = "";
  private pagina: Pagina | null = null;
  private modo: Modo = "pdf";
  private turno = 0;
  private elegidas: Set<string> | null = null; // solo mientras se seleccionan páginas para juntarlas
  private reloj: number;

  private marco = h("div", { class: "marco" });
  private cuadernos = h("nav", { class: "cuadernos", "aria-label": "Cuadernos" });
  private lista = h("section", { class: "lista", "aria-label": "Páginas" });
  private documento = h("main", { class: "documento" });
  private avisosEn = h("div", { class: "avisos", role: "status" });
  private resultados = h("div", { class: "resultados" });
  private seleccion = h("div", { class: "seleccion", hidden: true });
  private zoom = h("output", { class: "zoom" }, "100 %");
  private pdf = new Visor("PDF", (z) => (this.zoom.textContent = `${Math.round(z * 100)} %`));
  private original = new Visor("Original escrito a mano");
  private alVolver = () => {
    if (document.visibilityState === "visible") void this.cargar();
  };

  constructor(
    private raiz: HTMLElement,
    private almacen: Almacen,
    private copias: Copias | null,
    private sesion: Sesion | null,
  ) {
    const buscador = h("input", { type: "search", placeholder: "Buscar por título", "aria-label": "Buscar por título" });
    buscador.addEventListener("input", () => {
      this.busqueda = buscador.value;
      this.marco.classList.toggle("en-lista", Boolean(this.busqueda) || this.seccion !== null);
      this.pintarLista();
    });
    this.lista.append(h("label", { class: "buscador" }, icono("buscar"), buscador), this.resultados, this.seleccion);
    const telon = h("div", { class: "telon", onclick: () => this.panel(false) });
    this.marco.append(h("div", { class: "panel" }, this.cuadernos, this.lista), telon, this.documento);
    raiz.replaceChildren(this.marco);
    this.panel(true);
    this.pintar();
    this.pintarDocumento();
    this.reloj = window.setInterval(this.alVolver, CADA);
    document.addEventListener("visibilitychange", this.alVolver);
    window.addEventListener("online", this.alVolver);
    document.addEventListener("keydown", this.teclas);
    void this.cargar();
  }

  private teclas = (e: KeyboardEvent) => {
    if (e.key === "Escape") this.panel(false);
  };

  private cerrar(): void {
    clearInterval(this.reloj);
    document.removeEventListener("visibilitychange", this.alVolver);
    window.removeEventListener("online", this.alVolver);
    document.removeEventListener("keydown", this.teclas);
    this.pdf.vaciar();
    this.original.vaciar();
  }

  private async salir(): Promise<void> {
    this.cerrar();
    this.sesion?.cerrar();
    await this.copias?.borrar();
    portada(this.raiz, this.sesion ?? new Sesion(APLICACION));
  }

  private panel(abierto: boolean): void {
    this.marco.classList.toggle("panel-abierto", abierto);
  }

  private async cargar(): Promise<void> {
    try {
      const [indice, estado, versiones] = await Promise.all([
        this.almacen.leer("indice.json"),
        this.almacen.leer("estado.json"),
        this.almacen.versiones("correcciones"),
      ]);
      this.versiones = versiones;
      this.recibir(indice, estado);
      this.problema = "";
      if (indice) {
        void this.copias?.guardar("indice.json", indice);
        void this.copias?.limpiar(new Map(this.paginas.map((p) => [p.id, p.version])));
      }
      if (estado) void this.copias?.guardar("estado.json", estado);
    } catch (e) {
      this.problema = e instanceof SinConexion ? "sin-conexion" : e instanceof SesionCaducada ? "caducada" : "fallo";
      this.donde = e instanceof FalloDeMicrosoft ? e.donde : e instanceof Error ? `app ${e.name}` : "";
      if (!this.cargado && this.copias) {
        this.recibir(await this.copias.leer("indice.json"), await this.copias.leer("estado.json"));
      }
    }
    this.cargado = true;
    this.pintar();
    const nueva = this.pagina && this.paginas.find((p) => p.id === this.pagina!.id);
    if (!this.pagina) return this.pintarDocumento();
    // mientras se revisa no se cambia nada bajo los dedos
    const otra = nueva && nueva.version !== this.pagina.version && this.modo !== "revisar";
    if (nueva && (otra || nueva.version === this.pagina.version)) this.pagina = nueva;
    if (otra) void this.abrir(nueva, this.modo);
    else this.pintarBarra();
  }

  private recibir(indice: Uint8Array | null, estado: Uint8Array | null): void {
    this.paginas = indice ? deJson<{ paginas: Pagina[] }>(indice).paginas : [];
    this.estado = estado ? deJson<Estado>(estado) : null;
  }

  // --- navegación

  private pintar(): void {
    this.pintarAvisos();
    this.pintarCuadernos();
    this.pintarLista();
    this.pintarSeleccion();
  }

  private pintarAvisos(): void {
    const caja = (titulo: string, texto: string, ...mas: (Node | false | undefined)[]) =>
      h("div", { class: "aviso" }, h("strong", {}, titulo), h("p", {}, texto), ...mas);
    const salida: Node[] = [];
    if (!this.sesion) {
      salida.push(
        caja("Esto es una muestra", "Son páginas inventadas. Lo que corrijas aquí se olvida al cerrar.",
          boton("Salir de la muestra", () => void this.salir(), "enlace")),
      );
    }
    if (this.problema === "sin-conexion") {
      salida.push(caja("Sin conexión", "Puedes leer lo que ya hayas abierto. Puede no ser la última versión."));
    } else if (this.problema === "caducada") {
      salida.push(
        caja("Hay que volver a entrar", "Mientras tanto puedes leer lo que ya hayas abierto.",
          boton("Entrar con Microsoft", () => void this.sesion?.entrar(), "principal")),
      );
    } else if (this.problema === "fallo") {
      salida.push(
        caja("Microsoft no responde", `Se volverá a intentar en unos minutos. Código: ${this.donde}.`,
          boton("Reintentar", () => void this.cargar(), "enlace")),
      );
    }
    if (this.estado && this.sesion) {
      for (const a of avisos(this.estado, Date.now() / 1000)) {
        salida.push(
          caja(a.titulo, a.texto, a.guia ? h("a", { href: a.guia, target: "_blank", rel: "noreferrer" }, "Ver los pasos") : false),
        );
      }
    }
    this.avisosEn.replaceChildren(...salida);
  }

  private pintarCuadernos(): void {
    const abiertas = new Set(
      [...this.cuadernos.querySelectorAll<HTMLDetailsElement>("details:not([open])")].map((d) => d.dataset["ruta"]),
    );
    const elegida = this.seccion?.join("\n");
    const rama = (r: Rama): HTMLElement[] => {
      const salida: HTMLElement[] = [];
      const ruta = r.ruta.join("\n");
      if (r.paginas.length) {
        const elegir = h(
          "button",
          {
            type: "button",
            class: "seccion",
            "aria-current": ruta === elegida ? "true" : undefined,
            onclick: () => this.elegir(r.ruta),
          },
          h("span", {}, r.nombre || "Sin nombre"),
          h("small", {}, String(r.paginas.length)),
        );
        salida.push(elegir);
      }
      if (r.ramas.length) {
        const eliminados = r.ruta.length === 1 && r.nombre === ELIMINADOS;
        const grupo = h(
          "details",
          { "data-ruta": ruta, open: !abiertas.has(ruta) },
          h("summary", {}, icono(eliminados ? "papelera" : "carpeta"), r.nombre || "Sin nombre"),
          ...r.ramas.flatMap(rama),
        );
        salida.push(grupo);
      }
      return salida;
    };
    const ultima = this.estado?.ultima ? hace(this.estado.ultima, Date.now() / 1000) : "";
    this.cuadernos.replaceChildren(
      h("h1", {}, "Apuntes"),
      h(
        "div",
        { class: "arbol" },
        h(
          "button",
          { type: "button", class: "seccion", "aria-current": this.seccion ? undefined : "true", onclick: () => this.elegir(null) },
          h("span", {}, "Recientes"),
        ),
        ...arbol(this.paginas).ramas.flatMap(rama),
      ),
      boton(ultima ? `Sincronizado ${ultima}` : "Sincronización", () => this.verEstado(), "pie", "sincronizar"),
    );
  }

  private elegir(ruta: string[] | null): void {
    this.seccion = ruta;
    this.busqueda = "";
    this.lista.querySelector("input")!.value = "";
    this.marco.classList.add("en-lista");
    this.pintarCuadernos();
    this.pintarLista();
    this.resultados.scrollTop = 0;
  }

  private pintarLista(): void {
    const buscando = this.busqueda.trim() !== "";
    const ruta = this.seccion?.join("\n");
    const suyas = buscando
      ? buscar(this.paginas, this.busqueda)
      : this.seccion
        ? enOrden(this.paginas.filter((p) => p.ruta.join("\n") === ruta))
        : this.paginas
            .filter((p) => !p.eliminada)
            .sort((a, b) => Math.max(b.cambio, b.creada) - Math.max(a.cambio, a.creada))
            .slice(0, 40);
    const titulo = buscando ? "Resultados" : (this.seccion?.at(-1) ?? "Recientes");
    const vacio = !this.cargado
      ? "Cargando tus páginas…"
      : buscando
        ? "Ningún título coincide."
        : "Aquí aparecerán tus páginas cuando termine la primera sincronización.";
    this.resultados.replaceChildren(
      this.avisosEn,
      h(
        "header",
        {},
        h("button", { type: "button", class: "volver enlace", onclick: () => this.marco.classList.remove("en-lista") }, icono("atras"), "Cuadernos"),
        h("h2", {}, titulo),
        this.paginas.some((p) => p.version) &&
          boton(this.elegidas ? "Cancelar" : "Seleccionar", () => this.seleccionar(!this.elegidas), "enlace"),
      ),
      ...[this.elegidas && this.elegirTodas(suyas.filter((p) => p.version))].filter((x) => x instanceof HTMLElement),
      suyas.length ? h("ul", {}, ...suyas.map((p) => this.fila(p, buscando || !this.seccion))) : h("p", { class: "vacio" }, vacio),
    );
  }

  // --- juntar varias páginas en un PDF

  private seleccionar(si: boolean): void {
    this.elegidas = si ? new Set() : null;
    this.pintarLista();
    this.pintarSeleccion();
  }

  private elegirTodas(suyas: Pagina[]): HTMLElement | false {
    if (!suyas.length) return false;
    const todas = suyas.every((p) => this.elegidas!.has(p.id));
    return boton(todas ? "Quitar todas" : "Elegir todas", () => {
      for (const p of suyas) this.elegidas![todas ? "delete" : "add"](p.id);
      this.pintarLista();
      this.pintarSeleccion();
    }, "enlace");
  }

  private pintarSeleccion(): void {
    this.seleccion.hidden = !this.elegidas;
    if (!this.elegidas) return;
    const paginas = this.paginas.filter((p) => p.version && this.elegidas!.has(p.id));
    const juntar = boton("Juntar en un PDF", () => this.juntar(paginas), "principal");
    juntar.disabled = paginas.length < 2;
    const cuantas = paginas.length === 1 ? "1 página" : `${paginas.length} páginas`;
    this.seleccion.replaceChildren(h("span", { role: "status" }, paginas.length ? cuantas : "Elige dos o más"), juntar);
  }

  private juntar(paginas: Pagina[]): void {
    crearConjunto({
      paginas,
      detalle: (p) => [p.ruta.at(-1), fecha(p)].filter(Boolean).join(" · "),
      leer: async (p) => (await import("./limpio")).pdfLimpio(await this.archivo(p, "pagina.pdf")),
      motivo: (e) => this.motivo(e),
      entregar,
      alQuitar: (p) => {
        this.elegidas?.delete(p.id);
        this.pintarLista();
        this.pintarSeleccion();
      },
    });
  }

  private fila(p: Pagina, conRuta: boolean): HTMLElement {
    const elegida = this.elegidas?.has(p.id);
    const pendiente = correccionPendiente(p, this.versiones);
    const estado = pendiente ? "Corrección pendiente" : situacion(p, this.estado);
    return h(
      "li",
      {},
      h(
        "button",
        {
          type: "button",
          class: "fila",
          "aria-current": !this.elegidas && p.id === this.pagina?.id ? "true" : undefined,
          "aria-pressed": this.elegidas ? String(elegida) : undefined,
          disabled: Boolean(this.elegidas) && !p.version, // todavía no tiene PDF
          onclick: () => {
            if (!this.elegidas) return void this.abrir(p, "pdf");
            this.elegidas[elegida ? "delete" : "add"](p.id);
            this.pintarLista();
            this.pintarSeleccion();
          },
        },
        this.elegidas && h("span", { class: "marca-elegida", "aria-hidden": "true" }, elegida && icono("bien")),
        h("strong", {}, p.titulo || "Sin título"),
        h("small", {}, [fecha(p), conRuta && p.ruta.at(-1)].filter(Boolean).join(" · ")),
        estado && h("span", { class: `etiqueta ${p.estado}` }, estado),
      ),
    );
  }

  // --- documento

  private async abrir(p: Pagina, modo: Modo): Promise<void> {
    const turno = ++this.turno;
    const otra = this.pagina?.id !== p.id || this.pagina.version !== p.version;
    this.pagina = p;
    this.modo = modo;
    this.panel(false);
    this.pintarLista();
    if (otra || !this.documento.querySelector(".barra")) this.pintarDocumento();
    else this.pintarBarra();
    if (!p.version) return;
    const cuerpo = this.documento.querySelector<HTMLElement>(".cuerpo")!;
    cuerpo.dataset["modo"] = modo;
    try {
      if (modo === "revisar") {
        cuerpo.replaceChildren(h("p", { class: "vacio" }, "Preparando la revisión…"));
        const vista = await this.prepararRevision(p);
        if (turno === this.turno) cuerpo.replaceChildren(vista);
        return;
      }
      const partes: Node[] = [];
      const tareas: Promise<void>[] = [];
      for (const [visor, archivo, ver] of [
        [this.pdf, "pagina.pdf", modo !== "original"],
        [this.original, "original.svg", modo !== "pdf"],
      ] as const) {
        if (!ver) continue;
        partes.push(visor.elemento);
        const cual = `${p.id}/${p.version}`;
        if (visor.elemento.dataset["pagina"] === cual) continue;
        visor.vaciar();
        delete visor.elemento.dataset["pagina"];
        tareas.push(
          this.archivo(p, archivo).then(async (datos) => {
            if (turno !== this.turno) return;
            await (visor === this.pdf ? visor.pdf(datos) : visor.dibujo(datos, "Página original"));
            if (turno === this.turno) visor.elemento.dataset["pagina"] = cual;
          }),
        );
      }
      cuerpo.replaceChildren(...partes);
      await Promise.all(tareas);
    } catch (e) {
      if (turno !== this.turno) return;
      cuerpo.replaceChildren(
        h("div", { class: "vacio" }, h("p", {}, this.motivo(e)), boton("Reintentar", () => void this.abrir(p, modo), "secundario")),
      );
    }
  }

  private motivo(e: unknown): string {
    if (e instanceof SinConexion) return "No hay conexión y esta página no se había abierto antes en este iPad.";
    if (e instanceof SesionCaducada) return "Vuelve a entrar con Microsoft para abrir esta página.";
    if (e instanceof FalloDeMicrosoft) return `Microsoft no ha entregado el archivo. Código: ${e.donde}.`;
    return e instanceof Error && e.message ? e.message : "No se ha podido abrir.";
  }

  /** Una versión nunca cambia: si ya está en el iPad no se vuelve a descargar. */
  private async archivo(p: Pagina, nombre: string): Promise<Uint8Array> {
    const ruta = `paginas/${p.id}/${p.version}/${nombre}`;
    const copia = await this.copias?.leer(ruta);
    if (copia) return copia;
    const datos = await this.almacen.leer(ruta);
    if (!datos) {
      void this.cargar(); // acaba de sustituirse por otra
      throw new Error("Esta página se está actualizando. Prueba otra vez en un momento.");
    }
    void this.copias?.guardar(ruta, datos);
    return datos;
  }

  private pintarDocumento(): void {
    const p = this.pagina;
    const abrirPanel = botonIcono("Ver cuadernos y páginas", "menu", () => this.panel(true));
    abrirPanel.classList.add("abrir-panel");
    if (!p) {
      this.documento.replaceChildren(
        h("header", { class: "barra" }, abrirPanel),
        h("div", { class: "cuerpo" }, h("p", { class: "vacio" }, "Elige una página para leerla.")),
      );
      return;
    }
    const vacio =
      p.estado === "omitida"
        ? "Esta página no tiene nada escrito a mano."
        : p.estado === "error"
          ? `${situacion(p, this.estado)}.`
          : "Esta página todavía no se ha convertido. Aparecerá aquí sola.";
    this.documento.replaceChildren(
      h("header", { class: "barra" }, abrirPanel, h("h2", {}, p.titulo || "Sin título"), h("div", { class: "herramientas" })),
      h("div", { class: "cuerpo" }, !p.version && h("p", { class: "vacio" }, vacio)),
    );
    this.pintarBarra();
  }

  private pintarBarra(): void {
    const p = this.pagina;
    const sitio = this.documento.querySelector(".herramientas");
    if (!sitio || !p?.version) return;
    const segmentos = h(
      "div",
      { class: "segmentos", role: "group", "aria-label": "Qué se ve" },
      ...MODOS.map(([modo, nombre]) =>
        h("button", { type: "button", "aria-pressed": String(this.modo === modo), onclick: () => void this.abrir(p, modo) }, nombre),
      ),
    );
    const revisar = boton(
      p.dudas ? `Revisar (${p.dudas})` : "Revisar",
      () => void this.abrir(p, "revisar"),
      p.dudas ? "secundario con-dudas" : "secundario",
    );
    revisar.setAttribute("aria-pressed", String(this.modo === "revisar"));
    const visor = this.modo === "original" ? this.original : this.pdf;
    const ampliar = h(
      "div",
      { class: "ampliar", hidden: this.modo === "revisar" },
      botonIcono("Alejar", "menos", () => visor.alejar()),
      this.modo !== "original" && this.zoom,
      botonIcono("Acercar", "mas", () => visor.acercar()),
    );
    sitio.replaceChildren(
      ampliar,
      segmentos,
      ...(p.eliminada ? [] : [revisar]),
      botonIcono("Compartir", "compartir", () => void this.compartir(p)),
    );
  }

  private async compartir(p: Pagina): Promise<void> {
    const nombre = nombreDeArchivo(p.titulo);
    const estado = h("p", { role: "status" }, "Preparando…");
    const botones = h("div", { class: "opciones" });
    const ventana = h(
      "dialog",
      { class: "compartir", "aria-label": "Compartir" },
      h("header", {}, h("h2", {}, "Compartir"), botonIcono("Cerrar", "cerrar", () => ventana.close())),
      botones,
      estado,
    );
    ventana.addEventListener("close", () => ventana.remove());
    document.body.append(ventana);
    ventana.showModal();
    try {
      // se descargan antes: el iPad solo deja compartir justo después de tocar
      const [conMarcas, texConMarcas, { pdfLimpio, texLimpio }] = await Promise.all([
        this.archivo(p, "pagina.pdf"),
        this.archivo(p, "pagina.tex"),
        import("./limpio"),
      ]);
      const [pdf, tex] = [await pdfLimpio(conMarcas), texLimpio(texConMarcas)];
      const opciones: [string, File][] = [
        ["PDF", new File([pdf.slice()], `${nombre}.pdf`, { type: "application/pdf" })],
        ["LaTeX", new File([tex.slice()], `${nombre}.tex`, { type: "text/plain" })],
      ];
      estado.textContent = "";
      botones.replaceChildren(
        ...opciones.map(([que, archivo]) =>
          boton(que, () => void entregar(archivo).then(() => ventana.close(), () => (estado.textContent = "No se ha podido compartir.")), "principal"),
        ),
      );
    } catch (e) {
      estado.textContent = this.motivo(e);
    }
  }

  // --- revisión

  private async prepararRevision(p: Pagina): Promise<HTMLElement> {
    const [leida, correcciones] = await Promise.all([this.archivo(p, "transcripcion.json"), this.correcciones(p)]);
    const { formato, secciones, partes } = deJson<{
      formato: number;
      secciones: Record<string, Recuadro>;
      partes?: Record<string, Recuadro>;
    }>(leida);
    if (formato !== 1) throw new Error("Esta página se guardó con otro formato y no se puede revisar.");
    const conTinta = Object.entries(secciones).filter(([, r]) => r.renglones.length);
    return revision(Object.fromEntries(conTinta), correcciones, async (cambios) => {
      try {
        // se parte de lo último guardado, por si se ha corregido desde otro sitio
        const actuales = await this.correcciones(p);
        Object.assign(actuales.recuadros, cambios);
        await this.almacen.escribir(`correcciones/${p.id}.json`, JSON.stringify(actuales));
      } catch (e) {
        throw new Error(e instanceof SinConexion ? "No hay conexión: no se ha guardado." : this.motivo(e));
      }
      this.versiones[p.id] = "recién guardada";
      this.pintarLista();
    }, partes);
  }

  private async correcciones(p: Pagina): Promise<Correcciones> {
    const datos = await this.almacen.leer(`correcciones/${p.id}.json`);
    if (!datos) return { formato: 1, recuadros: {} };
    let guardadas: unknown;
    try {
      guardadas = deJson(datos);
    } catch {
      guardadas = null;
    }
    // seguir borraría las anteriores
    if (!esCorrecciones(guardadas)) throw new Error("El archivo de correcciones de esta página está dañado. No se ha tocado.");
    return guardadas;
  }

  // --- estado

  /** Cómo traer los cuadernos de GoodNotes. La carpeta se pregunta al abrirlo: su nombre depende del idioma. */
  private goodnotes(): HTMLElement {
    const carpeta = h("code", {}, "…");
    const mensaje = h("p", { role: "status" });
    const elegir = h("input", { type: "file", multiple: true, hidden: true });
    const subir = boton("Subir un cuaderno", () => elegir.click(), "secundario");
    elegir.addEventListener("change", async () => {
      const archivos = [...(elegir.files ?? [])];
      elegir.value = "";
      subir.disabled = true;
      try {
        for (const [i, a] of archivos.entries()) {
          mensaje.textContent = archivos.length > 1 ? `Subiendo ${i + 1} de ${archivos.length}…` : "Subiendo…";
          await this.almacen.subirCuaderno(a);
        }
        if (archivos.length) mensaje.textContent = "Hecho. Se leerá en la próxima sincronización.";
      } catch (fallo) {
        mensaje.textContent = fallo instanceof CuadernoNoValido ? fallo.message : this.motivo(fallo);
      }
      subir.disabled = false;
    });
    const plegado = h(
      "details",
      { class: "goodnotes" },
      h("summary", {}, "Notas de GoodNotes"),
      h("p", {}, "Para que se lean solas, activa en los ajustes de GoodNotes la copia de seguridad automática:"),
      h(
        "ul",
        {},
        h("li", {}, "Servicio: OneDrive, con la misma cuenta de Microsoft con la que entras aquí."),
        h("li", {}, "Formato: documento de GoodNotes, no solo PDF."),
        h("li", {}, "Carpeta: ", carpeta),
      ),
      h("p", {}, "También puedes exportar un cuaderno como documento de GoodNotes y subirlo tú."),
      subir,
      elegir,
      mensaje,
    );
    plegado.addEventListener("toggle", () => {
      if (!plegado.open || carpeta.textContent !== "…") return;
      this.almacen.carpetaDeCuadernos().then(
        (c) => (carpeta.textContent = c),
        (fallo) => (mensaje.textContent = this.motivo(fallo)),
      );
    });
    return plegado;
  }

  /** Lo que hay que copiar a mano para que el lector conozca la letra antes de empezar. */
  private miLetra(): HTMLElement {
    const lineas = h("ol", {});
    const plegado = h(
      "details",
      { class: "goodnotes mi-letra" },
      h("summary", {}, "Enseñar mi letra"),
      h("p", {}, "Crea en tu cuaderno una página con el título «Mi letra» y copia a mano estas líneas, como escribes siempre:"),
      h("ul", {}, h("li", {}, "Una debajo de otra, en el mismo orden y dejando espacio."), h("li", {}, "Sin los números y sin recuadros."), h("li", {}, "Si te equivocas, borra y repite la línea.")),
      lineas,
      h("p", {}, "No tienes que corregirla: en la próxima sincronización se lee la primera y se aprende de ella."),
    );
    plegado.addEventListener("toggle", () => {
      if (!plegado.open || lineas.children.length) return;
      const poner = (tipo: "formula" | "frase") => (texto: string) => {
        const fila = h("li", {}, texto);
        lineas.append(fila);
        void dibujar(fila, tipo, texto);
      };
      FORMULAS.forEach(poner("formula"));
      FRASES.forEach(poner("frase"));
    });
    return plegado;
  }

  /** Qué páginas se han hecho en las últimas sincronizaciones y cuáles van después. */
  private verActividad(ahora: number): HTMLElement {
    const { pasadas, espera } = actividad(this.paginas, this.estado, this.versiones);
    const lote = this.estado?.lote || espera.length;
    const titulo = (p: Pagina) => p.titulo || "Sin título";
    const lista = (paginas: Pagina[], nota: (k: number) => string = () => "") =>
      h("ul", {}, ...paginas.map((p, k) => h("li", {}, h("span", {}, titulo(p)), nota(k) && h("small", {}, nota(k)))));
    const plegada = (resumen: string, paginas: Pagina[], nota?: (k: number) => string) =>
      h("details", {}, h("summary", {}, resumen), lista(paginas, nota));
    const [ultima, ...otras] = pasadas;
    const como = (hechas: { leida: boolean }[]) => (k: number) => (hechas[k]!.leida ? "Leída" : "Rehecha sin leer");
    return h(
      "section",
      { class: "actividad" },
      h("h3", {}, "Lo último que se ha hecho"),
      ultima
        ? h("div", {}, h("p", {}, `${hace(ultima.hora, ahora)}:`), lista(ultima.hechas.map((x) => x.pagina), como(ultima.hechas)))
        : h("p", {}, "Aquí saldrán las páginas de cada sincronización."),
      ...otras.slice(0, 5).map((x) => {
        const n = x.hechas.length;
        return plegada(`${hace(x.hora, ahora)}: ${n} ${n === 1 ? "página" : "páginas"}`, x.hechas.map((y) => y.pagina), como(x.hechas));
      }),
      h("h3", {}, "En la próxima sincronización"),
      espera.length ? lista(espera.slice(0, lote)) : h("p", {}, "No hay ninguna esperando."),
      espera.length > lote && plegada(`Después: ${espera.length - lote} más`, espera.slice(lote)),
    );
  }

  private verEstado(): void {
    const e = this.estado;
    const ahora = Date.now() / 1000;
    const vivas = this.paginas.filter((p) => !p.eliminada);
    const cuantas = (que: string) => String(vivas.filter((p) => p.estado === que).length);
    const uso = (cual: string) => (e?.uso?.[cual] === undefined ? "Sin datos" : `${Math.round(e.uso[cual]! * 100)} %`);
    const ejemplos = e?.lector?.ejemplos ?? 0;
    const datos: [string, string][] = [
      ["Última sincronización", e?.ultima ? hace(e.ultima, ahora) : "Todavía ninguna"],
      ["Convertidas", cuantas("hecha")],
      ["Pendientes", cuantas("pendiente")],
      ["Sin tinta", cuantas("omitida")],
      ["Con error", cuantas("error")],
      ["Límite de 5 horas de Claude", uso("five_hour")],
      ["Límite semanal de Claude", uso("seven_day")],
      ["Ejemplos de tu letra", ejemplos ? `${ejemplos}, de tu hoja y tus correcciones` : "Ninguno todavía"],
    ];
    const mensaje = h("p", { role: "status" });
    const volver = boton(
      "Volver a la manera de leer anterior",
      async () => {
        volver.disabled = true;
        try {
          await this.almacen.escribir("lector/orden.json", JSON.stringify({ volver: new Date().toISOString() }));
          mensaje.textContent = "Hecho. Se aplicará en la próxima sincronización.";
        } catch (fallo) {
          mensaje.textContent = this.motivo(fallo);
          volver.disabled = false;
        }
      },
      "secundario",
    );
    const ventana = h(
      "dialog",
      { "aria-label": "Sincronización" },
      h("header", {}, h("h2", {}, "Sincronización"), botonIcono("Cerrar", "cerrar", () => ventana.close())),
      h("p", {}, "Tus páginas se revisan solas cada media hora. A partir del 80 % de un límite se deja de leer hasta que se renueva."),
      h("dl", {}, ...datos.map(([k, v]) => h("div", {}, h("dt", {}, k), h("dd", {}, v)))),
      this.verActividad(ahora),
      e?.lector?.anterior && volver,
      mensaje,
      this.miLetra(),
      this.goodnotes(),
      this.sesion &&
        h(
          "footer",
          {},
          h("small", {}, "Al cerrar sesión se borra lo guardado en este iPad. En OneDrive no se toca nada."),
          boton("Cerrar sesión", () => (ventana.close(), void this.salir()), "peligro"),
        ),
    );
    ventana.addEventListener("close", () => ventana.remove());
    document.body.append(ventana);
    ventana.showModal();
  }
}

function fecha(p: Pagina): string {
  if (!p.creada) return "";
  return new Date(p.creada * 1000).toLocaleDateString("es", { day: "numeric", month: "short", year: "numeric" });
}

async function entregar(archivo: File): Promise<void> {
  if (navigator.canShare?.({ files: [archivo] })) {
    try {
      return await navigator.share({ files: [archivo] });
    } catch (e) {
      if (e instanceof DOMException && e.name === "AbortError") return; // lo ha cancelado el usuario
      throw e;
    }
  }
  const url = URL.createObjectURL(archivo);
  h("a", { href: url, download: archivo.name }).click();
  setTimeout(() => URL.revokeObjectURL(url), 60_000);
}
