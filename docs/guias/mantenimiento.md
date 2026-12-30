# Mantenimiento

`TU_USUARIO` es tu nombre en GitHub. La app avisa cuando hay algo que hacer. Aquí están los pasos de cada aviso.

## «La sincronización está parada»

1. Abre <https://github.com/TU_USUARIO/onenote-latex/actions>, elige **Sincronizar** a la izquierda y pulsa
   **Enable workflow** si aparece. GitHub apaga las tareas programadas tras 60 días sin cambios en el código.
2. Si estaba activa, abre la última ejecución. El código del final dice qué pasa:

   | Código | Qué significa | Qué hacer |
   |---|---|---|
   | 10 | Límite de Claude al 80 % | Nada: sigue solo cuando se renueva |
   | 11 | El uso extra de pago no consta como desactivado | Desactivarlo en claude.ai |
   | 12 | Claude no responde, o su credencial ha caducado | [Renovar la de Claude](credenciales.md) |
   | 30, 31 | Fallo de Microsoft o de la conexión | Esperar; si dura un día, avisar |
   | 32, 33 | Microsoft ya no acepta la credencial | [Volver a autorizar](registro-microsoft.md) |
   | Otro | Error del programa | Avisar con el número: no contiene nada privado |

3. Para lanzarla a mano: **Run workflow**.

## Encender y apagar

En una ventana de PowerShell, después de `cd "C:\Claude code\Latex"`:

- Encender: `gh variable set SINCRONIZAR --body si`
- Apagar: `gh variable delete SINCRONIZAR`
- Páginas por ejecución, 0 sin límite:
  `gh variable set LIMITE_PAGINAS --env sincronizacion --body 5`

## La lectura ha empeorado

En la app, abajo a la izquierda: **Sincronización** › **Volver a la manera de leer anterior**. Se aplica en la siguiente
ejecución, y lo descartado no se vuelve a proponer.

## Conservar el registro de Microsoft

Entra en <https://entra.microsoft.com> cada dos o tres meses: Microsoft puede bloquear los directorios sin uso. Azure for
Students se renueva cada año mientras estudies.
