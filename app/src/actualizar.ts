/** Buscar versiones nuevas de la app y ofrecerlas, sin interrumpir a quien está leyendo o corrigiendo. */
import { boton, h } from "./dom";

export async function actualizable(sw: ServiceWorkerContainer, recargar = () => location.reload()): Promise<void> {
  // la primera vez no hay versión anterior: lo que se ve ya es lo último
  let habia = Boolean(sw.controller);
  sw.addEventListener("controllerchange", () => {
    if (habia && !document.querySelector(".version-nueva")) {
      document.body.append(
        h("div", { class: "version-nueva", role: "status" }, "Hay una versión nueva de la app.", boton("Actualizar", recargar)),
      );
    }
    habia = true;
  });
  const registro = await sw.register("sw.js");
  // el iPad suele recuperar la app de segundo plano sin volver a cargarla, y entonces no miraría nunca
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible") void registro.update().catch(() => {}); // sin conexión no pasa nada
  });
}
