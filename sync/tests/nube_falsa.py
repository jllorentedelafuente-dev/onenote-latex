"""Hace de Microsoft: una cuenta de OneNote y una carpeta de OneDrive inventadas, en memoria.

Sustituye a `requests.Session`, así que el programa entero se ejecuta sin saber que no es la de verdad.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from urllib.parse import unquote, urlsplit

from onenote_latex.graph import BASE

APROOT = "/v1.0/me/drive/special/approot:/"
DESCARGA = "falsa.files.1drv.com"


@dataclass
class Respuesta:
    status_code: int = 200
    content: bytes = b""
    headers: dict[str, str] = field(default_factory=dict)


@dataclass
class Nota:
    titulo: str
    seccion: str
    inkml: bytes | None = None
    html: bytes = b"<html><body></body></html>"
    estado: int = 200  # con otro valor, Microsoft falla al pedirla
    hace: timedelta = timedelta(days=3)


class Nube:
    """`secciones`: identificador → (cuaderno, grupo o nada, nombre)."""

    def __init__(self, secciones: dict[str, tuple[str, str, str]], notas: dict[str, Nota]):
        self.secciones, self.notas = secciones, notas
        self.archivos: dict[str, bytes] = {}
        self.permiso = "permiso"
        self.credencial_nueva = "credencial-nueva"
        self.sin_onenote = False
        self.ajenas: list[str] = []  # peticiones a otros servidores

    # lo que usa el programa de `requests.Session`
    def post(self, url: str, data: dict, **_) -> Respuesta:
        assert url == "https://login.microsoftonline.com/consumers/oauth2/v2.0/token"
        return _json({"access_token": self.permiso, "refresh_token": self.credencial_nueva})

    def request(self, metodo: str, url: str, headers: dict, data: bytes | None = None, **_) -> Respuesta:
        partes = urlsplit(url)
        ruta = unquote(partes.path)
        if partes.netloc == DESCARGA:
            assert not headers  # la descarga va sin el permiso
            return Respuesta(200, self.archivos[ruta[1:]])
        if partes.netloc != "graph.microsoft.com":
            self.ajenas.append(partes.netloc)
            return Respuesta(404)
        if headers != {"Authorization": f"Bearer {self.permiso}"}:
            return Respuesta(401)
        if self.sin_onenote and "/onenote/" in ruta:
            return Respuesta(404)
        if ruta.startswith(APROOT):
            return self._onedrive(metodo, ruta.removeprefix(APROOT), data)
        assert metodo == "GET"  # OneNote es de solo lectura
        return self._onenote(ruta.removeprefix("/v1.0/me/onenote/"))

    def _onedrive(self, metodo: str, ruta: str, datos: bytes | None) -> Respuesta:
        ruta, _, accion = ruta.partition(":/")
        dentro = {a: d for a, d in self.archivos.items() if a == ruta or a.startswith(f"{ruta}/")}
        if metodo == "PUT":
            self.archivos[ruta] = datos or b""
            return Respuesta(201)
        if not dentro:
            return Respuesta(404)
        if metodo == "DELETE":
            for a in dentro:
                del self.archivos[a]
            return Respuesta(204)
        if accion == "children":
            hijos: dict[str, dict] = {}
            for a, d in dentro.items():
                nombre, _, resto = a.removeprefix(f"{ruta}/").partition("/")
                hijos.setdefault(
                    nombre, {"name": nombre, "cTag": hashlib.sha256(d).hexdigest(), "size": len(d)}
                )
                hijos[nombre] |= {"folder": {}} if resto else {"file": {}}
            return _json({"value": list(hijos.values())})
        return Respuesta(302, headers={"Location": f"https://{DESCARGA}/{ruta}"})

    def _onenote(self, ruta: str) -> Respuesta:
        partes = ruta.split("/")
        if ruta == "sections":
            return _json({"value": [self._seccion(i, *s) for i, s in self.secciones.items()]})
        if ruta == "sectionGroups":
            grupos = {g for _, g, _ in self.secciones.values() if g}
            return _json({"value": [{"id": g, "displayName": g, "parentSectionGroup": None} for g in grupos]})
        if partes[0] == "sections":
            suyas = [(i, n) for i, n in self.notas.items() if n.seccion == partes[1]]
            ahora = datetime.now(UTC)
            return _json(
                {
                    "value": [
                        {"id": i, "title": n.titulo, "createdDateTime": (ahora - n.hace).isoformat()}
                        for i, n in suyas
                    ]
                }
            )
        nota = self.notas[partes[1]]
        if nota.estado != 200:
            return Respuesta(nota.estado, nota.titulo.encode())
        if nota.inkml is None:
            return Respuesta(200, nota.html, {"Content-Type": "text/html"})
        corte = b"--corte\r\nContent-Type: "
        cuerpo = corte + b"text/html\r\n\r\n" + nota.html + b"\r\n"
        cuerpo += corte + b"application/inkml+xml\r\n\r\n" + nota.inkml + b"\r\n--corte--\r\n"
        return Respuesta(200, cuerpo, {"Content-Type": "multipart/mixed; boundary=corte"})

    @staticmethod
    def _seccion(i: str, cuaderno: str, grupo: str, nombre: str) -> dict:
        padre = {"id": grupo, "displayName": grupo} if grupo else None
        return {
            "id": i,
            "displayName": nombre,
            "parentNotebook": {"displayName": cuaderno},
            "parentSectionGroup": padre,
        }


def _json(datos: dict) -> Respuesta:
    return Respuesta(200, json.dumps(datos).encode(), {"Content-Type": "application/json"})


assert BASE.endswith("/v1.0")
