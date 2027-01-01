/** Una expresión que es mitad texto y mitad dibujo: se parte en dos, cada una con sus trazos. */
import { corregir, type Elemento, type Recorte, type Trazo } from "./datos";

function limites(trazos: Trazo[]): Recorte {
  const puntos = trazos.flatMap((t) => t.puntos);
  const [xs, ys] = [puntos.map((p) => p[0]), puntos.map((p) => p[1])];
  const menor = (v: number[]) => v.reduce((a, b) => Math.min(a, b), Infinity);
  const mayor = (v: number[]) => v.reduce((a, b) => Math.max(a, b), -Infinity);
  return [menor(xs), menor(ys), mayor(xs), mayor(ys)];
}

/** Dentro del marco queda cada trazo que tiene allí más de la mitad de sus puntos: ninguno se corta. */
export function repartir(trazos: Trazo[], marco: Recorte | null): { dibujo: Trazo[]; texto: Trazo[] } {
  if (!marco || !trazos.length) return { dibujo: trazos, texto: [] };
  const [x0, y0] = limites(trazos);
  const dentro = (t: Trazo) =>
    t.puntos.filter(([x, y]) => x >= x0 + marco[0] && x <= x0 + marco[2] && y >= y0 + marco[1] && y <= y0 + marco[3])
      .length * 2 > t.puntos.length;
  return { dibujo: trazos.filter(dentro), texto: trazos.filter((t) => !dentro(t)) };
}

/** Por dónde empezar: alrededor del trazo más grande, que suele ser del dibujo. */
export function marcoInicial(trazos: Trazo[]): Recorte | null {
  if (trazos.length < 2) return null;
  const [x0, y0, x1, y1] = limites(trazos);
  const tamano = (t: Trazo) => {
    const [a, b, c, d] = limites([t]);
    return Math.hypot(c - a, d - b);
  };
  const [a, b, c, d] = limites([trazos.reduce((m, t) => (tamano(t) > tamano(m) ? t : m))]);
  const aire = 60;
  return [
    Math.max(a - aire, x0 - aire) - x0,
    Math.max(b - aire, y0 - aire) - y0,
    Math.min(c + aire, x1 + aire) - x0,
    Math.min(d + aire, y1 + aire) - y0,
  ];
}

/** Sin `texto`, lo lee la siguiente sincronización. */
export function separar(e: Elemento, marco: Recorte | null, texto: string | null): Elemento[] {
  const partes = repartir(e.trazos, marco);
  const separado = e.separado ?? new Date().toISOString();
  const escrito: Elemento = { ...corregir(e, "frase", texto ?? ""), trazos: partes.texto, separado };
  if (texto === null) {
    Object.assign(escrito, { confianza: 0, revisado: false, leer: crypto.randomUUID(), original: e.original ?? e });
    delete escrito.antes;
  }
  const dibujo: Elemento = { ...corregir({ ...e, color: "" }, "dibujo", "", null), trazos: partes.dibujo, separado };
  delete dibujo.antes;
  delete dibujo.original;
  // en el orden en que se leen: de izquierda a derecha si están a la misma altura; si no, de arriba abajo
  const [t, d] = [limites(partes.texto), limites(partes.dibujo)];
  const alLado = Math.min(t[3], d[3]) - Math.max(t[1], d[1]) > Math.min(t[3] - t[1], d[3] - d[1]) / 2;
  const eje = alLado ? 0 : 1;
  return d[eje] + d[eje + 2]! < t[eje] + t[eje + 2]! ? [dibujo, escrito] : [escrito, dibujo];
}

/** Pide que la próxima sincronización lea otra vez esta tinta, diga lo que diga la lectura de ahora. */
export function releer(e: Elemento): Elemento {
  const { antes: _, ...resto } = e;
  return { ...resto, tipo: "formula", texto: "", otra: "", confianza: 0, revisado: false, recorte: null, leer: crypto.randomUUID(), original: e.original ?? e };
}

/** Deshace la separación: vuelve a ser la expresión que era, con el texto que se haya escrito a mano. */
export function juntar(elementos: Elemento[], separado: string): Elemento[] {
  const partes = elementos.filter((e) => e.separado === separado);
  const base = partes.find((e) => e.tipo !== "dibujo") ?? partes[0];
  if (!base) return elementos;
  // si se separó más de una vez, la primera es la que lo tiene todo
  const antes = partes.flatMap((e) => e.original ?? []).sort((a, b) => b.trazos.length - a.trazos.length)[0];
  const entera: Elemento = antes ?? { ...base, trazos: partes.flatMap((e) => e.trazos), recorte: null };
  if (!antes) delete entera.separado;
  const primera = elementos.indexOf(partes[0]!);
  return elementos.flatMap((e, i) => (i === primera ? [entera] : partes.includes(e) ? [] : [e]));
}
