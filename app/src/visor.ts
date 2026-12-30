/** Hojas que se desplazan y se amplían con dos dedos: el PDF o el dibujo del original. */
import { h } from "./dom";

const MAXIMO = 6;
const PIXELES = 12_000_000; // Safari no dibuja lienzos mucho mayores
const MARGEN = 16;

interface Hoja {
  caja: HTMLElement;
  proporcion: number; // alto entre ancho
  pintar?: (ancho: number) => Promise<void>;
  pintada: number;
}

export class Visor {
  readonly elemento = h("div", { class: "visor", tabindex: "0", role: "region" });
  private hojas: Hoja[] = [];
  private zoom = 1;
  private espera = 0;
  private turno = 0;
  private soltar: (() => void) | null = null;
  private ancho = 0;
  private sitio = [0, 0]; // el navegador recorta el desplazamiento antes de avisar del giro

  constructor(nombre: string, private alCambiar: (zoom: number) => void = () => {}) {
    this.elemento.setAttribute("aria-label", nombre);
    new ResizeObserver(() => this.girar()).observe(this.elemento);
    this.elemento.addEventListener("scroll", () => {
      this.sitio = [this.elemento.scrollLeft, this.elemento.scrollTop];
      this.luego();
    }, { passive: true });
    this.gestos();
  }

  async pdf(datos: Uint8Array): Promise<void> {
    const turno = this.vaciar();
    const pdfjs = await import("./pdf");
    const documento = await pdfjs.abrir(datos.slice());
    if (turno !== this.turno) return void documento.loadingTask.destroy();
    this.soltar = () => void documento.loadingTask.destroy();
    for (let n = 1; n <= documento.numPages; n++) {
      const pagina = await documento.getPage(n);
      if (turno !== this.turno) return;
      const base = pagina.getViewport({ scale: 1 });
      const lienzo = h("canvas", { role: "img", "aria-label": `Hoja ${n} de ${documento.numPages}` });
      const pintar = async (ancho: number) => {
        const puntos = ancho * Math.min(devicePixelRatio || 1, 3);
        const tope = Math.sqrt(PIXELES / (base.height / base.width));
        const vista = pagina.getViewport({ scale: Math.min(puntos, tope) / base.width });
        // se pinta aparte y se cambia de golpe: así no parpadea al ampliar
        const nuevo = document.createElement("canvas");
        nuevo.width = Math.round(vista.width);
        nuevo.height = Math.round(vista.height);
        await pagina.render({ canvas: nuevo, viewport: vista }).promise;
        lienzo.width = nuevo.width;
        lienzo.height = nuevo.height;
        lienzo.getContext("2d")!.drawImage(nuevo, 0, 0);
        nuevo.width = 0;
      };
      this.poner({ caja: h("div", { class: "hoja" }, lienzo), proporcion: base.height / base.width, pintar, pintada: 0 });
    }
  }

  async dibujo(svg: Uint8Array, nombre: string): Promise<void> {
    const turno = this.vaciar();
    // como imagen, un SVG no puede ejecutar nada ni pedir otros archivos
    const url = URL.createObjectURL(new Blob([svg.slice()], { type: "image/svg+xml" }));
    const imagen = h("img", { src: url, alt: nombre });
    await imagen.decode().catch(() => {});
    if (turno !== this.turno) return URL.revokeObjectURL(url);
    this.soltar = () => URL.revokeObjectURL(url);
    const caja = /viewBox="\S+ \S+ (\S+) (\S+)"/.exec(new TextDecoder().decode(svg.slice(0, 300)));
    const proporcion = caja ? Number(caja[2]) / Number(caja[1]) : 1.4;
    this.poner({ caja: h("div", { class: "hoja" }, imagen), proporcion, pintada: 0 });
  }

  vaciar(): number {
    this.soltar?.();
    this.soltar = null;
    this.hojas = [];
    this.zoom = 1;
    this.sitio = [0, 0];
    this.elemento.replaceChildren();
    this.alCambiar(1);
    return ++this.turno;
  }

  /** `x` e `y`, desde la esquina del visor, son el punto que no debe moverse. */
  ampliar(zoom: number, x = this.elemento.clientWidth / 2, y = this.elemento.clientHeight / 2): void {
    const nuevo = Math.min(MAXIMO, Math.max(1, zoom));
    const e = this.elemento;
    const veces = nuevo / this.zoom;
    const [izquierda, arriba] = [(e.scrollLeft + x) * veces - x, (e.scrollTop + y) * veces - y];
    this.zoom = nuevo;
    this.medir();
    e.scrollTo(izquierda, arriba);
    this.alCambiar(nuevo);
    this.luego();
  }

  acercar(): void {
    this.ampliar(this.zoom * 1.4);
  }

  alejar(): void {
    this.ampliar(this.zoom / 1.4);
  }

  private poner(hoja: Hoja): void {
    this.hojas.push(hoja);
    this.elemento.append(hoja.caja);
    this.medir();
    this.luego();
  }

  private medir(): void {
    const ancho = Math.max(this.elemento.clientWidth - 2 * MARGEN, 100) * this.zoom;
    for (const { caja, proporcion } of this.hojas) {
      caja.style.width = `${ancho}px`;
      caja.style.height = `${ancho * proporcion}px`;
    }
    this.ancho = ancho;
  }

  /** Al girar el iPad o cambiar de tamaño se sigue viendo la misma parte. */
  private girar(): void {
    const e = this.elemento;
    if (!e.clientWidth || !this.hojas.length) return;
    const antes = this.ancho;
    this.medir();
    const veces = antes ? this.ancho / antes : 1;
    if (veces !== 1) e.scrollTo(this.sitio[0]! * veces, this.sitio[1]! * veces);
    this.luego();
  }

  private luego(): void {
    clearTimeout(this.espera);
    this.espera = window.setTimeout(() => void this.pintar(), 120);
  }

  private async pintar(): Promise<void> {
    const { scrollTop, clientHeight } = this.elemento;
    for (const hoja of this.hojas) {
      const y = hoja.caja.offsetTop;
      const cerca = y < scrollTop + 2 * clientHeight && y + hoja.caja.offsetHeight > scrollTop - clientHeight;
      if (!cerca || !hoja.pintar || hoja.pintada === this.ancho) continue;
      hoja.pintada = this.ancho;
      await hoja.pintar(this.ancho).catch(() => (hoja.pintada = 0));
    }
  }

  private gestos(): void {
    const e = this.elemento;
    const desde = (m: { clientX: number; clientY: number }): [number, number] => {
      const caja = e.getBoundingClientRect();
      return [m.clientX - caja.left, m.clientY - caja.top];
    };
    // dos dedos: se mide la separación, que funciona igual en cualquier navegador
    let inicio: { zoom: number; separados: number } | null = null;
    const separacion = (t: TouchList) =>
      Math.hypot(t[0]!.clientX - t[1]!.clientX, t[0]!.clientY - t[1]!.clientY);
    e.addEventListener("touchstart", (m) => {
      if (m.touches.length === 2) inicio = { zoom: this.zoom, separados: separacion(m.touches) };
    }, { passive: true });
    e.addEventListener("touchmove", (m) => {
      if (!inicio || m.touches.length !== 2) return;
      m.preventDefault();
      const [a, b] = [m.touches[0]!, m.touches[1]!];
      const medio = { clientX: (a.clientX + b.clientX) / 2, clientY: (a.clientY + b.clientY) / 2 };
      this.ampliar((inicio.zoom * separacion(m.touches)) / inicio.separados, ...desde(medio));
    }, { passive: false });
    e.addEventListener("touchend", () => (inicio = null), { passive: true });
    e.addEventListener("dblclick", (m) => this.ampliar(this.zoom > 1.05 ? 1 : 2.2, ...desde(m)));
    e.addEventListener("wheel", (m) => {
      if (!m.ctrlKey) return;
      m.preventDefault();
      this.ampliar(this.zoom * Math.exp(-m.deltaY / 200), ...desde(m));
    }, { passive: false });
  }
}
