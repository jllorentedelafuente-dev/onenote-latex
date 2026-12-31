"""Donde se guarda lo publicado: la carpeta de la app en OneDrive o, para probar, una del disco."""

from __future__ import annotations

import hashlib
import re
import shutil
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol
from urllib.parse import quote

from .graph import BASE, ClienteGraph, ErrorGraph

COPIAS = "goodnotes"  # la carpeta donde GoodNotes deja sus copias
CUADERNO = ".goodnotes"
CARPETAS_MAX = 500
_RUTA = re.compile(r"[a-z0-9]+(?:[-_.][a-z0-9]+)*(?:/[a-z0-9]+(?:[-_.][a-z0-9]+)*)*")


def comprobar_ruta(ruta: str) -> str:
    """Solo nombres propios: ni títulos ni nada que permita salir de la carpeta."""
    if not _RUTA.fullmatch(ruta):
        raise ValueError("Ruta no admitida")
    return ruta


@dataclass(frozen=True)
class Copia:
    """Un cuaderno que ha dejado GoodNotes. Su carpeta y su nombre los pone el usuario."""

    ruta: tuple[str, ...]
    marca: str  # cambia cuando cambia su contenido
    bytes: int


class Almacen(Protocol):
    def leer(self, ruta: str) -> bytes | None: ...
    def escribir(self, ruta: str, datos: bytes) -> None: ...
    def borrar(self, ruta: str) -> None: ...
    def versiones(self, carpeta: str) -> dict[str, str]: ...
    def copias(self) -> list[Copia]: ...
    def leer_copia(self, copia: Copia) -> bytes: ...


class Carpeta:
    def __init__(self, raiz: Path):
        self._raiz = raiz

    def leer(self, ruta: str) -> bytes | None:
        archivo = self._raiz / comprobar_ruta(ruta)
        return archivo.read_bytes() if archivo.is_file() else None

    def escribir(self, ruta: str, datos: bytes) -> None:
        archivo = self._raiz / comprobar_ruta(ruta)
        archivo.parent.mkdir(parents=True, exist_ok=True)
        provisional = archivo.with_name(archivo.name + ".parte")
        provisional.write_bytes(datos)
        provisional.replace(archivo)

    def borrar(self, ruta: str) -> None:
        destino = self._raiz / comprobar_ruta(ruta)
        if destino.is_dir():
            shutil.rmtree(destino)
        else:
            destino.unlink(missing_ok=True)

    def versiones(self, carpeta: str) -> dict[str, str]:
        archivos = (self._raiz / comprobar_ruta(carpeta)).glob("*.json")
        return {a.name: hashlib.sha256(a.read_bytes()).hexdigest() for a in archivos}

    def copias(self) -> list[Copia]:
        raiz = self._raiz / COPIAS
        archivos = sorted(a for a in raiz.rglob("*") if a.is_file() and a.suffix.lower() == CUADERNO)
        return [
            Copia(a.relative_to(raiz).parts, hashlib.sha256(a.read_bytes()).hexdigest(), a.stat().st_size)
            for a in archivos
        ]

    def leer_copia(self, copia: Copia) -> bytes:
        return self._raiz.joinpath(COPIAS, *copia.ruta).read_bytes()


class OneDrive:
    """La carpeta propia de la app. El permiso no alcanza al resto de archivos del usuario."""

    def __init__(self, cliente: ClienteGraph):
        self._cliente = cliente

    def _url(self, ruta: str) -> str:
        return f"{BASE}/me/drive/special/approot:/{comprobar_ruta(ruta)}"

    def leer(self, ruta: str) -> bytes | None:
        try:
            return self._cliente.descargar(self._url(ruta) + ":/content")
        except ErrorGraph as error:
            if error.estado == 404:
                return None
            raise

    def escribir(self, ruta: str, datos: bytes) -> None:
        self._cliente.enviar("PUT", self._url(ruta) + ":/content", datos)

    def borrar(self, ruta: str) -> None:
        try:
            self._cliente.enviar("DELETE", self._url(ruta))
        except ErrorGraph as error:
            if error.estado != 404:
                raise

    def versiones(self, carpeta: str) -> dict[str, str]:
        """Los archivos de una carpeta con una marca que cambia cuando cambia su contenido."""
        url = f"/me/drive/special/approot:/{comprobar_ruta(carpeta)}:/children?$select=name,cTag&$top=200"
        try:
            return {a["name"]: a["cTag"] for a in self._cliente.listar(url) if "cTag" in a}
        except ErrorGraph as error:
            if error.estado == 404:
                return {}
            raise

    def copias(self) -> list[Copia]:
        return list(self._recorrer(()))

    def _recorrer(self, carpeta: tuple[str, ...]) -> Iterator[Copia]:
        pendientes = [carpeta]
        for _ in range(CARPETAS_MAX):
            if not pendientes:
                return
            actual = pendientes.pop()
            url = f"{_de_copias(actual)}:/children?$select=name,cTag,eTag,size,folder,file&$top=200"
            try:
                for a in self._cliente.listar(url):
                    ruta = (*actual, a["name"])
                    if "folder" in a:
                        pendientes.append(ruta)
                    elif a["name"].lower().endswith(CUADERNO):
                        yield Copia(ruta, a.get("cTag") or a["eTag"], a["size"])
            except ErrorGraph as error:
                if error.estado != 404:
                    raise
        raise RuntimeError("Demasiadas carpetas")

    def leer_copia(self, copia: Copia) -> bytes:
        return self._cliente.descargar(f"{BASE}{_de_copias(copia.ruta)}:/content")


def _de_copias(ruta: tuple[str, ...]) -> str:
    """Los nombres vienen de OneDrive, que no admite barras en ellos; codificados, no salen de su carpeta."""
    if any(n in ("", ".", "..") for n in ruta):
        raise ValueError("Ruta no admitida")
    return "/me/drive/special/approot:/" + "/".join(quote(n, safe="") for n in (COPIAS, *ruta))
