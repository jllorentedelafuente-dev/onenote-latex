"""Pasa a los alumnos una versión que ya ha funcionado en la cuenta propia.

    python scripts/estable.py [versión] [--solo-mirar]

Sin versión, la última de main. Se niega si sus pruebas o su sincronización no han acabado bien.
Para volver atrás, se da una anterior. Con --solo-mirar no cambia nada.
"""

from __future__ import annotations

import json
import subprocess
import sys

RAMA = "estable"
NECESARIOS = {"pruebas.yml": "Pruebas", "sincronizar.yml": "Sincronizar"}
SINCRONIZAR = "Sincronizar"


def orden(*partes: str) -> str:
    r = subprocess.run(partes, capture_output=True, text=True, encoding="utf-8", check=True)
    return r.stdout.strip()


def que_falta(version: str) -> list[str]:
    """Lo que esa versión todavía no ha superado."""
    falta = []
    for flujo, nombre in NECESARIOS.items():
        campos = "databaseId,status,conclusion"
        datos = json.loads(
            orden("gh", "run", "list", "--workflow", flujo, "--commit", version, "--json", campos)
        )
        if flujo == "sincronizar.yml":
            # la ejecución sigue abierta mientras espera a pedir la siguiente: se mira su primer trabajo
            bien = any(_ha_sincronizado(d["databaseId"]) for d in datos)
        else:
            bien = bool(datos) and datos[0]["conclusion"] == "success"
        if not bien:
            falta.append(nombre)
    return falta


def _ha_sincronizado(ejecucion: int) -> bool:
    trabajos = json.loads(orden("gh", "run", "view", str(ejecucion), "--json", "jobs"))["jobs"]
    return any(t["name"] == SINCRONIZAR and t["conclusion"] == "success" for t in trabajos)


def main(argumentos: list[str]) -> int:
    mirar = "--solo-mirar" in argumentos
    pedida = next((a for a in argumentos if not a.startswith("-")), "origin/main")
    orden("git", "fetch", "--quiet", "origin")
    version = orden("git", "rev-parse", "--verify", f"{pedida}^{{commit}}")
    if orden("git", "merge-base", version, "origin/main") != version:
        print(f"{version[:7]} no está publicada en main")
        return 1
    if falta := que_falta(version):
        print(f"{version[:7]} no está lista. Falta que acabe bien: {', '.join(falta)}")
        return 1
    print(f"{version[:7]} ha superado las pruebas y una sincronización real")
    if mirar:
        return 0
    orden("git", "push", "--force", "origin", f"{version}:refs/heads/{RAMA}")
    orden("gh", "workflow", "run", "app.yml", "--ref", "main")
    print("Es la versión estable: los alumnos la usarán en su próxima sincronización")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
