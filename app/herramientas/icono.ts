/** Dibuja el icono de la app: una integral dentro de un recuadro. Así no hay que guardar imágenes. */
import { deflateSync } from "node:zlib";

type Punto = [number, number];
const RECUADRO: Punto[] = [[0.22, 0.22], [0.78, 0.22], [0.78, 0.78], [0.22, 0.78], [0.22, 0.22]];
const INTEGRAL: Punto[] = Array.from({ length: 41 }, (_, i): Punto => {
  const t = i / 20 - 1; // de abajo arriba
  const gancho = Math.sign(t) * Math.max(0, Math.abs(t) - 0.72) ** 1.5 * 0.75;
  return [0.5 + 0.05 * t + gancho, 0.5 - 0.2 * Math.sin((t * Math.PI) / 2)];
});

function distancia(x: number, y: number, linea: Punto[]): number {
  let menor = 9;
  for (let i = 1; i < linea.length; i++) {
    const [[a, b], [c, d]] = [linea[i - 1]!, linea[i]!];
    const [u, v] = [c - a, d - b];
    const k = Math.min(1, Math.max(0, ((x - a) * u + (y - b) * v) / (u * u + v * v || 1)));
    menor = Math.min(menor, Math.hypot(x - a - k * u, y - b - k * v));
  }
  return menor;
}

function crc(datos: Uint8Array): number {
  let c = ~0;
  for (const b of datos) {
    c ^= b;
    for (let k = 0; k < 8; k++) c = c & 1 ? (c >>> 1) ^ 0xedb88320 : c >>> 1;
  }
  return ~c >>> 0;
}

function parte(tipo: string, datos: Uint8Array): Buffer {
  const cuerpo = Buffer.concat([Buffer.from(tipo, "latin1"), datos]);
  const [largo, suma] = [Buffer.alloc(4), Buffer.alloc(4)];
  largo.writeUInt32BE(datos.length);
  suma.writeUInt32BE(crc(cuerpo));
  return Buffer.concat([largo, cuerpo, suma]);
}

export function icono(lado: number): Buffer {
  const [fondo, trazo] = [[0x24, 0x47, 0xc4], [0xff, 0xff, 0xff]];
  const filas = Buffer.alloc(lado * (1 + lado * 3));
  for (let j = 0; j < lado; j++) {
    for (let i = 0; i < lado; i++) {
      const [x, y] = [(i + 0.5) / lado, (j + 0.5) / lado];
      const borde = Math.max(0.018 - distancia(x, y, RECUADRO), 0.027 - distancia(x, y, INTEGRAL));
      const cubre = Math.min(1, Math.max(0, borde * lado + 0.5));
      for (let k = 0; k < 3; k++) {
        filas[j * (1 + lado * 3) + 1 + i * 3 + k] = Math.round(fondo[k]! + (trazo[k]! - fondo[k]!) * cubre);
      }
    }
  }
  const cabecera = Buffer.alloc(13);
  cabecera.writeUInt32BE(lado, 0);
  cabecera.writeUInt32BE(lado, 4);
  cabecera.set([8, 2, 0, 0, 0], 8);
  return Buffer.concat([
    Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]),
    parte("IHDR", cabecera),
    parte("IDAT", deflateSync(filas)),
    parte("IEND", Buffer.alloc(0)),
  ]);
}
