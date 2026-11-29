# Arquitectura del backend Spectranext

Spectranext ofrece red y almacenamiento XFS a un ZX Spectrum clásico en modo
48K. La aplicación usa el driver C/ASM de z88dk y el driver despacha a la tabla
de llamadas del cartucho. La interfaz de red y la de archivos se pueden enlazar
por separado.

[Inicio rápido](driver.md#build-your-first-tap) · [Guía de API](api.md) ·
[Pruebas del backend](backend-implementation-plan.md)

## Red y archivos

La capa de transporte de la aplicación conserva su protocolo y su sesión. El
driver gestiona DNS, conexiones, espera de eventos y transferencias. Cada
recepción requiere un `POLLIN` previo. Las escrituras TCP pueden ser parciales.
[Contrato de sockets](sockets.md)

XFS expone los montajes locales y remotos a través de la API VFS. Selecciona
el slot antes de cada lote de operaciones. El slot 0 suele montar XFS local y
es el destino habitual de configuración y partidas. Un montaje HTTP(S) permite
leer recursos remotos. [Operaciones y persistencia de XFS](storage.md)

El mismo registro Z80 `A` transporta identificadores de sockets, archivos y
directorios. Cierra cada recurso con su llamada correspondiente: `CLOSE`,
`VCLOSE` o `CLOSEDIR`. Los buffers deben estar en RAM del Spectrum a partir
de `$4000`. Usa el driver en primer plano y deja las interrupciones y NMI al
sistema. [Memoria y paginación](memory.md)

## Integración

- Usa `spectranext.lib` para enlazar las operaciones necesarias y sus
  dependencias. El adaptador `esx_*` tiene una biblioteca propia y se configura
  con el mapa de memoria de la aplicación. [Enlace selectivo](driver.md#selective-linking-with-z88dk)
- Para integrar una aplicación existente, ejecuta el pipeline desde su
  directorio. SpectraNext aporta el runtime compartido y las herramientas
  de compilación y entrega. [Guía de porting](porting.md)
- Para arrancar desde el servidor, publica el TAP y sus recursos de solo
  lectura con `boot.zx`. Para ejecutar la aplicación desde XFS local,
  distribuye un paquete SPXI. [Entrega de aplicaciones](delivery.md)

## Verificación

`make -C driver check` comprueba lógica, ABI y composición del binario.
FuseX permite ejecutar TAPs con la ROM emulada. Para comprobar la radio,
TNFS real o la persistencia de las capas XFS, usa el cartucho físico.
[Herramientas y procedimientos](toolchain.md) · [Resultados medidos](status.md)
