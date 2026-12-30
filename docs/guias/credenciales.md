# Credenciales: crear, renovar y retirar

Las credenciales están cifradas en GitHub, en el entorno `sincronizacion`. Nadie puede volver a leerlas, tampoco tú: solo
se sustituyen o se borran. **Nunca las pegues en un chat, un correo o un archivo.**

Las órdenes se escriben en una ventana de PowerShell, después de `cd "C:\Claude code\Latex"`. Las que guardan un secreto lo piden aparte y no lo muestran.

## Claude (dura un año)

1. `claude setup-token`: se abre el navegador y, al aceptar, la ventana enseña la credencial. Cópiala.
2. `gh secret set CLAUDE_CREDENCIAL --env sincronizacion` y pégala cuando
   la pida.
3. Apunta cuándo caduca, con el año siguiente:
   `gh variable set CLAUDE_CADUCA --env sincronizacion --body 2027-12-30`
4. Cierra la ventana y copia cualquier otra cosa, para que la credencial no se quede en el portapapeles.

Antes, comprueba en claude.ai que el uso extra de pago y «Help improve our AI models» siguen desactivados.

## Microsoft (se renueva sola)

Dura 90 días y cada semana se guarda una nueva. Si la app avisa de que caduca, repite el paso 3 de
[registro-microsoft.md](registro-microsoft.md).

## GitHub (para guardar la renovación de Microsoft)

1. GitHub › tu foto › **Settings** › **Developer settings** › **Personal access tokens** › **Fine-grained tokens** ›
   **Generate new token**.
2. Caducidad: un año. **Repository access**: **Only select repositories** › `onenote-latex`.
3. **Permissions** › **Repository permissions** › **Environments**: **Read and write**. Ningún otro.
4. **Generate token**, cópialo y guárdalo con
   `gh secret set RENOVACION_CREDENCIAL --env sincronizacion`.

Si caduca, la sincronización sigue, pero la de Microsoft deja de renovarse y la app avisa 14 días antes.

## Si sospechas de algo: cortar el acceso

Primero apágalo todo, y después retira cada permiso en su origen. Borrar un secreto de GitHub impide usarlo desde allí,
pero **solo el paso 2 lo anula** si alguien lo hubiera copiado.

1. Apagar y borrar:

   ```powershell
   gh variable delete SINCRONIZAR
   gh secret delete MICROSOFT_CREDENCIAL --env sincronizacion
   gh secret delete CLAUDE_CREDENCIAL --env sincronizacion
   gh secret delete RENOVACION_CREDENCIAL --env sincronizacion
   ```

2. Anular en el origen:
   - **Microsoft:** <https://account.live.com/consent/Manage> › `Apuntes` › quitar el acceso.
   - **Claude:** en los ajustes de claude.ai, busca las autorizaciones de **Claude Code** y revoca la credencial. Si no
     aparece, cierra la sesión en todos los dispositivos y pide a soporte que la anule.
   - **GitHub:** **Settings** › **Developer settings** › **Fine-grained tokens** › **Revoke**.

3. En el iPad, cierra la sesión de la app: borra lo que tuviera guardado.

Los menús del paso 2 pueden haber cambiado: aún no se han probado con una credencial real.

Los apuntes y los PDF siguen en tu OneDrive. Para volver a empezar, crea las credenciales otra vez.
