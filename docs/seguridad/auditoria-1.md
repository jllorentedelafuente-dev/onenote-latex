# Auditoría 1: antes de publicar el código

Revisión del 2026-12-30 sobre los archivos que se publicarían, repetida sobre el historial tras el primer commit
(autor anónimo).

## Resultado

Sin hallazgos críticos ni altos, y sin vías de fuga conocidas abiertas.

| Qué se ha mirado | Cómo | Resultado |
|---|---|---|
| Credenciales, correos y carpetas personales | `scripts/comprobar_privacidad.py` sobre todos los archivos | Ninguna |
| Títulos, identificadores y nombre del usuario | Búsqueda con los datos reales, en local | Ninguno |
| Fórmulas y frases copiadas de los apuntes | Comparación con 266 transcripciones reales, en local | Ninguna |
| Tinta de las pruebas | Comparación trazo a trazo con la tinta real, en local | Ninguna coincidencia |
| Dependencias de Python | `pip-audit` sobre la lista con huellas | 1 sin corregir, no afecta |
| Dependencias de la app | `npm audit` | 0 |
| Flujos de GitHub | `zizmor` (modo auditor) y `actionlint` | 0 |
| Salidas de red del código | Lectura | Solo Microsoft, Claude Code y su descarga |
| Registro público | Lectura y pruebas con señuelos | Solo mensajes de una lista cerrada y códigos de error |

## Hallazgos

1. **Corregido.** `setuptools` 80.9.0 tenía dos fallos conocidos (CVE-2026-59890 y GHSA-xmj3-9gf7-h52w). Ahora, 84.2.1.
2. **Aceptado.** `pillow` 13.0.0, CVE-2026-137940: un TIFF preparado puede cerrar el programa a través de
   `ImageMath`. No se usa `ImageMath` y solo se abren PNG, JPEG, GIF y BMP. Aún no hay versión corregida.
3. **Corregido.** `docs/modelos.md` describía mediciones hechas con apuntes del usuario. No contenía apuntes, pero no
   hacía falta publicarlo.
4. **Corregido.** En el PC, MiKTeX no limita qué archivos puede leer LaTeX. En GitHub se compone siempre dentro de un
   contenedor sin red, sin credenciales y que solo ve la carpeta de la página.

5. **Corregido.** Una prueba contenía una frase corriente que coincidía con una de los apuntes. Se detectó con el
   repositorio aún privado, y se rehízo el historial antes de publicarlo.

## Medidas añadidas antes de publicar

- Solo se admiten tipos de archivo conocidos; cualquier otro se rechaza, igual que los datos incrustados.
- En el PC, cada commit, su mensaje y cada subida se comparan con los títulos, identificadores y textos reales. Si no
  hay con qué comparar, se bloquea.
- El registro público no dice cuántas páginas hay ni cuántas se convierten.
- Una prueba impide que un flujo publique archivos o resúmenes, o que otro que no sea la sincronización use secretos.

## Comprobado al publicar (2026-12-30)

- El aislamiento de LaTeX, ejecutado en GitHub: sin red ni credenciales, sin otros archivos de la máquina y con la
  memoria, el disco y el tiempo limitados. LaTeX sí puede leer los archivos públicos de su propia imagen.
- Detección de secretos y bloqueo al subirlos, activados. Nadie puede borrar ni reescribir la rama principal.
- Propuestas de cambios, incidencias y wiki, cerradas. Solo se admiten acciones de GitHub fijadas por su huella.
- El entorno con las credenciales solo se puede usar desde la rama principal. Aún no contiene ninguna.
- El historial anterior no está en el repositorio público.

## Pendiente

- Auditoría 2: buscar señuelos en registros, cachés y resultados con el sistema en marcha.
