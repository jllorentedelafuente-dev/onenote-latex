import "katex/dist/katex.min.css";
import "./estilo.css";
import { iniciar } from "./app";
import { actualizable } from "./actualizar";

// dentro de otra página alguien podría disfrazar los botones: ahí no se abre
if (window.top === window.self) {
  void iniciar(document.querySelector<HTMLElement>("#app")!);
  if (import.meta.env.PROD && "serviceWorker" in navigator) void actualizable(navigator.serviceWorker);
}
