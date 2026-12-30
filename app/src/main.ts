import "katex/dist/katex.min.css";
import "./estilo.css";
import { iniciar } from "./app";

// dentro de otra página alguien podría disfrazar los botones: ahí no se abre
if (window.top === window.self) {
  void iniciar(document.querySelector<HTMLElement>("#app")!);
  if (import.meta.env.PROD && "serviceWorker" in navigator) void navigator.serviceWorker.register("sw.js");
}
