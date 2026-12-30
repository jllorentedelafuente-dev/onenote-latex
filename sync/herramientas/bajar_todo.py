"""Baja la tinta y las imágenes de todas las páginas de OneNote a privado/onenote, excluida de git.

Ejecutar en una terminal propia. El permiso temporal se escribe sin mostrarse y
no se guarda. En pantalla solo aparecen recuentos, nunca títulos ni contenido.
"""

from __future__ import annotations

import getpass
import hashlib
import json
import sys
from pathlib import Path

import requests
from puerta_a import PRIVADO, TRAZO, limpiar_permiso, problema_del_permiso

from onenote_latex import tecleado
from onenote_latex.graph import ClienteGraph, ErrorGraph


def bajar_imagenes(cliente: ClienteGraph, html: bytes, carpeta: Path) -> tuple[int, int]:
    """Tal como llegan, cada una con la huella de su dirección por nombre."""
    bien = mal = 0
    partes = [p for o in tecleado.leer(html) for p in o.partes]
    for url in {u for p in partes if isinstance(p, tecleado.Imagen) for u in p.urls}:
        try:
            datos = cliente.recurso(url)
        except (ErrorGraph, ValueError) as error:
            if isinstance(error, ErrorGraph) and error.estado == 401:
                raise
            mal += 1
            continue
        (carpeta / f"imagen-{hashlib.sha256(url.encode()).hexdigest()[:12]}.bin").write_bytes(datos)
        bien += 1
    return bien, mal


def main() -> int:
    permiso = limpiar_permiso(getpass.getpass("Pega el permiso temporal (no se verá) y pulsa Intro: "))
    if problema := problema_del_permiso(permiso):
        print(problema)
        return 1
    cliente, destino = ClienteGraph(permiso), PRIVADO / "onenote"
    indice, fallos, bajadas, imagenes, sin_imagen = [], 0, 0, 0, 0
    try:
        paginas = []
        for seccion in cliente.secciones():
            try:
                paginas += [(seccion, p) for p in cliente.paginas(seccion["id"])]
            except ErrorGraph as error:
                if error.estado in (401, 403):
                    raise
                fallos += 1
        for i, (seccion, pagina) in enumerate(paginas, 1):
            print(f"\rBajando páginas: {i}/{len(paginas)}", end="", flush=True)
            try:
                _, contenido = cliente.contenido(pagina["id"])
            except ErrorGraph as error:
                if error.estado in (401, 403):
                    raise
                fallos += 1
                continue
            nombre = hashlib.sha256(pagina["id"].encode()).hexdigest()[:12]
            tinta = contenido.inkml or b""
            trazos = len(TRAZO.findall(tinta))
            carpeta = destino / nombre
            carpeta.mkdir(parents=True, exist_ok=True)
            (carpeta / "pagina.html").write_bytes(contenido.html)
            (carpeta / "tinta.inkml").write_bytes(tinta)
            bajadas += trazos > 0
            bien, mal = bajar_imagenes(cliente, contenido.html, carpeta)
            imagenes, sin_imagen = imagenes + bien, sin_imagen + mal
            indice.append(
                {
                    "carpeta": nombre,
                    "titulo": pagina.get("title"),
                    "seccion": seccion.get("displayName"),
                    "cuaderno": (seccion.get("parentNotebook") or {}).get("displayName"),
                    "fecha": pagina.get("lastModifiedDateTime"),
                    "trazos": trazos,
                }
            )
    except ErrorGraph as error:
        print(f"\n{error}.")
        if error.estado in (401, 403):
            print("El permiso ha caducado o no incluye Notes.Read. Copia uno nuevo y repite.")
        return 1
    except requests.RequestException:
        print("\nNo se pudo conectar con Microsoft.")
        return 1
    destino.mkdir(parents=True, exist_ok=True)
    (destino / "indice.json").write_text(json.dumps(indice, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nPáginas bajadas: {len(indice)}  Con tinta: {bajadas}  Sin poder leer: {fallos}")
    print(f"Imágenes bajadas: {imagenes}  Sin poder bajar: {sin_imagen}")
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())
