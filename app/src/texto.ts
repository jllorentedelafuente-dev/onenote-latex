/** Normaliza un título para buscar sin distinguir mayúsculas ni tildes. */
export function normalizar(texto: string): string {
  return texto.normalize("NFD").replace(/\p{M}/gu, "").toLocaleLowerCase("es").trim();
}
