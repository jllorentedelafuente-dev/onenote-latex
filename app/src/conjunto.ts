/** La ventana para ordenar las páginas elegidas y crear con ellas un solo PDF. */
import type { Pagina } from "./datos";
import { boton, botonIcono, h, icono } from "./dom";

export interface Encargo {
  paginas: Pagina[];
  detalle(p: Pagina): string;
  leer(p: Pagina): Promise<Uint8Array>;
  motivo(e: unknown): string;
  entregar(archivo: File): Promise<void>;
  alQuitar(p: Pagina): void;
}

/** El nombre de un archivo, sin nada que un sistema no admita. */
export function nombreDeArchivo(titulo: string): string {
  return titulo.replace(/[\\/:*?"<>|\u0000-\u001f]/g, " ").trim().slice(0, 80) || "Apuntes";
}

export function crearConjunto(e: Encargo): void {
  const paginas = new Map([...e.paginas].sort((a, b) => a.creada - b.creada).map((p) => [p.id, p]));
  const titulo = h("input", { type: "text", id: "titulo-conjunto", maxlength: "120", autocomplete: "off", value: propuesto(e.paginas) });
  const mensaje = h("p", { role: "status" });
  const crear = boton("Crear PDF", () => void unir(), "principal");
  const lista = h("ol", { class: "orden" }, ...[...paginas.values()].map(fila));
  const pie = h("footer", {}, mensaje, crear);
  const ventana = h(
    "dialog",
    { class: "conjunto", "aria-label": "Juntar en un PDF" },
    h("header", {}, h("h2", {}, "Juntar en un PDF"), botonIcono("Cerrar", "cerrar", () => ventana.close())),
    h("div", { class: "campo" }, h("label", { for: "titulo-conjunto" }, "Título"), titulo),
    h("small", {}, "Arrastra para cambiar el orden."),
    lista,
    pie,
  );
  titulo.addEventListener("input", cambiado);
  ventana.addEventListener("close", () => ventana.remove());
  document.body.append(ventana);
  ventana.showModal();

  /** Lo ya creado deja de valer. */
  function cambiado(): void {
    mensaje.textContent = "";
    crear.disabled = paginas.size < 2;
    pie.replaceChildren(mensaje, crear);
  }

  function fila(p: Pagina): HTMLElement {
    const nombre = p.titulo || "Sin título";
    const asa = botonIcono(`Mover ${nombre}`, "mover", () => {});
    asa.classList.add("asa");
    const li = h(
      "li",
      { "data-pagina": p.id },
      asa,
      h("div", {}, h("strong", {}, nombre), h("small", {}, e.detalle(p))),
      botonIcono(`Quitar ${nombre}`, "cerrar", () => {
        paginas.delete(p.id);
        li.remove();
        e.alQuitar(p);
        cambiado();
      }),
    );
    // se mueven las vecinas y no la fila: si saliera de la lista se soltaría del dedo
    const subir = () => li.previousElementSibling && (li.after(li.previousElementSibling), cambiado());
    const bajar = () => li.nextElementSibling && (li.before(li.nextElementSibling), cambiado());
    asa.addEventListener("pointerdown", (ev) => {
      if (crear.disabled && paginas.size > 1) return; // se está creando
      asa.setPointerCapture(ev.pointerId);
      li.classList.add("moviendo");
    });
    asa.addEventListener("pointermove", (ev) => {
      if (!asa.hasPointerCapture(ev.pointerId)) return;
      const medio = (v: Element) => v.getBoundingClientRect().top + v.getBoundingClientRect().height / 2;
      while (li.previousElementSibling && ev.clientY < medio(li.previousElementSibling)) subir();
      while (li.nextElementSibling && ev.clientY > medio(li.nextElementSibling)) bajar();
    });
    asa.addEventListener("lostpointercapture", () => li.classList.remove("moviendo"));
    asa.addEventListener("keydown", (ev) => {
      if (ev.key !== "ArrowUp" && ev.key !== "ArrowDown") return;
      ev.preventDefault();
      if (ev.key === "ArrowUp") subir();
      else bajar();
    });
    return li;
  }

  async function unir(): Promise<void> {
    const orden = [...lista.children].map((li) => paginas.get((li as HTMLElement).dataset["pagina"]!)!);
    const nombre = titulo.value.trim() || "Apuntes";
    const controles = [...ventana.querySelectorAll<HTMLButtonElement | HTMLInputElement>("ol button, input"), crear];
    controles.forEach((c) => (c.disabled = true));
    try {
      const partes = [];
      for (const [i, p] of orden.entries()) {
        mensaje.textContent = `Preparando ${i + 1} de ${orden.length}…`;
        try {
          partes.push({ titulo: p.titulo || "Sin título", detalle: e.detalle(p), pdf: await e.leer(p) });
        } catch (error) {
          throw new Error(`«${p.titulo || "Sin título"}»: ${e.motivo(error)}`);
        }
      }
      const { unir: juntar } = await import("./union");
      const { pdf, hojas } = await juntar(nombre, partes);
      const archivo = new File([pdf.slice()], `${nombreDeArchivo(nombre)}.pdf`, { type: "application/pdf" });
      mensaje.textContent = `Listo: ${hojas} hojas.`;
      // el iPad solo deja compartir justo después de tocar: hace falta otro botón
      const compartir = boton("Compartir o guardar", () => {
        e.entregar(archivo).catch(() => (mensaje.textContent = "No se ha podido compartir."));
      }, "principal", "compartir");
      pie.replaceChildren(mensaje, compartir);
    } catch (error) {
      mensaje.textContent = error instanceof Error && error.message ? error.message : "No se ha podido crear el PDF.";
    } finally {
      controles.forEach((c) => (c.disabled = false));
    }
  }
}

/** Si todas son de la misma sección, su nombre. */
function propuesto(paginas: Pagina[]): string {
  const secciones = new Set(paginas.map((p) => p.ruta.join("\n")));
  return (secciones.size === 1 && paginas[0]?.ruta.at(-1)) || "Apuntes";
}
