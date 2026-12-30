/** Une varios PDF en uno, dentro del propio iPad: índice, numeración seguida y cada página en hoja nueva. */
import { PDFDocument, PDFName, rgb, StandardFonts, type PDFFont, type PDFPage } from "pdf-lib";

export interface Parte {
  titulo: string;
  detalle: string;
  pdf: Uint8Array;
}

const [ANCHO, ALTO, MARGEN] = [595.28, 841.89, 62]; // A4 y los márgenes de documento.py
const [LETRA, PASO, POR_HOJA] = [11, 26, 25];
const PIE = 21; // altura a la que LaTeX pone el número de página
const NEGRO = rgb(0, 0, 0);
const GRIS = rgb(0.4, 0.4, 0.4);

/** Las letras de un PDF corriente no incluyen las griegas: esas van con la fuente de símbolos. */
class Rotulo {
  constructor(private fuentes: PDFFont[]) {}

  private trozos(texto: string): [string, PDFFont][] {
    const salida: [string, PDFFont][] = [];
    for (const c of texto.normalize("NFC").replace(/\s+/g, " ")) {
      const fuente = this.fuentes.find((f) => f.getCharacterSet().includes(c.codePointAt(0)!));
      const [letra, suya] = fuente ? [c, fuente] : ["?", this.fuentes[0]!];
      const ultimo = salida.at(-1);
      if (ultimo?.[1] === suya) ultimo[0] += letra;
      else salida.push([letra, suya]);
    }
    return salida;
  }

  ancho(texto: string, cuerpo: number): number {
    return this.trozos(texto).reduce((s, [t, f]) => s + f.widthOfTextAtSize(t, cuerpo), 0);
  }

  recortar(texto: string, cuerpo: number, maximo: number): string {
    if (this.ancho(texto, cuerpo) <= maximo) return texto;
    const letras = [...texto];
    while (letras.length && this.ancho(`${letras.join("")}…`, cuerpo) > maximo) letras.pop();
    return `${letras.join("").trimEnd()}…`;
  }

  poner(hoja: PDFPage, texto: string, x: number, y: number, cuerpo: number, color = NEGRO): void {
    for (const [t, font] of this.trozos(texto)) {
      hoja.drawText(t, { x, y, size: cuerpo, font, color });
      x += font.widthOfTextAtSize(t, cuerpo);
    }
  }
}

export async function unir(titulo: string, partes: Parte[]): Promise<{ pdf: Uint8Array; hojas: number }> {
  const junto = await PDFDocument.create();
  junto.setTitle(titulo);
  const [normal, negrita, simbolos] = await Promise.all(
    [StandardFonts.TimesRoman, StandardFonts.TimesRomanBold, StandardFonts.Symbol].map((f) => junto.embedFont(f)),
  );
  const [texto, fuerte] = [new Rotulo([normal!, simbolos!]), new Rotulo([negrita!, simbolos!])];
  const indice = Array.from({ length: Math.ceil(partes.length / POR_HOJA) }, () => junto.addPage([ANCHO, ALTO]));

  const primeras: PDFPage[] = [];
  for (const parte of partes) {
    const suyo = await PDFDocument.load(parte.pdf);
    const hojas = await junto.copyPages(suyo, suyo.getPageIndices());
    for (const hoja of hojas) {
      junto.addPage(hoja);
      // tapa el número que traía: ahora se cuenta desde el principio
      hoja.drawRectangle({ x: hoja.getWidth() / 2 - 25, y: PIE - 6, width: 50, height: 18, color: rgb(1, 1, 1) });
    }
    primeras.push(hojas[0]!);
  }

  const todas = junto.getPages();
  todas.forEach((hoja, i) => {
    const n = String(i + 1);
    texto.poner(hoja, n, (hoja.getWidth() - texto.ancho(n, 10)) / 2, PIE, 10);
  });

  const rotulo = fuerte.recortar(titulo, 18, ANCHO - 2 * MARGEN);
  fuerte.poner(indice[0]!, rotulo, (ANCHO - fuerte.ancho(rotulo, 18)) / 2, ALTO - 80, 18);
  indice.forEach((hoja, h) => {
    const enlaces = partes.slice(h * POR_HOJA, (h + 1) * POR_HOJA).map((parte, k) => {
      const destino = primeras[h * POR_HOJA + k]!;
      const y = ALTO - 130 - k * PASO;
      const n = String(todas.indexOf(destino) + 1);
      const detalle = texto.recortar(parte.detalle, 9, 170);
      const libre = ANCHO - 2 * MARGEN - 40 - texto.ancho(detalle, 9) - 10;
      const nombre = texto.recortar(parte.titulo, LETRA, libre);
      texto.poner(hoja, nombre, MARGEN, y, LETRA);
      texto.poner(hoja, detalle, MARGEN + texto.ancho(nombre, LETRA) + 10, y, 9, GRIS);
      texto.poner(hoja, n, ANCHO - MARGEN - texto.ancho(n, LETRA), y, LETRA);
      return junto.context.register(
        junto.context.obj({
          Type: "Annot",
          Subtype: "Link",
          Rect: [MARGEN, y - 7, ANCHO - MARGEN, y + 15],
          Border: [0, 0, 0],
          Dest: [destino.ref, "Fit"],
        }),
      );
    });
    hoja.node.set(PDFName.of("Annots"), junto.context.obj(enlaces));
  });
  return { pdf: await junto.save(), hojas: todas.length };
}
