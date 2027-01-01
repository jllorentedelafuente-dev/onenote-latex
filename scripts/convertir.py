"""Una sincronización. Las credenciales llegan por el entorno y solo las ve el programa que se lanza aquí."""

import os
import sys
from pathlib import Path


def main() -> None:
    claude = Path(os.environ["RUNNER_TEMP"], "claude").read_text(encoding="utf-8").strip()
    # sustituye a este proceso: no queda otro con las credenciales en su entorno
    os.execve(  # noqa: S606
        sys.executable, [sys.executable, "-m", "onenote_latex"], {**os.environ, "CLAUDE_PROGRAMA": claude}
    )


if __name__ == "__main__":
    main()
