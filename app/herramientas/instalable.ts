/** Lo que convierte la página en una app: manifiesto, iconos, lectura sin conexión y política de contenido. */
import { createHash } from "node:crypto";
import type { Plugin } from "vite";
import { icono } from "./icono";

/** Solo código propio, y datos solo con Microsoft: ni analítica, ni letras, ni imágenes de otros sitios. */
export const POLITICA = [
  "default-src 'none'",
  "script-src 'self'",
  "style-src 'self'",
  "font-src 'self'",
  "img-src 'self' blob:",
  "worker-src 'self'",
  "manifest-src 'self'",
  // los últimos son los servidores de descarga de OneDrive personal
  "connect-src 'self' https://graph.microsoft.com https://login.microsoftonline.com" +
    " https://*.files.1drv.com https://*.1drv.com https://my.microsoftpersonalcontent.com",
  "base-uri 'none'",
  "form-action 'none'",
].join("; ");

const MANIFIESTO = {
  name: "Apuntes",
  short_name: "Apuntes",
  lang: "es",
  start_url: "./",
  scope: "./",
  display: "standalone",
  background_color: "#2447c4",
  theme_color: "#2447c4",
  icons: [192, 512].map((n) => ({ src: `icono-${n}.png`, sizes: `${n}x${n}`, type: "image/png", purpose: "any maskable" })),
};

/** Guarda la app, nunca los apuntes: de esos se ocupa la página, que los borra al cerrar sesión. */
export function trabajador(archivos: string[], version: string): string {
  return `const CACHE = "app-${version}";
const ARCHIVOS = ${JSON.stringify(archivos)};
/** La página guardada y el programa que pide son de la misma versión. */
async function completa(cache) {
  const pagina = await cache.match("./");
  const programa = pagina && /assets\\/index-[\\w-]+\\.js/.exec(await pagina.text());
  return Boolean(programa && (await cache.match(programa[0])));
}
self.addEventListener("install", (e) => {
  // «reload»: el navegador puede tener aún la página anterior, que pide archivos que ya no existen
  const nuevos = ARCHIVOS.map((a) => new Request(a, { cache: "reload" }));
  e.waitUntil((async () => {
    const cache = await caches.open(CACHE);
    await cache.addAll(nuevos);
    if (!(await completa(cache))) {
      await caches.delete(CACHE);
      throw new Error("A medio publicar"); // se volverá a intentar al abrirla otra vez
    }
    await self.skipWaiting();
  })());
});
self.addEventListener("activate", (e) => {
  e.waitUntil((async () => {
    let rota = false;
    for (const k of await caches.keys()) {
      if (!k.startsWith("app-") || k === CACHE) continue;
      rota ||= !(await completa(await caches.open(k)));
      await caches.delete(k);
    }
    await self.clients.claim();
    // si la anterior quedó en blanco, se vuelve a abrir sola; si funcionaba, no se interrumpe
    if (rota) for (const v of await self.clients.matchAll({ type: "window" })) void v.navigate(v.url).catch(() => {});
  })());
});
self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  const raiz = new URL("./", self.location.href);
  if (e.request.method !== "GET" || !url.href.startsWith(raiz.href)) return;
  const nombre = url.pathname.slice(raiz.pathname.length);
  if (e.request.mode === "navigate" && !nombre) {
    e.respondWith(caches.open(CACHE).then((c) => c.match("./")).then((r) => r ?? fetch(e.request)));
  } else if (ARCHIVOS.includes(nombre)) {
    e.respondWith(caches.match(url.href).then((r) => r ?? fetch(e.request)));
  }
});
`;
}

export function instalable(): Plugin {
  return {
    name: "instalable",
    apply: "build",
    transformIndexHtml: {
      order: "post",
      handler: () => [
        { tag: "meta", attrs: { "http-equiv": "Content-Security-Policy", content: POLITICA }, injectTo: "head-prepend" },
        { tag: "link", attrs: { rel: "manifest", href: "./manifest.webmanifest" }, injectTo: "head" },
        { tag: "link", attrs: { rel: "apple-touch-icon", href: "./icono-180.png" }, injectTo: "head" },
        { tag: "link", attrs: { rel: "icon", href: "./icono-192.png" }, injectTo: "head" },
      ],
    },
    generateBundle: {
      order: "post",
      handler(_, paquete) {
        for (const lado of [180, 192, 512]) {
          this.emitFile({ type: "asset", fileName: `icono-${lado}.png`, source: icono(lado) });
        }
        this.emitFile({ type: "asset", fileName: "manifest.webmanifest", source: JSON.stringify(MANIFIESTO) });
        const propios = Object.keys(paquete).filter((n) => !/\.(?:woff|ttf|map|html)$/.test(n));
        const archivos = ["./", "manifest.webmanifest", "icono-180.png", "icono-192.png", ...propios].filter(
          (n, i, todos) => todos.indexOf(n) === i && n !== "sw.js",
        );
        const suma = createHash("sha256");
        for (const n of Object.keys(paquete).sort()) {
          const p = paquete[n]!;
          suma.update(n).update(p.type === "chunk" ? p.code : p.source);
        }
        this.emitFile({ type: "asset", fileName: "sw.js", source: trabajador(archivos, suma.digest("hex").slice(0, 12)) });
      },
    },
  };
}
