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
import { dibujar, dudoso, LatexNoValido, problema } from "./formula";
import { recortar } from "./recortar";
import { repetidas, resolver, type Duda } from "./repetidas";
import { juntar, marcoInicial, releer, repartir, separar } from "./separar";

/** Guarda los recuadros corregidos, por su huella. Lanza un error si no se ha podido. */
export type Guardar = (cambios: Record<string, Recuadro>) => Promise<void>;

/** «mixto» solo existe en la ventana: al guardar se separa en un texto y un dibujo. */
type Modo = Tipo | "mixto";

const TIPOS: [Modo, string][] = [
  ["formula", "Fórmula"],
  ["frase", "Texto"],
  ["dibujo", "Dibujo"],
  ["mixto", "Texto y dibujo"],
];

const elementos = (r: Recuadro) => r.renglones.flatMap((f) => f.elementos);

function lectura(e: Pick<Elemento, "tipo" | "texto" | "trazos" | "recorte" | "leer">, alDibujar = () => {}): HTMLElement {
  const sitio = h("span", { class: "lectura" });
  if (e.leer) {
    sitio.append(tinta(e.trazos, "Texto que se leerá solo"));
  } else if (e.tipo === "dibujo") {
    sitio.append(tinta(e.trazos, "Dibujo: se copia tal cual", e.recorte));
  } else {
    dibujar(sitio, e.tipo, e.texto)
      .catch(() => sitio.replaceChildren(e.texto ? h("code", {}, e.texto) : h("em", {}, "No se ha podido leer")))
      .then(alDibujar);
  }
  return sitio;
}

export function revision(leidos: Record<string, Recuadro>, correcciones: Correcciones, guardar: Guardar, partes?: Record<string, Recuadro>): HTMLElement {
  const raiz = h("div", { class: "revision", tabindex: "0", role: "region", "aria-label": "Revisión" });
  let soloDudas = true;
  let hecho: { texto: string; antes: Record<string, Recuadro> } | null = null; // lo último resuelto de golpe

  const pintar = () => {
    const arriba = raiz.scrollTop;
    const recuadros = Object.entries(leidos).map(([huella, r]) => [huella, vigente(huella, r, correcciones, partes)] as const);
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
      panel(recuadros),
      ...recuadros
        .map(([huella, r], i) => ({ huella, r, i }))
        .filter(({ r }) => !soloDudas || r.anterior || elementos(r).some(dudoso))
        .map(({ huella, r, i }) => tarjeta(huella, r, i)),
    );
    raiz.scrollTop = arriba;
  };

  const cambiarVarios = async (cambios: Record<string, Recuadro>) => {
    const fecha = new Date().toISOString();
    const nuevos = Object.fromEntries(Object.entries(cambios).map(([huella, r]) => [huella, { ...r, anterior: "", fecha }]));
    await guardar(nuevos);
    Object.assign(correcciones.recuadros, nuevos);
    pintar();
  };
  const cambiar = (huella: string, r: Recuadro) => {
    hecho = null; // deshacer lo de antes se llevaría por delante este cambio
    return cambiarVarios({ [huella]: r });
  };

  /** Las dudas que se repiten, para resolver cada una en toda la página a la vez. */
  const panel = (recuadros: (readonly [string, Recuadro])[]): HTMLElement | "" => {
    const todos = recuadros.flatMap(([, r]) => elementos(r));
    const dudas = repetidas(todos);
    if (!dudas.length && !hecho) return "";
    const error = h("p", { class: "error", role: "alert" });
    const intentar = async (cambios: Record<string, Recuadro>, despues: typeof hecho) => {
      const previo = hecho;
      hecho = despues;
      try {
        await cambiarVarios(cambios);
      } catch (e) {
        hecho = previo;
        error.textContent = motivo(e);
      }
    };
    const aplicar = async (duda: Duda, nuevo: string) => {
      const cambios: Record<string, Recuadro> = {};
      const antes: Record<string, Recuadro> = {};
      let cuantas = 0;
      for (const [huella, r] of recuadros) {
        const renglones = r.renglones.map((f) => ({ ...f, elementos: f.elementos.map((e) => resolver(e, duda, nuevo)) }));
        const suyas = renglones.flatMap((f, i) => f.elementos.filter((e, k) => e !== r.renglones[i]!.elementos[k])).length;
        if (!suyas) continue;
        cuantas += suyas;
        [cambios[huella], antes[huella]] = [{ ...r, renglones }, r];
      }
      if (!cuantas) return void (error.textContent = "Ese símbolo no se puede poner ahí. Corrígelas una a una.");
      await intentar(cambios, { texto: `Cambiado en ${cuantas} ${cuantas === 1 ? "expresión" : "expresiones"}.`, antes });
    };
    return h(
      "section",
      { class: "recuadro repetidas", "aria-label": "Dudas que se repiten" },
      hecho &&
        h("p", { class: "hecho", role: "status" }, `${hecho.texto} `, boton("Deshacer", () => hecho && void intentar(hecho.antes, null), "enlace")),
      dudas.length > 0 && h("h3", {}, "Dudas que se repiten"),
      dudas.length > 0 && h("p", { class: "nota" }, "Elige qué símbolo es y se cambia en todas a la vez."),
      error,
      dudas.length > 0 &&
        h("ul", {}, ...dudas.map((d) => repetida(d, d.donde.map((i) => todos[i]!), (nuevo) => aplicar(d, nuevo)))),
    );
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
              const estado = e.leer ? "Se leerá solo" : dudoso(e) ? "Duda" : e.revisado ? "Revisada" : "";
              return h(
                "li",
                {},
                h(
                  "button",
                  {
                    type: "button",
                    class: dudoso(e) ? "expresion duda" : "expresion",
                    onclick: () => {
                      const poner = (nuevos: Elemento[]) =>
                        cambiar(huella, {
                          ...r,
                          renglones: r.renglones.map((g, a) => (a === fila ? { ...g, elementos: nuevos } : g)),
                        });
                      const { separado } = e;
                      editar(
                        e,
                        (partes) => poner(f.elementos.flatMap((x, b) => (b === k ? partes : [x]))),
                        separado ? () => poner(juntar(f.elementos, separado)) : undefined,
                      );
                    },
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

/** Un símbolo suelto, tal como se imprime. */
function signo(latex: string): HTMLElement {
  const sitio = h("span", { class: "signo" }, latex);
  dibujar(sitio, "formula", latex).catch(() => {});
  return sitio;
}

function repetida(d: Duda, donde: Elemento[], elegir: (nuevo: string) => Promise<void>): HTMLElement {
  const fila = h("li", {});
  const con = async (nuevo: string) => {
    const botones = [...fila.querySelectorAll("button")];
    botones.forEach((b) => (b.disabled = true));
    await elegir(nuevo);
    botones.forEach((b) => (b.disabled = false));
  };
  const error = h("p", { class: "error", role: "alert" });
  const caja = h("input", {
    type: "text",
    "aria-label": "Otro símbolo, en LaTeX",
    placeholder: "\\theta",
    autocapitalize: "off",
    autocomplete: "off",
    autocorrect: "off",
    spellcheck: "false",
  });
  const otro = h(
    "form",
    {
      class: "otro",
      hidden: true,
      onsubmit: (suceso: Event) => {
        suceso.preventDefault();
        const nuevo = caja.value.trim().replace(/^\/(?=[A-Za-z]{2})/, "\\");
        error.textContent = problema("formula", nuevo);
        if (!error.textContent) void con(nuevo);
      },
    },
    caja,
    h("button", { type: "submit", class: "secundario" }, "Cambiar todas"),
  );
  const abrirOtro = boton("Otro…", () => {
    otro.hidden = !otro.hidden;
    if (!otro.hidden) caja.focus();
  }, "enlace");
  const ver = h("details", {}, h("summary", {}, "Ver dónde"));
  ver.addEventListener("toggle", () => {
    if (ver.open && ver.children.length === 1) ver.append(...donde.map((e) => h("div", { class: "papel" }, tinta(e.trazos, "Tinta original"))));
  });
  fila.append(
    h(
      "div",
      { class: "opciones" },
      h("span", { class: "veces" }, `${d.veces} veces`),
      ...d.opciones.map((s) => {
        const b = h("button", { type: "button", class: "secundario", "aria-label": `En todas: ${s}`, onclick: () => void con(s) }, signo(s));
        return b;
      }),
      abrirOtro,
    ),
    otro,
    error,
    ver,
  );
  return fila;
}

function motivo(e: unknown): string {
  return e instanceof Error && e.message ? e.message : "No se ha podido guardar. Inténtalo otra vez.";
}

/** Ventana para corregir una expresión. No deja guardar nada que no se pueda representar. */
export function editar(
  e: Elemento,
  guardar: (partes: Elemento[]) => Promise<void>,
  rehacer?: () => Promise<void>,
): void {
  let tipo: Modo = e.tipo;
  let turno = 0;
  let aMano = false; // en «Texto y dibujo», quien quiera puede escribir el texto en vez de esperar a que se lea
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
  const editor = h("div", { class: "campo" }, h("label", { for: "latex" }, "LaTeX"), teclas(caja, () => tipo === "frase" || tipo === "mixto"), caja);
  const segmentos = h("div", { class: "segmentos", role: "group", "aria-label": "Qué es" });
  const ayuda = h("div", { class: "ayuda" });
  const pedirlo = boton("", () => ((aMano = !aMano), void comprobar()), "enlace");
  const original = h("div", { class: "papel" }, tinta(e.trazos, "Tinta original"));
  const recorte = recortar(e.trazos, e.recorte, () => void comprobar());
  const marco = recortar(
    e.trazos,
    marcoInicial(e.trazos),
    () => void comprobar(),
    "Encierra el dibujo con el marco: se copiará tal cual. El texto que quede fuera se leerá solo.",
    false,
  );
  // en un texto las fórmulas van entre signos $; al cambiar de modo no hay que escribirlos ni quitarlos a mano
  const elegir = (nuevo: Modo) => {
    const sola = /^\$([^$]*)\$$/.exec(caja.value.trim());
    if (tipo === "formula" && nuevo === "mixto" && caja.value.trim() && !caja.value.includes("$")) caja.value = `$${caja.value.trim()}$`;
    else if (tipo === "mixto" && nuevo === "formula" && sola) caja.value = sola[1]!;
    tipo = nuevo;
    void comprobar();
  };

  const comprobar = async () => {
    const yo = ++turno;
    segmentos.replaceChildren(
      ...TIPOS.map(([valor, nombre]) =>
        h(
          "button",
          { type: "button", "aria-pressed": String(tipo === valor), onclick: () => elegir(valor) },
          nombre,
        ),
      ),
    );
    const solo = tipo === "mixto" && !aMano;
    editor.hidden = tipo === "dibujo" || solo;
    pedirlo.hidden = tipo !== "mixto";
    pedirlo.textContent = aMano ? "Mejor que se lea solo" : "Prefiero escribir yo el texto";
    editor.firstElementChild!.textContent = tipo === "frase" || tipo === "mixto" ? "Texto, con las fórmulas entre signos $" : "LaTeX";
    original.hidden = tipo === "dibujo" || tipo === "mixto";
    marco.elemento.hidden = tipo !== "mixto";
    recorte.elemento.hidden = tipo !== "dibujo";
    const igual = tipo === "dibujo" ? String(recorte.valor() ?? "") === String(e.recorte ?? "") : caja.value === e.texto;
    aceptar.textContent = tipo === e.tipo && igual ? "Está bien así" : "Guardar";
    ayuda.replaceChildren(...(tipo === "dibujo" || solo ? [] : barraInvertida(caja)));
    error.textContent = "";
    aceptar.disabled = false;
    if (tipo === "dibujo") return vista.replaceChildren(tinta(e.trazos, "Así quedará el dibujo", recorte.valor()));
    try {
      const nueva = h("div");
      const partes = tipo === "mixto" ? repartir(e.trazos, marco.valor()) : null;
      if (partes && !partes.dibujo.length) throw new LatexNoValido("Dentro del marco no hay nada: ponlo alrededor del dibujo.");
      if (partes && !partes.texto.length) throw new LatexNoValido("Todo ha quedado dentro del marco. Si es solo un dibujo, elige «Dibujo».");
      if (partes && solo) {
        return vista.replaceChildren(
          h("small", {}, "Este texto se leerá en la próxima sincronización:"),
          tinta(partes.texto, "Texto que se leerá solo"),
          h("small", {}, "Y este dibujo se copiará tal cual:"),
          tinta(partes.dibujo, "Así quedará el dibujo"),
        );
      }
      await dibujar(nueva, tipo === "formula" ? "formula" : "frase", caja.value);
      if (yo !== turno) return;
      if (partes) return vista.replaceChildren(nueva, tinta(partes.dibujo, "Así quedará el dibujo"));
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
            const texto = caja.value.trim();
            await guardar(
              tipo === "mixto"
                ? separar(e, marco.valor(), aMano ? texto : null)
                : [corregir(e, tipo, tipo === "dibujo" ? "" : texto, recorte.valor())],
            );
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
      marco.elemento,
      pedirlo,
      editor,
      ayuda,
      h("small", {}, "Así quedará"),
      vista,
      error,
      h(
        "footer",
        {},
        !e.leer &&
          boton("Volver a leer", async () => {
            try {
              await guardar([releer(e)]);
              ventana.close();
            } catch (fallo) {
              error.textContent = motivo(fallo);
            }
          }, "enlace"),
        rehacer &&
          boton("Volver a juntar", async () => {
            try {
              await rehacer();
              ventana.close();
            } catch (fallo) {
              error.textContent = motivo(fallo);
            }
          }, "enlace"),
        aceptar,
      ),
    ),
  );
  ventana.addEventListener("close", () => ventana.remove());
  document.body.append(ventana);
  ventana.showModal();
  void comprobar();
}
