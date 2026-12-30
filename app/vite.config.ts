import { defineConfig } from "vitest/config";
import { instalable } from "./herramientas/instalable";

export default defineConfig({
  base: "./",
  plugins: [instalable()],
  // sin archivos incrustados: la política de contenido no los admite
  build: { assetsInlineLimit: 0, modulePreload: { polyfill: false }, target: "es2022" },
  test: { environment: "jsdom", include: ["pruebas/**/*.test.ts"] },
});
