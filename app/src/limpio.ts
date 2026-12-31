/** Lo que se exporta sale sin las interrogaciones de las dudas: solo sirven para revisar en la app. */
import { decodePDFRawStream, PDFArray, PDFDict, PDFDocument, PDFName, PDFNumber, PDFRawStream, PDFRef } from "pdf-lib";

// El color de la marca (`\duda` en documento.py). Ninguna tinta puede tenerlo: las suyas salen de #RRGGBB.
const MARCA = /0\.9 0\.45 0 rg 0\.9 0\.45 0 RG\s([\s\S]*?)(?=\s(?:[\d.]+ g|[\d.]+ [\d.]+ [\d.]+ rg)\b)/g;

const aTexto = (b: Uint8Array) => {
  let t = "";
  for (let i = 0; i < b.length; i += 8192) t += String.fromCharCode(...b.subarray(i, i + 8192));
  return t;
};
const aBytes = (t: string) => Uint8Array.from(t, (c) => c.charCodeAt(0));

const ultimaLetra = (t: string) => [...t.matchAll(/\/([^\s/]+) [\d.]+ Tf/g)].at(-1)?.[1];

/** Cambia cada interrogación por un hueco igual de ancho, para que lo que sigue no se mueva. */
export function quitarMarcas(contenido: string, ancho: (letra: string) => number): string {
  return contenido.replace(MARCA, (todo: string, dentro: string, sitio: number) => {
    // si la letra ya era esa, el PDF no la repite: vale la última elegida
    const letra = ultimaLetra(dentro.split("(?)")[0]!) ?? ultimaLetra(contenido.slice(0, sitio));
    const limpio = letra ? dentro.replace("(?)", ` ${-ancho(letra)} `) : dentro;
    if (limpio.includes("(?)") || limpio === dentro) throw new Error("No se han podido quitar las marcas de duda.");
    return todo.replace(dentro, () => limpio);
  });
}

export async function pdfLimpio(pdf: Uint8Array): Promise<Uint8Array> {
  const documento = await PDFDocument.load(pdf, { updateMetadata: false });
  let cambiado = false;
  for (const hoja of documento.getPages()) {
    const letras = hoja.node.Resources()?.lookupMaybe(PDFName.of("Font"), PDFDict);
    const ancho = (nombre: string) => {
      const letra = letras?.lookup(PDFName.of(nombre), PDFDict);
      const primera = letra?.lookup(PDFName.of("FirstChar"), PDFNumber).asNumber() ?? 0;
      const anchos = letra?.lookup(PDFName.of("Widths"), PDFArray);
      if (!anchos) throw new Error("No se han podido quitar las marcas de duda.");
      return anchos.lookup("?".charCodeAt(0) - primera, PDFNumber).asNumber();
    };
    const contenido = hoja.node.get(PDFName.of("Contents"));
    const partes = contenido instanceof PDFArray ? contenido.asArray() : [contenido];
    for (const ref of partes) {
      const trozo = ref instanceof PDFRef ? documento.context.lookup(ref) : undefined;
      if (!(ref instanceof PDFRef) || !(trozo instanceof PDFRawStream)) continue;
      const antes = aTexto(decodePDFRawStream(trozo).decode());
      const despues = quitarMarcas(antes, ancho);
      if (despues === antes) continue;
      documento.context.assign(ref, documento.context.flateStream(aBytes(despues)));
      cambiado = true;
    }
  }
  return cambiado ? documento.save() : pdf;
}

export function texLimpio(tex: Uint8Array): Uint8Array {
  const texto = new TextDecoder().decode(tex);
  const cuerpo = texto.indexOf("\\begin{document}");
  return new TextEncoder().encode(texto.slice(0, cuerpo) + texto.slice(cuerpo).replaceAll("\\duda ", ""));
}
