# Auditoría 2: antes de conectar la cuenta real

Hecha el 2026-12-30 en GitHub, con páginas inventadas y credenciales falsas. Todas llevaban la misma palabra señuelo en
títulos, tinta, texto, LaTeX, nombres y credenciales. Después se buscó esa palabra en todo lo que queda a la vista.

## Resultado

Ninguna vía de fuga abierta entre las comprobadas. Aún no se ha conectado ninguna cuenta real.

| Dónde se ha buscado | Cómo | Resultado |
|---|---|---|
| Registros públicos | Registro completo del ensayo y dos ejecuciones de la sincronización | 0 señuelos |
| Disco de la máquina de GitHub | Todos los archivos de la carpeta del usuario, los temporales, el proyecto, `/tmp` y `/var/log` | 0 señuelos |
| Artefactos | Lista completa; solo existe el de la app publicada, descargado y revisado | 0 señuelos |
| Cachés | Solo existe la de Claude Code; su carpeta entra en la búsqueda en disco | 0 señuelos |
| App publicada | Comparada con el artefacto y abierta en un navegador | Solo código y la muestra inventada; ninguna petición a otros sitios |

## Ataques y fallos provocados

| Prueba | Resultado |
|---|---|
| LaTeX que intenta ejecutar órdenes y leer archivos | No se ejecuta ni lee nada; la página se convierte |
| Errores a mitad de una página, con señuelos en el mensaje | Al registro solo llega un código; la página queda pendiente |
| Credenciales falsas en la sincronización de verdad | Se detiene con el código 32, sin más datos |
| Qué recibe el lector | Solo la tinta y su propia credencial, no la de Microsoft ni la de GitHub |
| Conexiones del programa a otros servidores | Ninguna |
| Cambio ajeno: una rama con un flujo que pide las credenciales | GitHub rechaza el entorno. Sin pedirlo, el secreto llega vacío |

El cambio ajeno se simuló con una rama temporal, ya borrada. El repositorio tiene cerradas las propuestas de cambios.

## Hallazgos

1. **Corregido.** GitHub no admite secretos cuyo nombre empiece por `GITHUB_`, y así se llamaba el que guarda la
   renovación de Microsoft. No era una fuga, pero la credencial habría caducado a los 90 días. Ahora es
   `RENOVACION_CREDENCIAL` y una prueba lo vigila.
2. **Corregido.** `gh` dejaba un identificador suyo en la carpeta del proyecto. Lo paró el control previo al commit. Ahora
   se ejecuta en una carpeta temporal vacía.

## Riesgos que permanecen

- Las variables no son secretas y se ven en los registros: el identificador de la aplicación, la fecha de caducidad de la
  credencial de Claude y el límite de páginas. Ninguna da acceso a nada.
- Cualquiera puede ver cuándo se ejecuta la sincronización, cuánto dura y si espera por el límite de Claude.
- Quien controle la cuenta de GitHub podría usar las credenciales. Por eso importan la verificación en dos pasos y la
  [guía para cortar el acceso](../guias/credenciales.md).
- El permiso de lectura de Microsoft abarca todo OneNote; no se puede limitar a unos cuadernos.

## Qué falta comprobar con la cuenta real (auditoría 3)

- Que Microsoft concede solo los dos permisos previstos.
- Que al token de GitHub le basta el permiso «Environments».
- Desde qué dirección descarga OneDrive los archivos, para dejar solo esa en la política de la app.
- La revocación en Microsoft, Claude y GitHub: con credenciales falsas solo se han podido probar los pasos de GitHub.
