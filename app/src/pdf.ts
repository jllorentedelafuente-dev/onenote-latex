import { getDocument, GlobalWorkerOptions, type PDFDocumentProxy } from "pdfjs-dist/legacy/build/pdf.min.mjs";
import obrero from "pdfjs-dist/legacy/build/pdf.worker.min.mjs?url";

GlobalWorkerOptions.workerSrc = obrero;

export function abrir(data: Uint8Array): Promise<PDFDocumentProxy> {
  return getDocument({ data, enableXfa: false }).promise;
}
