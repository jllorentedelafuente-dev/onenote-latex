"""Acceso de solo lectura a OneNote mediante Microsoft Graph."""

from __future__ import annotations

import email
import email.policy
import json
import re
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from urllib.parse import quote, urlsplit

import requests

SERVIDOR = "graph.microsoft.com"
BASE = f"https://{SERVIDOR}/v1.0"
ESPERA_MAXIMA = 120
REINTENTOS = 5
_RECURSO = re.compile(
    re.escape(BASE) + r"/(?:me|users(?:/[^/?#]+|\([^/?#]+\)))/onenote/resources/[^/?#]+/(?:\$value|content)"
)


class ErrorGraph(Exception):
    """Fallo de Graph reducido a su código: nunca incluye URL ni respuesta."""

    def __init__(self, estado: int):
        super().__init__(f"Microsoft respondió con el código {estado}")
        self.estado = estado


@dataclass(frozen=True)
class Respuesta:
    tipo: str
    cuerpo: bytes


@dataclass(frozen=True)
class ContenidoPagina:
    html: bytes
    inkml: bytes | None


class ClienteGraph:
    def __init__(
        self,
        token: str,
        sesion: requests.Session | None = None,
        dormir: Callable[[float], None] = time.sleep,
    ):
        self._cabeceras = {"Authorization": f"Bearer {token}"}
        self._sesion = sesion or requests.Session()
        self._dormir = dormir
        self.peticiones = 0
        self.esperas = 0

    def _obtener(self, url: str) -> Respuesta:
        r = self._pedir("GET", url)
        return Respuesta(r.headers.get("Content-Type", ""), r.content)

    def enviar(self, metodo: str, url: str, datos: bytes | None = None) -> None:
        self._pedir(metodo, url, datos)

    def descargar(self, url: str) -> bytes:
        """Un archivo de OneDrive. Graph responde con otra dirección, a la que se va sin el permiso."""
        r = self._pedir("GET", url)
        if r.status_code != 302:
            return r.content
        destino = r.headers.get("Location", "")
        if urlsplit(destino).scheme != "https":
            raise ValueError("Dirección de descarga no admitida")
        return self._pedir("GET", destino, con_permiso=False).content

    def _pedir(
        self, metodo: str, url: str, datos: bytes | None = None, con_permiso: bool = True
    ) -> requests.Response:
        # Los enlaces de paginación vienen de la respuesta: el permiso solo viaja a Graph.
        partes = urlsplit(url)
        if con_permiso and (partes.scheme != "https" or partes.netloc != SERVIDOR):
            raise ValueError("Dirección ajena a Microsoft Graph")
        for intento in range(REINTENTOS):
            self.peticiones += 1
            r = self._sesion.request(
                metodo,
                url,
                headers=self._cabeceras if con_permiso else {},
                data=datos,
                timeout=60,
                allow_redirects=False,
            )
            if r.status_code in (200, 201, 204) or (r.status_code == 302 and con_permiso):
                return r
            if r.status_code not in (429, 502, 503, 504) or intento == REINTENTOS - 1:
                raise ErrorGraph(r.status_code)
            self.esperas += 1
            indicada = r.headers.get("Retry-After", "")
            self._dormir(min(int(indicada) if indicada.isdigit() else 2**intento, ESPERA_MAXIMA))
        raise AssertionError("inalcanzable")

    def listar(self, ruta: str) -> Iterator[dict]:
        url: str | None = f"{BASE}{ruta}"
        while url:
            datos = json.loads(self._obtener(url).cuerpo)
            yield from datos["value"]
            url = datos.get("@odata.nextLink")

    def secciones(self) -> Iterator[dict]:
        """Todas las secciones de la cuenta, incluidas las de grupos anidados."""
        yield from self.listar(
            "/me/onenote/sections?$select=id,displayName&$expand=parentNotebook,parentSectionGroup"
        )

    def grupos(self) -> Iterator[dict]:
        """Los grupos de secciones, cada uno con el que lo contiene."""
        yield from self.listar("/me/onenote/sectionGroups?$select=id,displayName&$expand=parentSectionGroup")

    def paginas(self, id_seccion: str) -> Iterator[dict]:
        # Se listan por sección: pedir todas a la vez falla en cuentas con muchas secciones.
        yield from self.listar(
            f"/me/onenote/sections/{quote(id_seccion, safe='')}/pages"
            "?$select=id,title,createdDateTime,lastModifiedDateTime&$top=100"
        )

    def recurso(self, url: str) -> bytes:
        """Una imagen. La dirección viene escrita en la página, así que solo se admite si es eso."""
        if not _RECURSO.fullmatch(url):
            raise ValueError("Dirección de imagen no admitida")
        return self.descargar(url)

    def contenido(self, id_pagina: str) -> tuple[Respuesta, ContenidoPagina]:
        r = self._obtener(f"{BASE}/me/onenote/pages/{quote(id_pagina, safe='')}/content?includeInkML=true")
        return r, separar(r)


def separar(respuesta: Respuesta) -> ContenidoPagina:
    """Separa la respuesta en HTML y tinta. Sin tinta, Graph puede devolver solo HTML."""
    if not respuesta.tipo.lower().startswith("multipart/"):
        return ContenidoPagina(respuesta.cuerpo, None)
    mensaje = email.message_from_bytes(
        b"Content-Type: " + respuesta.tipo.encode("latin-1") + b"\r\n\r\n" + respuesta.cuerpo,
        policy=email.policy.default,
    )
    html, inkml = b"", None
    for parte in mensaje.iter_parts():
        datos = parte.get_payload(decode=True) or b""
        if parte.get_content_type() == "text/html":
            html = datos
        elif "ink" in parte.get_content_type() or b"<trace" in datos or b":trace" in datos:
            inkml = datos
    return ContenidoPagina(html, inkml)
