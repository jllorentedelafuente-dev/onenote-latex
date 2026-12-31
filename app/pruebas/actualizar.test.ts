import { expect, test, vi } from "vitest";
import { actualizable } from "../src/actualizar";

function falso(controller: unknown) {
  const update = vi.fn(async () => {});
  const sw = Object.assign(new EventTarget(), { controller, register: vi.fn(async () => ({ update })) });
  return { sw: sw as unknown as ServiceWorkerContainer, update };
}
const aviso = () => document.querySelector<HTMLElement>(".version-nueva");

test("al volver a la app busca otra versión y la ofrece sin recargar sola", async () => {
  const { sw, update } = falso({});
  const recargar = vi.fn();
  await actualizable(sw, recargar);
  document.dispatchEvent(new Event("visibilitychange"));
  expect(update).toHaveBeenCalledOnce();
  sw.dispatchEvent(new Event("controllerchange"));
  sw.dispatchEvent(new Event("controllerchange"));
  expect(document.querySelectorAll(".version-nueva")).toHaveLength(1);
  expect(recargar).not.toHaveBeenCalled();
  aviso()!.querySelector("button")!.click();
  expect(recargar).toHaveBeenCalledOnce();
  aviso()!.remove();
});

test("la primera instalación no avisa", async () => {
  const { sw } = falso(null);
  await actualizable(sw, () => {});
  sw.dispatchEvent(new Event("controllerchange"));
  expect(aviso()).toBeNull();
});
