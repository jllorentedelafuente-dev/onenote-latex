# Registrar la aplicación en Microsoft

Solo se hace una vez, desde el ordenador. No cuesta nada y no pide tarjeta. Si en algún paso aparece una petición de
tarjeta, para ahí: no es la opción correcta. `TU_USUARIO` es tu nombre en GitHub.

## 1. Conseguir un directorio propio

1. Abre <https://azure.microsoft.com/free/students> y pulsa **Start free**.
2. Entra con **la cuenta personal de Microsoft que usas en OneNote**, no con la de la universidad.
3. Cuando pida demostrar que estudias, escribe el correo de la universidad y confirma el mensaje que te llegue.

Para comprobarlo, abre <https://entra.microsoft.com>. Arriba a la derecha debe salir tu cuenta personal y un directorio
que no sea el de la universidad (suele llamarse «Directorio predeterminado»). Si sale el de la universidad, no sigas.

## 2. Registrar la aplicación

1. En <https://entra.microsoft.com>: **Entra ID** › **App registrations** (Registros de aplicaciones) › **New registration**.
2. Nombre: `Apuntes`.
3. **Supported account types**: **Personal accounts only** (solo cuentas personales).
4. En **Redirect URI** elige **Single-page application (SPA)** y escribe exactamente, con la barra final:
   `https://TU_USUARIO.github.io/onenote-latex/`
   **Cambia `TU_USUARIO` por tu nombre en GitHub**; si se queda tal cual, no podrás entrar.
5. Pulsa **Register**.
6. En **Authentication** añade otra plataforma, **Mobile and desktop applications**, con la dirección `http://localhost`.
7. Copia el **Application (client) ID** de la portada del registro. No es secreto.

No crees ningún «client secret»: no hace falta y sería una contraseña más que proteger.

## 3. Autorizar la lectura

Se hace después de la segunda auditoría. En una ventana de PowerShell:

```powershell
cd "C:\Claude code\Latex\sync\herramientas"
& "C:\Claude code\Latex\.venv\Scripts\python.exe" autorizar.py IDENTIFICADOR TU_USUARIO/onenote-latex
```

Se abre el navegador. Microsoft debe pedir solo dos cosas: **leer tus cuadernos de OneNote** y **acceder a la carpeta de
la aplicación en OneDrive**. Si pide algo más, cancela.
