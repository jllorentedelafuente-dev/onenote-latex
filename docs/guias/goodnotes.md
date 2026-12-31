# Usar la app con GoodNotes

La app lee los cuadernos que haya en su carpeta de OneDrive, dentro de `goodnotes`. No necesita ningún permiso nuevo.

## Que se lean solos

En el iPad, en los ajustes de GoodNotes, busca la copia de seguridad automática (**Auto Backup**) y pon:

1. **Servicio:** OneDrive, con la misma cuenta de Microsoft con la que entras en la app.
2. **Formato:** documento de GoodNotes. Si solo se copia el PDF, la app no ve los trazos.
3. **Carpeta:** la que enseña la app en **Sincronización** › **Notas de GoodNotes**. Suele ser
   `Aplicaciones/Apuntes/goodnotes`.

GoodNotes copia el cuaderno cuando cambia y la app lo lee en la siguiente sincronización. Las carpetas de GoodNotes se
conservan.

## Subir un cuaderno a mano

En GoodNotes, exporta el cuaderno como **documento de GoodNotes**. En la app, abre **Sincronización** › **Notas de
GoodNotes** › **Subir un cuaderno**. Si subes otra vez el mismo, sustituye al anterior y solo se leen las páginas que hayan
cambiado.

## Qué esperar

- Sale un PDF por página, en la carpeta **GoodNotes**. Lo que recuadres sigue siendo una sección.
- El papel oscuro pasa a blanco y la tinta blanca, a negra. Los demás colores se conservan.
- Lo que subrayes con el **fluorescente** sale resaltado de su color. Se resalta la fórmula o la línea entera, aunque solo
  hayas marcado una parte. Si escribes con él en un hueco, se transcribe como la demás tinta, en un tono más oscuro.
- Si escribes **encima de un PDF**, primero sale la hoja impresa con lo que has escrito encima y, debajo, tu letra en LaTeX.
  El texto impreso no se transcribe. Una hoja sin nada escrito a mano, solo con fluorescente, no se convierte.
- Las imágenes giradas y las pegatinas se sustituyen por un aviso.
- Un cuaderno de más de 250 MB no se lee: divídelo.
- GoodNotes no borra sus copias. Si borras un cuaderno allí, borra también su archivo en OneDrive y sus páginas pasarán a
  **Eliminados**.

El formato de GoodNotes no es público y puede cambiar con una actualización. Si pasa, la app avisa de que no puede abrir el
cuaderno; los PDF que ya tengas no se tocan.
