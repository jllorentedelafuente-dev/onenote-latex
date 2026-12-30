# Puerta A: ¿entrega Microsoft la tinta?

Esta prueba usa el Explorador de Graph, una web oficial de Microsoft, para obtener un
permiso temporal. No hace falta registrar ninguna aplicación.

1. Abre <https://developer.microsoft.com/graph/graph-explorer> e inicia sesión con la cuenta
   personal que usas en OneNote.
2. En la barra de dirección de la consulta escribe
   `https://graph.microsoft.com/v1.0/me/onenote/sections`.
3. En la pestaña **Modify permissions**, busca `Notes.Read` y pulsa **Consent**. Elige solo ese,
   no `Notes.ReadWrite`.
4. Pulsa **Run query**. Debe responder en verde.
5. En la pestaña **Access token**, copia el texto.
6. En una terminal de PowerShell, desde la carpeta del proyecto, ejecuta la orden siguiente y
   pega el permiso cuando lo pida. No se verá nada al pegarlo.

   ```powershell
   .venv\Scripts\python sync\herramientas\puerta_a.py "Título de la página"
   ```

**No pegues ese permiso en ningún chat ni archivo.** Mientras dure, permite leer tus notas. Suele
caducar en aproximadamente una hora.

Para retirar el acceso después: <https://account.live.com/consent/Manage>, **Graph Explorer**,
quitar permisos.
