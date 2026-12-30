"""Hace de Claude Code en las pruebas: guarda lo que recibe y responde lo que diga `guion.json`."""

import json
import os
import sys
from pathlib import Path

carpeta = Path(sys.argv[1])
guion = json.loads((carpeta / "guion.json").read_text(encoding="utf-8"))
vez = len(list(carpeta.glob("visto*.json")))
visto = {"orden": sys.argv[2:], "entorno": dict(os.environ), "archivos": os.listdir()}  # noqa: PTH208
visto["entrada"] = json.loads(sys.stdin.buffer.read())
(carpeta / f"visto{vez}.json").write_text(json.dumps(visto), encoding="utf-8")
for suceso in guion[min(vez, len(guion) - 1)]:
    print(json.dumps(suceso))
