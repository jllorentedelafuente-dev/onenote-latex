# Auditoría 3: con el sistema real

Hecha el 2026-12-31, tras conectar la cuenta real y con la sincronización encendida solo para cada ejecución suelta.

## Resultado

Ninguna vía de fuga conocida abierta.

| Qué se ha mirado | Cómo | Resultado |
|---|---|---|
| Registros públicos | Las tres primeras ejecuciones reales: títulos conocidos, correos y formas de credencial | Ninguno; solo mensajes de la lista cerrada |
| Permisos de Microsoft | Pantalla de permisos vista por el usuario y comprobación del programa | Leer OneNote, la carpeta propia de OneDrive y mantener el acceso. Nada más |
| Lo que ve un desconocido | Peticiones sin sesión | Sin acceso a secretos ni variables; lo único descargable es la app |
| App sin sesión | Navegador limpio | No pide ni muestra ningún dato |
| Cuenta de GitHub | Ajustes leídos por la API | Un solo colaborador, rama protegida, credenciales solo desde la rama principal, detección de secretos activa y sin avisos |
| Dependencias y flujos | `npm audit`, `pip-audit`, `zizmor` | Solo el aviso ya aceptado de `pillow`, que no afecta |
| Cortar el acceso | El usuario quitó el permiso en Microsoft y se lanzó una ejecución | Se detiene al entrar con el código 32, sin leer nada |

## Riesgos que permanecen

- El programa puede leer todo OneNote: Microsoft no permite limitarlo a unos cuadernos.
- Quien controle la cuenta de GitHub podría usar las credenciales. La defensa es la verificación en dos pasos y la
  [guía para cortar el acceso](../guias/credenciales.md).
- Los apuntes pasan por Anthropic al leerlos, como aceptó el usuario.
- Los horarios de las ejecuciones, su duración y las variables son públicos. No dan acceso a nada.
- Cambio posterior (31-12-2026): cada ejecución pide la siguiente. Lo hace un trabajo aparte, sin credenciales de Microsoft ni
  de Claude y sin código del repositorio. Su permiso temporal solo sirve para manejar las ejecuciones de este repositorio.
- Cambio posterior (31-12-2026): los cuadernos de GoodNotes entran por la carpeta de la app, sin permisos nuevos. Son archivos
  ajenos: el ensayo incluye uno dañado y otro con señuelos, y más de 10 000 alterados al azar solo dan el error previsto.
- Cambio posterior (31-12-2026): si se escribe sobre un PDF, su hoja se saca a un archivo nuevo con pdfLaTeX, en el mismo
  contenedor sin red ni credenciales. El documento final y OneDrive reciben solo esa hoja, no el PDF ajeno. Si está dañado o
  no acaba a tiempo, la página sale sin la hoja y lo dice.
- Tras quitar el permiso en Microsoft, lo que ya estuviera abierto puede seguir valiendo hasta una hora.

## Sin comprobar

- Que el token de GitHub puede guardar la renovación: se verá en la primera, una semana después de autorizar. Si falla, el
  acceso sigue valiendo y hay margen para arreglarlo.
- Anular las credenciales de Claude y de GitHub en su origen. No se han probado para no tener que crearlas de nuevo.
