# Mantenimiento

`TU_USUARIO` es tu nombre en GitHub. La app avisa cuando hay algo que hacer. Aquí están los pasos de cada aviso.

## «La sincronización está parada»

1. Abre <https://github.com/TU_USUARIO/onenote-latex/actions>, elige **Sincronizar** a la izquierda y pulsa
   **Enable workflow** si aparece. GitHub apaga las tareas programadas tras 60 días sin cambios en el código.
2. Si estaba activa, abre la última ejecución. El mensaje o el código del final dice qué pasa:

   | Mensaje o código | Qué significa | Qué hacer |
   |---|---|---|
   | «En espera» | Límite de Claude al 80 % | Nada: sigue solo cuando se renueva |
   | «Detenido: el uso extra…» | El uso extra de pago no consta como desactivado | Desactivarlo en claude.ai |
   | 12 | Claude no responde, o su credencial ha caducado | [Renovar la de Claude](credenciales.md) |
   | 30, 31 | Fallo de Microsoft o de la conexión | Esperar; si dura un día, avisar |
   | 32, 33 | Microsoft ya no acepta la credencial | [Volver a autorizar](registro-microsoft.md) |
   | Otro | Error del programa | Avisar con el número: no contiene nada privado |

3. Para lanzarla a mano: **Run workflow**.

Cada ejecución espera 30 minutos y pide la siguiente, porque GitHub se salta muchos turnos de su horario. Mientras
espera sale como **Waiting**: es lo normal. Si cancelas una, la cadena se corta y la reanuda el siguiente turno que
GitHub lance, o tú con **Run workflow**. La espera está en **Settings** › **Environments** › **espera**: si falta, la
cadena se detiene sola.

## Encender y apagar

En una ventana de PowerShell, después de `cd "C:\Claude code\Latex"`:

- Encender: `gh variable set SINCRONIZAR --body si`
- Apagar: `gh variable delete SINCRONIZAR`. La que estuviera esperando pide una más, que ya no hace nada.
- Páginas por ejecución, 0 sin límite:
  `gh variable set LIMITE_PAGINAS --env sincronizacion --body 5`

## La lectura ha empeorado

En la app, abajo a la izquierda: **Sincronización** › **Volver a la manera de leer anterior**. Se aplica en la siguiente
ejecución, y lo descartado no se vuelve a proponer.

## Si pierdes el acceso a Claude

Las páginas esperan y no se pierde nada: los PDF que ya tienes siguen en OneDrive. Hay un lector propio de reserva, pero
hoy solo funciona en el PC de desarrollo y no está conectado a la sincronización. Conectarlo es un trabajo aparte.

## Conservar el registro de Microsoft

Entra en <https://entra.microsoft.com> cada dos o tres meses: Microsoft puede bloquear los directorios sin uso. Azure for
Students se renueva cada año mientras estudies.
