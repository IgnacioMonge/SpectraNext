# Pruebas del backend Spectranext

Las pruebas de noviembre de 2026 compararon la ROM estable
`1.5-540277fd` con la beta `1.6-5fa04408` y comprobaron el enlace selectivo,
los motores asíncronos y XFS en el cartucho.
[Imágenes y contratos verificados](sources.md#ota-review-2026-11-25)

## Pruebas de host y Z80

El comparador encontró 36 comprobaciones sin cambios entre 1.4 y 1.5,
y cuatro diferencias de montaje en 1.6 beta. `make -C driver check`
comprueba el guardado relativo, los límites de escritura a SRAM, el enlace
aislado de la API, el reemplazo atómico y la restauración del estado de
paginación e interrupciones por el puente ROM. Consulta la
[composición y el coste del driver](driver.md#direct-source-composition).

El TAP de Q15 del primer lote (`driver/build/persistence-proof.tap`)
ocupa 11 159 bytes y tiene SHA-256
`364b3d78c9ea34d255018e274e595a73fad071ab40c67d86df834d5703cc2d2b`.
El cartucho mostró `PASS XFS Q15 3/3` con este TAP y los valores
`0 / 0 / 0 / 3`. La atribución a `1.5-540277fd` requiere identificar el
firmware del cartucho. [Registro de la prueba física](status.md#q15-persistence-on-cartridge-2026-11-27).

## Implementación y pruebas en FuseX

Las pruebas de la API `0.15.0` se realizaron con FuseX `1.10.1-fusex-0.3` en
Classic 48K y la misma ROM Z80 de 128 KiB de la OTA estable. El instalador y el
validador de informes reconocen `1.5-540277fd`.

| Prueba | Configuración y resultado |
| --- | --- |
| Regresiones | En 1.5, el TAP rechazó el desbordamiento de SRAM, conservó el temporal ante un destino inválido, creó y sobrescribió un fichero relativo y reconoció el diagnóstico de motor ZIP desconocido. |
| Montaje XFS | El mismo TAP alternó XFS local y HTTP de solo lectura en el slot 3. En 1.5 las cuatro mutaciones necesitaron 4 `OPENDIR` y 1 `CLOSEDIR` auxiliares. En una copia de FuseX con la ROM Z80 de la OTA beta pasaron con 0 y 0. Se verificaron el destino, el contenido y el reemplazo atómico. En este segundo ensayo solo se sustituyó la ROM Z80. |
| Motor asíncrono | En 1.5, el canal 1 produjo el resultado JSONPath `42` mientras el programa también usó el canal 0. Se comprobó el rechazo de un segundo envío, el resultado repetido y el error de motor desconocido. |
| Latencia del bucle | En 1.5, el servidor demoró un segundo un único `GET /delayed.json`. Hubo 51 consultas pendientes y el bucle avanzó 51 veces. El mayor intervalo entre consultas fue de un fotograma (20 ms a 50 Hz). La consulta 52 recogió el resultado y el TAP verificó el contenido `42`. |
| Q15 | Un único perfil privado sobrevivió al reinicio de FuseX. El primer arranque completó `SETUP`. El segundo devolvió `SHADOW VIEW ERR 2` al volver a abrir el fichero. El modelo del emulador no recupera la copia anterior al eliminar la nueva. La ejecución en FuseX terminó en la fase 2. [Reproducción y prueba física](persistence.md). |

El detector XFS opcional ocupa 270 bytes de código y uno de estado.
La inicialización reparte la lectura de la ROM en ocho ventanas. La mayor
ocupó como máximo 4,2 ms a 3,5 MHz en el arnés Z80. El módulo asíncrono añade
409 bytes al binario del consumidor de referencia. La consulta de una
operación pendiente, después de inicializar, midió 0,32 ms en el arnés.
En el cartucho, la prueba HTTP terminó en 54 fotogramas, con 53 consultas
pendientes y un intervalo máximo de un fotograma entre consultas. El motor
asíncrono pasó ambas pruebas. En la primera ejecución, MOUNTS volvió a leer
`LOCAL` y LAYER confirmó que esa entrada ocultaba `ATOM`. Con el backend
corregido, la reapertura inmediata de `/MTS_B` en el cartucho mostró
`OK /MTS_B READ 4 ATOM` y la prueba terminó con `PASS XFS MOUNT SLOT`.
El TAP de persistencia volvió a leer esos cuatro bytes tras el apagado y
encendido del Spectrum. [Resultados de persistencia](status.md#mounts-persistence-on-cartridge-2026-11-28)
[Resultados físicos y TAP](status.md#async-engine-and-xfs-mount-slots-on-cartridge-2026-11-28).

Las pruebas de host cubren los errores de ZIP y HTTP 429 de la beta. El
controlador de la distribución oficial de FuseX ejecutada todavía devuelve
«motor desconocido» para ZIP. Los fallos inyectados de `GETCWD` se ejercitan
por separado con el código Z80 y un simulador de las llamadas de ROM.

### Repetir las pruebas de una sesión

Desde la raíz del repositorio:

```sh
make -C driver backend-proof engine-async-proof engine-async-latency-proof mount-slot-proof
tools/dev fusex-test driver/build/backend-proof.tap --expect "PASS BACKEND GUARDS"
tools/dev fusex-test driver/build/engine-async-proof.tap --expect "PASS ENGINE ASYNC"
```

Para las pruebas de montaje y latencia, ejecutar
`driver/tests/fusex_http_fixture.py` con Python 3 en otra terminal. Sirve
`MTS_MARK` con seis bytes (`REMOTE`) y retrasa un segundo la respuesta de
`delayed.json` en `127.0.0.1:18765`. Con el servidor en marcha:

```sh
tools/dev fusex-test driver/build/mount-slot-proof.tap --expect "SELF SELECT 0" --expect "NATIVE OPENDIR 4 CLOSEDIR 1" --expect "PASS XFS MOUNT SLOT"
tools/dev fusex-test driver/build/engine-async-latency-proof.tap --expect "PASS ENGINE ASYNC LATENCY"
```

Para repetir la variante beta, copiar el directorio portable de FuseX a un
directorio de pruebas y sustituir en esa copia `roms/spectranet.rom` por
`build/firmware/1.6-5fa04408/z80/flash.bin`. Pasar el ejecutable de esa
copia con `--exe` y esperar `SELF SELECT 1`, `NATIVE OPENDIR 0 CLOSEDIR 0`
y el mismo veredicto final. En Windows se usa `tools\dev`.

### Cargar las tres pruebas en el cartucho

Obtén la IPv4 del PC con `tools/dev ip`. Compila con
`make -C driver BUILD=build/cart-http PROOF_HTTP_IP=<IPv4> engine-async-proof engine-async-latency-proof mount-slot-proof`.
Arranca `driver/tests/fusex_http_fixture.py --bind <IPv4>` con Python 3 y
mantén el servidor en marcha durante las pruebas de latencia y montaje.
El servidor responde en TCP 18765. La compilación predeterminada de FuseX
usa `127.0.0.1`.

Sirve los TAP de `driver/build/cart-http/` por TNFS en el slot 2 y
selecciona `%fs 2` antes de cada carga. Las pruebas trabajan con el XFS
local en el slot 0. Las dos últimas desmontan el slot 3 para usarlo con HTTP.
