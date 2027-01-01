"""Instala el programa y LaTeX con las versiones fijadas, aquí y en la copia de cada alumno."""

import subprocess
import sys


def main() -> None:
    pip = [sys.executable, "-m", "pip", "install", "--quiet"]
    subprocess.run([*pip, "--require-hashes", "-r", "sync/requirements.lock"], check=True)
    subprocess.run([*pip, "--no-deps", "--no-build-isolation", "-e", "sync"], check=True)
    # en otro proceso: este arrancó cuando el programa aún no estaba instalado
    ver = [sys.executable, "-c", "from onenote_latex.documento import IMAGEN; print(IMAGEN)"]
    imagen = subprocess.run(ver, check=True, capture_output=True, text=True).stdout.strip()
    subprocess.run(["docker", "pull", "--quiet", imagen], check=True)


if __name__ == "__main__":
    main()
