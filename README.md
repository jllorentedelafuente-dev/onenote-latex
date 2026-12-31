# OneNote a LaTeX

Convierte cada página manuscrita de OneNote o de GoodNotes en un PDF con LaTeX. En desarrollo.

Este repositorio contiene solo código. Los apuntes y las credenciales nunca se guardan aquí.

Guías: [uso](docs/guias/uso.md), [GoodNotes](docs/guias/goodnotes.md),
[mantenimiento](docs/guias/mantenimiento.md), [credenciales](docs/guias/credenciales.md) y
[registro en Microsoft](docs/guias/registro-microsoft.md).

## Preparar el entorno (Windows)

```powershell
git config core.hooksPath .githooks
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install --require-hashes -r sync\requirements.lock
.venv\Scripts\python -m pip install --no-deps --no-build-isolation -e sync
cd app; npm ci
```

Pruebas: `..\.venv\Scripts\python -m pytest` en `sync` y `npm test` en `app`.
