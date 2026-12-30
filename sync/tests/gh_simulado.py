"""Hace de `gh`: apunta lo que recibe en el archivo indicado y termina con el código pedido."""

import json
import os
import sys
from pathlib import Path

archivo, codigo, *orden = sys.argv[1:]
datos = {"orden": orden, "entrada": sys.stdin.read(), "entorno": dict(os.environ)}
Path(archivo).write_text(json.dumps(datos), encoding="utf-8")
print(datos["entrada"])
sys.exit(int(codigo))
