/** Revisar una página: la tinta de cada recuadro junto a lo leído, con las dudas a la vista. */
import { marcar, piezas } from "./diferencias";
import { boton, botonIcono, h, tinta } from "./dom";
import { barraInvertida, teclas } from "./escribir";
import {
  corregir,
  vigente,
  type Correcciones,
  type Elemento,
  type Recuadro,
  type Tipo,
} from "./datos";
import { dibujar, dudoso, LatexNoValido } from "./formula";
import { recortar } from "./recortar";

/** Guarda un recuadro corregido. Lanza un error si no se ha podido. */
export type Guardar = (huella: string, r: Recuadro) => Promise<void>;

const TIPOS: [Tipo, string][] = [
  ["formula", "Fórmula"],
  ["frase", "Texto"],
  ["dibujo", "Dibujo"],
];

const elementos = (r: Recuadro) => r.renglones.flatMap((f) => f.elementos);

function lectura(e: Pick<Elemento, "tipo" | "texto" | "trazos" | "recorte">, alDibujar = () => {}): HTMLElement {
  const sitio = h("span", { class: "lectura" });
  if (e.tipo === "dibujo") {
    sitio.append(tinta(e.trazos, "Dibujo: se copia tal cual", e.recorte));
  } else {
    dibujar(sitio, e.tipo, e.texto)
      .catch(() => sitio.replaceChildren(e.texto ? h("code", {}, e.texto) : h("em", {}, "No se ha podido leer")))
      .then(alDibujar);
  }
  return sitio;
}

export function revision(leidos: Record<string, Recuadro>, correcciones: Correcciones, guardar: Guardar): HTMLElement {
  const raiz = h("div", { class: "revision", tabindex: "0", role: "region", "aria-label": "Revisión" });
  let soloDudas = true;

  const pintar = () => {
    const arriba = raiz.scrollTop;
    const recuadros = Object.entries(leidos).map(([huella, r]) => [huella, vigente(huella, r, correcciones)] as const);
    const dudas = recuadros.flatMap(([, r]) => elementos(r)).filter(dudoso).length;
    const cambiados = recuadros.filter(([, r]) => r.anterior).length;
    const quedan = dudas + cambiados;
    if (!quedan) soloDudas = false;
    const filtro = h(
      "div",
      { class: "segmentos", role: "group", "aria-label": "Qué se muestra" },
      ...([true, false] as const).map((valor) =>
        h(
          "button",
          { type: "button", "aria-pressed": String(soloDudas === valor), onclick: () => ((soloDudas = valor), pintar()) },
          valor ? "Solo dudas" : "Todo",
        ),
      ),
    );
    const resumen = quedan
      ? `${quedan === 1 ? "Queda 1 duda" : `Quedan ${quedan} dudas`}. Toca una expresión para corregirla o confirmarla.`
      : "No quedan dudas. Toca cualquier expresión si ves un error.";
    raiz.replaceChildren(
      h("header", { class: "revision-cabecera" }, h("p", {}, resumen), filtro),
      ...recuadros
        .map(([huella, r], i) => ({ huella, r, i }))
        .filter(({ r }) => !soloDudas || r.anterior || elementos(r).some(dudoso))
        .map(({ huella, r, i }) => tarjeta(huella, r, i)),
    );
    raiz.scrollTop = arriba;
  };

  const cambiar = async (huella: string, r: Recuadro) => {
    const nuevo: Recuadro = { ...r, anterior: "", fecha: new Date().toISOString() };
    await guardar(huella, nuevo);
    correcciones.recuadros[huella] = nuevo;
    pintar();
  };

  const tarjeta = (huella: string, r: Recuadro, i: number) => {
    const suyos = elementos(r);
    const error = h("p", { class: "error", role: "alert" });
    const confirmar = boton(
      "Todo está bien",
      async () => {
        confirmar.disabled = true;
        const renglones = r.renglones.map((f) => ({
          ...f,
          elementos: f.elementos.map((e) => (e.texto || e.tipo === "dibujo" ? corregir(e, e.tipo, e.texto) : e)),
        }));
        try {
          await cambiar(huella, { ...r, renglones });
        } catch (e) {
          error.textContent = motivo(e);
          confirmar.disabled = false;
        }
      },
      "secundario",
      "bien",
    );
    const vieja = r.anterior ? correcciones.recuadros[r.anterior] : undefined;
    return h(
      "section",
      { class: "recuadro" },
      h("header", {}, h("h3", {}, r.nombre || `Sección ${i + 1}`), confirmar),
      r.anterior &&
        h(
          "details",
          { class: "nota" },
          h("summary", {}, "Has cambiado este recuadro después de corregirlo. Ver la corrección anterior"),
          vieja
            ? h("ul", {}, ...elementos(vieja).map((e) => h("li", {}, lectura(e))))
            : h("p", {}, "Ya no está guardada."),
        ),
      error,
      h(
        "div",
        { class: "recuadro-cuerpo" },
        h("div", { class: "papel" }, tinta(suyos.flatMap((e) => e.trazos), "Tinta original del recuadro")),
        h(
          "ol",
          { class: "expresiones" },
          ...r.renglones.flatMap((f, fila) =>
            f.elementos.map((e, k) => {
              const estado = dudoso(e) ? "Duda" : e.revisado ? "Revisada" : "";
              return h(
                "li",
                {},
                h(
                  "button",
                  {
                    type: "button",
                    class: dudoso(e) ? "expresion duda" : "expresion",
                    onclick: () =>
                      editar(e, (nuevo) => {
                        const renglones = r.renglones.map((g, a) =>
                          a === fila ? { ...g, elementos: g.elementos.map((x, b) => (b === k ? nuevo : x)) } : g,
                        );
                        return cambiar(huella, { ...r, renglones });
                      }),
                  },
                  lectura(e),
                  estado && h("span", { class: "etiqueta" }, estado),
                ),
              );
            }),
          ),
        ),
      ),
    );
  };

  pintar();
  return raiz;
}

function motivo(e: unknown): string {
  return e instanceof Error && e.message ? e.message : "No se ha podido guardar. Inténtalo otra vez.";
}

/** Ventana para corregir una expresión. No deja guardar nada que no se pueda representar. */
export function editar(e: Elemento, guardar: (nuevo: Elemento) => Promise<void>): void {
  let tipo: Tipo = e.tipo;
  let turno = 0;
  const vista = h("div", { class: "vista-previa", "aria-live": "polite" });
  // la otra lectura y lo que se va a guardar, para señalar en rojo en qué no coinciden
  let deLaOtra: ReturnType<typeof piezas> = [];
  let deEsta: ReturnType<typeof piezas> = [];
  const comparar = () => deLaOtra.length && marcar(deLaOtra, deEsta);
  const otra: HTMLElement | "" = e.otra && lectura({ tipo: e.tipo, texto: e.otra, trazos: e.trazos }, () => {
    deLaOtra = piezas(otra as HTMLElement);
    comparar();
  });
  const error = h("p", { class: "error", role: "alert" });
  const caja = h("textarea", {
    id: "latex",
    rows: "3",
    autocapitalize: "off",
    autocomplete: "off",
    autocorrect: "off",
    spellcheck: "false",
  });
  caja.value = e.texto;
  const aceptar = h("button", { type: "submit", class: "principal" });
  const editor = h("div", { class: "campo" }, h("label", { for: "latex" }, "LaTeX"), teclas(caja, () => tipo === "frase"), caja);
  const segmentos = h("div", { class: "segmentos", role: "group", "aria-label": "Qué es" });
  const ayuda = h("div", { class: "ayuda" });
  const original = h("div", { class: "papel" }, tinta(e.trazos, "Tinta original"));
  const recorte = recortar(e.trazos, e.recorte, () => void comprobar());

  const comprobar = async () => {
    const yo = ++turno;
    segmentos.replaceChildren(
      ...TIPOS.map(([valor, nombre]) =>
        h(
          "button",
          { type: "button", "aria-pressed": String(tipo === valor), onclick: () => ((tipo = valor), void comprobar()) },
          nombre,
        ),
      ),
    );
    editor.hidden = tipo === "dibujo";
    editor.firstElementChild!.textContent = tipo === "frase" ? "Texto, con las fórmulas entre signos $" : "LaTeX";
    original.hidden = tipo === "dibujo";
    recorte.elemento.hidden = tipo !== "dibujo";
    const igual = tipo === "dibujo" ? String(recorte.valor() ?? "") === String(e.recorte ?? "") : caja.value === e.texto;
    aceptar.textContent = tipo === e.tipo && igual ? "Está bien así" : "Guardar";
    ayuda.replaceChildren(...(tipo === "dibujo" ? [] : barraInvertida(caja)));
    error.textContent = "";
    aceptar.disabled = false;
    if (tipo === "dibujo") return vista.replaceChildren(tinta(e.trazos, "Así quedará el dibujo", recorte.valor()));
    try {
      const nueva = h("div");
      await dibujar(nueva, tipo, caja.value);
      if (yo !== turno) return;
      vista.replaceChildren(nueva);
      if (!e.otra) return;
      deEsta = piezas(nueva);
      comparar();
    } catch (fallo) {
      if (yo !== turno) return;
      error.textContent = fallo instanceof LatexNoValido ? fallo.message : "No se puede representar.";
      aceptar.disabled = true;
    }
  };
  caja.addEventListener("input", () => void comprobar());

  const ventana = h(
    "dialog",
    { class: "editor", "aria-label": "Corregir una expresión" },
    h(
      "form",
      {
        method: "dialog",
        onsubmit: async (suceso: Event) => {
          suceso.preventDefault();
          if (aceptar.disabled) return;
          aceptar.disabled = true;
          try {
            await guardar(corregir(e, tipo, tipo === "dibujo" ? "" : caja.value.trim(), recorte.valor()));
            ventana.close();
          } catch (fallo) {
            error.textContent = motivo(fallo);
            aceptar.disabled = false;
          }
        },
      },
      h("header", {}, h("h2", {}, "Corregir"), botonIcono("Cerrar sin guardar", "cerrar", () => ventana.close())),
      original,
      otra &&
        h(
          "div",
          { class: "alternativa" },
          h("div", {}, h("small", {}, "La otra lectura dice (en rojo, lo que cambia)"), otra),
          boton("Usar esta", () => ((tipo = e.tipo), (caja.value = e.otra), void comprobar()), "secundario"),
        ),
      segmentos,
      recorte.elemento,
      editor,
      ayuda,
      h("small", {}, "Así quedará"),
      vista,
      error,
      h("footer", {}, aceptar),
    ),
  );
  ventana.addEventListener("close", () => ventana.remove());
  document.body.append(ventana);
  ventana.showModal();
  void comprobar();
}
