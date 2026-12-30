"""Lee imágenes con un modelo local mediante llama.cpp. Solo escucha en este equipo."""

from __future__ import annotations

import base64
import json
import math
import re
import socket
import subprocess
import time
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import requests

FORMULA = (
    "I have an image of a handwritten mathematical expression. "
    "Please write out the expression of the formula in the image using LaTeX format."
)
FRASE = (
    "La imagen contiene una frase manuscrita en español, quizá con algún símbolo matemático. "
    "Cópiala exactamente como está escrita, sin corregirla ni completarla. "
    "Escribe los símbolos matemáticos entre signos $. Responde solo con la frase."
)


def separado(latex: str) -> str:
    """Con un espacio entre símbolos, como escribe el modelo."""
    return " ".join(re.findall(r"\\[A-Za-z]+|\\.|\S", latex))


class ErrorLector(Exception):
    """El lector no ha arrancado o no ha respondido. No incluye lo que leía."""


@dataclass(frozen=True)
class Lectura:
    texto: str
    confianza: float  # probabilidad del símbolo menos seguro
    media: float = 0.0  # probabilidad media por símbolo
    total: float = -math.inf  # logaritmo de la probabilidad de toda la lectura


class Lector:
    def __init__(self, programa: Path, modelo: Path, vision: Path, hilos: int = 8, a_la_vez: int = 2):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            puerto = s.getsockname()[1]
        self._url = f"http://127.0.0.1:{puerto}"
        self._a_la_vez = a_la_vez
        orden = [programa, "-m", modelo, "--mmproj", vision, "-t", hilos, "-tb", hilos, "-c", 2048 * a_la_vez]
        orden += ["-np", a_la_vez, "--host", "127.0.0.1", "--port", puerto, "--jinja"]
        orden += ["--cache-ram", 0]  # por defecto guarda hasta 8 GB de lecturas anteriores
        # la salida del servidor puede incluir lo leído: no se guarda
        self._proceso = subprocess.Popen(
            [str(v) for v in orden], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )

    def __enter__(self) -> Lector:
        limite = time.monotonic() + 180
        while time.monotonic() < limite and self._proceso.poll() is None:
            try:
                if requests.get(self._url + "/health", timeout=2).status_code == 200:
                    return self
            except requests.RequestException:
                pass
            time.sleep(0.5)
        self.__exit__()
        raise ErrorLector("El lector no arranca")

    def __exit__(self, *_: object) -> None:
        self._proceso.terminate()
        try:
            self._proceso.wait(20)
        except subprocess.TimeoutExpired:
            self._proceso.kill()

    def leer(self, imagen: bytes, pregunta: str = FORMULA, forzada: str | None = None) -> Lectura:
        datos = "data:image/png;base64," + base64.b64encode(imagen).decode()
        peticion = {
            "temperature": 0,
            "max_tokens": 512,
            "logprobs": True,
            "chat_template_kwargs": {"enable_thinking": False},
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "image_url", "image_url": {"url": datos}},
                        {"type": "text", "text": pregunta},
                    ],
                }
            ],
        }
        if forzada is not None:  # la única respuesta posible es esa: solo interesa su probabilidad
            peticion["grammar"] = "root ::= " + json.dumps(forzada, ensure_ascii=False)
        try:
            r = requests.post(self._url + "/v1/chat/completions", json=peticion, timeout=300)
            r.raise_for_status()
            eleccion = r.json()["choices"][0]
            texto = eleccion["message"]["content"] or ""
            marcas = (eleccion.get("logprobs") or {}).get("content") or []
            logs = [m["logprob"] for m in marcas] or [-math.inf]
        except (requests.RequestException, KeyError, IndexError, ValueError):
            raise ErrorLector("El lector no ha respondido") from None
        cortada = eleccion.get("finish_reason") == "length"
        if cortada or not texto.strip():
            return Lectura(texto.strip(), 0.0)
        return Lectura(texto.strip(), math.exp(min(logs)), math.exp(sum(logs) / len(logs)), sum(logs))

    def puntuar(self, imagen: bytes, texto: str) -> float:
        """Logaritmo de la probabilidad que da este lector a una lectura ajena."""
        return self.leer(imagen, forzada=separado(texto)).total

    def leer_varias(self, imagenes: Sequence[bytes], pregunta: str = FORMULA) -> list[Lectura]:
        with ThreadPoolExecutor(self._a_la_vez) as grupo:
            return list(grupo.map(lambda i: self.leer(i, pregunta), imagenes))
