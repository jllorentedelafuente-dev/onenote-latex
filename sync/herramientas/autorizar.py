"""Autoriza una sola vez la lectura de OneNote y guarda la credencial, cifrada, en GitHub.

    python autorizar.py <aplicación> <usuario/repositorio>

La sesión se inicia en el navegador, en la página de Microsoft: este programa nunca ve la contraseña.
La credencial no se muestra ni se escribe en disco. Si algo falla se descarta y basta con repetir.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
import sys
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlencode, urlsplit

from onenote_latex.autorizacion import (
    APLICACION,
    ENTORNO,
    PERMISOS,
    SECRETO,
    Credencial,
    ErrorAutorizacion,
    GitHub,
    pedir,
)

ENTRADA = "https://login.microsoftonline.com/consumers/oauth2/v2.0/authorize"
ESPERA = 300  # segundos para iniciar sesión
MAXIMO = 20_000  # bytes de una respuesta
_IDENTIDAD = {"openid", "profile", "email", "offline_access"}  # no dan acceso a ningún dato guardado
_PAGINA = (
    '<!doctype html><html lang="es"><meta charset="utf-8"><title>OneNote a LaTeX</title>'
    '<body style="font:20px system-ui;margin:15vh auto;max-width:28em"><p>{}</p>'
)


class Espera(HTTPServer):
    """Espera en este PC la respuesta de Microsoft. Solo admite la del intento en curso."""

    def __init__(self, estado: str):
        super().__init__(("127.0.0.1", 0), _Respuesta)
        self.estado, self.codigo, self.rechazada = estado, "", False

    def esperar(self, segundos: float) -> str:
        limite = time.monotonic() + segundos
        while not (self.codigo or self.rechazada) and (queda := limite - time.monotonic()) > 0:
            self.timeout = queda
            self.handle_request()
        return self.codigo

    def handle_error(self, *_) -> None:
        """Una conexión cortada no interrumpe la espera ni escribe nada."""


class _Respuesta(BaseHTTPRequestHandler):
    server: Espera
    timeout = 10

    def do_GET(self) -> None:
        self._atender(urlsplit(self.path).query)

    def do_POST(self) -> None:
        indicado = self.headers.get("Content-Length", "")
        largo = int(indicado) if indicado.isdigit() else 0
        # se lee algo más de lo admitido: si no, el navegador vería una conexión cortada
        datos = self.rfile.read(min(largo, 10 * MAXIMO))
        self._atender(datos.decode("latin-1") if largo <= MAXIMO else "")

    def _atender(self, datos: str) -> None:
        d = {k: v[0] for k, v in parse_qs(datos).items()}
        if not hmac.compare_digest(d.get("state", "").encode(), self.server.estado.encode()):
            return self._contestar(400, "Esta respuesta no es de la autorización en curso.")
        if d.get("code") and "error" not in d:
            self.server.codigo = d["code"]
            return self._contestar(200, "Listo. Cierra esta pestaña y vuelve a la ventana del programa.")
        self.server.rechazada = True
        self._contestar(200, "No se ha dado permiso. Cierra esta pestaña.")

    def _contestar(self, estado: int, texto: str) -> None:
        cuerpo = _PAGINA.format(texto).encode()
        self.send_response(estado)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(cuerpo)

    def log_message(self, *_) -> None:
        """La petición lleva el código: no se muestra."""


def comprobar_permisos(concedidos: str) -> None:
    """Ni de menos, porque no funcionaría, ni de más."""
    nombres = {p.rsplit("/", 1)[-1].lower() for p in concedidos.split()} - _IDENTIDAD
    esperados = {p.rsplit("/", 1)[-1].lower() for p in PERMISOS.split()} - _IDENTIDAD
    if nombres != esperados:
        raise ErrorAutorizacion("Los permisos concedidos no son exactamente los dos previstos")


def autorizar(aplicacion: str) -> Credencial:
    estado, clave = secrets.token_urlsafe(32), secrets.token_urlsafe(64)
    resumen = base64.urlsafe_b64encode(hashlib.sha256(clave.encode()).digest()).rstrip(b"=").decode()
    with Espera(estado) as espera:
        vuelta = f"http://localhost:{espera.server_port}"
        pregunta = {
            "client_id": aplicacion,
            "response_type": "code",
            "redirect_uri": vuelta,
            "response_mode": "form_post",  # así el código no queda en el historial del navegador
            "scope": PERMISOS,
            "state": estado,
            "code_challenge": resumen,
            "code_challenge_method": "S256",
            "prompt": "select_account",
        }
        direccion = f"{ENTRADA}?{urlencode(pregunta)}"
        if not webbrowser.open(direccion):
            print("Abre esta dirección en tu navegador:", direccion, sep="\n")  # no contiene secretos
        codigo = espera.esperar(ESPERA)
        if not codigo:
            raise ErrorAutorizacion(
                "No se ha dado permiso" if espera.rechazada else "Se ha acabado el tiempo"
            )
    datos = {
        "client_id": aplicacion,
        "grant_type": "authorization_code",
        "code": codigo,
        "redirect_uri": vuelta,
        "code_verifier": clave,
        "scope": PERMISOS,
    }
    respuesta = pedir(datos)
    comprobar_permisos(str(respuesta.get("scope", "")))
    if not respuesta.get("refresh_token"):
        raise ErrorAutorizacion("Microsoft no ha entregado una credencial que dure")
    return Credencial(respuesta["refresh_token"], time.time())


def main(argumentos: list[str]) -> int:
    uuid = r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}"
    if (
        len(argumentos) != 2
        or not re.fullmatch(uuid, argumentos[0])
        or not re.fullmatch(r"[\w-]+/(?!\.+$)[\w.-]+", argumentos[1])
    ):
        print("Uso: python autorizar.py <identificador de la aplicación> <usuario/repositorio>")
        return 2
    aplicacion, repositorio = argumentos
    github = GitHub(repositorio, ENTORNO)
    if not github.preparado():
        print(f"No se puede abrir el entorno «{ENTORNO}» de {repositorio} en GitHub. No se ha pedido nada.")
        return 1
    print("Se abre el navegador. Entra con tu cuenta de Microsoft y acepta los dos permisos.")
    try:
        credencial = autorizar(aplicacion)
    except ErrorAutorizacion as error:  # sus textos son fijos: nunca llevan la respuesta
        print(f"{error}. No se ha guardado nada: puedes repetirlo.")
        return 1
    except KeyboardInterrupt:
        print("Cancelado. No se ha guardado nada.")
        return 1
    except Exception:
        print("Ha fallado algo inesperado. No se ha guardado nada: puedes repetirlo.")
        return 1
    if not (
        github.guardar(APLICACION, aplicacion, "variable") and github.guardar(SECRETO, credencial.texto())
    ):
        print("GitHub no ha guardado la credencial, y aquí tampoco queda. Repítelo.")
        return 1
    print("Hecho. La credencial está cifrada en GitHub y no queda copia en este PC.")
    if not github.publicar_app():
        print("Falta volver a publicar la app: en GitHub, «Actions», «Publicar la app», «Run workflow».")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
