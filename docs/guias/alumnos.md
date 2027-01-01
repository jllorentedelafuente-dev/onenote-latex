# Instalar la app a otra persona y mandarle los arreglos

Cada persona tiene su propio repositorio en GitHub, con sus credenciales y un solo archivo. El programa no se copia: se
descarga en cada sincronización, en su **versión estable**. Sus apuntes y sus PDF están en su OneDrive, y nadie más los ve.

`TU_USUARIO` es tu nombre en GitHub y `SU_USUARIO`, el suyo.

## Mandar un arreglo a todos

1. Publica el arreglo en `main`. Solo lo recibe tu cuenta.
2. Espera a que se sincronice y mira en tu app que todo está bien.
3. En PowerShell, después de `cd "C:\Claude code\Latex"`: `.venv\Scripts\python.exe scripts\estable.py`

El paso 3 se niega si esa versión no ha superado las pruebas y una sincronización de tu cuenta. Con `--solo-mirar` dice si
está lista sin cambiar nada. Los demás la reciben en su próxima sincronización, y la app se les actualiza sola.

**Volver atrás:** `.venv\Scripts\python.exe scripts\estable.py VERSIÓN`, con una que antes fuera bien.

## Antes de la primera instalación (una vez)

1. Pasa a estable la primera versión, como arriba. La app de los alumnos queda en
   `https://TU_USUARIO.github.io/onenote-latex/alumnos/`
2. En <https://entra.microsoft.com> › **App registrations** › `Apuntes` › **Authentication**, añade esa dirección, con la
   barra final, a las de **Single-page application**.

## Instalar a una persona

Lo hace ella en su ordenador, con sus cuentas. Tú no debes ver ni recibir sus credenciales.

1. Crea en su GitHub un repositorio **público** llamado `apuntes` y le añade el archivo
   `alumno/.github/workflows/sincronizar.yml`, en la misma ruta: `.github/workflows/sincronizar.yml`.
2. En **Settings** › **Environments** crea `sincronizacion` (solo para la rama `main`) y `espera` (con
   **Wait timer** de 30 minutos).
3. En **Settings** › **Secrets and variables** › **Actions** › **Variables** crea `PROGRAMA`, con el valor
   `TU_USUARIO/onenote-latex`.
4. En el entorno `sincronizacion` crea la variable `MICROSOFT_APLICACION`, con tu identificador de Microsoft.
5. Guarda sus credenciales como explica [credenciales.md](credenciales.md), en su repositorio.
6. Enciende la sincronización: variable del repositorio `SINCRONIZAR` con el valor `si`.
7. En el iPad abre la dirección de los alumnos, entra con su cuenta de Microsoft y la añade a la pantalla de inicio.
8. Escribe la página **«Mi letra»**: [uso.md](uso.md#enseñar-tu-letra).

## Lo que hay que contarle

- El programa que se ejecuta con sus credenciales lo publicas tú: tiene que fiarse de ti y de lo protegida que esté tu
  cuenta de GitHub.
- Si caduca un permiso de Microsoft, de Claude o de GitHub, lo renueva ella. La app avisa antes.
- No ves sus páginas. Para arreglar un fallo te tiene que mandar una captura.
