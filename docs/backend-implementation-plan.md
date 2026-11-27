# Plan de implementación del backend Spectranext

Revisión del 25 de noviembre de 2026, a partir de `86c0597`. El mínimo
de plataforma sigue siendo `0.9-6fc153a3`. La referencia binaria estable
es `1.5-540277fd` y la beta revisada es `1.6-5fa04408`.
[Imágenes y contratos verificados](sources.md#ota-review-2026-11-25).

| Orden | Trabajo | Criterio de aceptación |
| --- | --- | --- |
| 1 | Corregir el guardado relativo, los rangos de carga a SRAM y las rutas nativas de VFS. | El arnés Z80 conserva el fichero anterior si falla `GETCWD`. El cargador acepta el último byte de la última página válida. El reemplazo atómico comprueba el contenido visible y sigue enlazándose de forma independiente, con 803 bytes de código y 0 de BSS incremental. |
| 2 | Traducir los errores ZIP y HTTP 429 y registrar las cuatro diferencias XFS en el comparador de firmware. | Un ZIP inválido y un límite HTTP dan diagnósticos distintos. Un firmware sin ZIP conserva el error de motor desconocido. Las cuatro comprobaciones de montaje dan el mismo resultado en 1.4 y 1.5 y cambian en la beta 1.6. |
| 3 | Reducir las llamadas a ROM de `esx_freplace` para todos los firmwares soportados. | Un reemplazo selecciona el slot 0 una sola vez. Las entradas públicas independientes siguen seleccionándolo y el arnés comprueba creación, sobrescritura y fallos de cierre. |
| 4 | Reconocer la identidad de 1.5 en el proceso de entrega y verificar la persistencia física. | Contrastar el identificador exacto en la OTA y en FuseX y probar el validador de manifests e informes. Para aceptar la persistencia, ejecutar Q15 en el cartucho con slot 0 local y sin almacenamiento USB. Registrar tres arranques, dos ciclos de alimentación, firmware y SHA-256 del TAP. [Procedimiento Q15](persistence.md). |
| 5 | Evaluar la supresión de la apertura auxiliar de directorio en las cuatro operaciones XFS que ya guardan el montaje en 1.6. | Alternar slot local y remoto en el arnés y sobre el firmware candidato. Verificar el destino y contar `OPENDIR`/`CLOSEDIR`. Conservar la preparación del montaje para 1.5, versiones anteriores e imágenes desconocidas. Medir el coste de seleccionar la variante antes de integrarla. |
| 6 | Añadir un módulo opcional de motores asíncronos cuando un consumidor necesite atender teclado o red durante una copia o extracción. | Verificar primero la ABI de envío y consulta en la versión objetivo. Probar envío, ocupado, resultado y error, exclusión con matchmaking y restauración de página e interrupciones. Medir la latencia entre dos iteraciones de la interfaz y el tamaño enlazado en 48K. Un consumidor síncrono debe poder enlazar sin el módulo nuevo. [API del autor](https://docs.spectranext.net/api/libraries/spectranext#spectranext_enginecall_async--spectranext_enginecall_result). |

## Estado del primer lote

Los pasos 1–3 están implementados en la API del driver `0.14.0`. El comparador
da 0 diferencias entre las 36 comprobaciones de 1.4 y 1.5 y detecta las cuatro
previstas en 1.6 beta. En ese primer lote, el reemplazo atómico aportaba
369 bytes de código y 0 de BSS. Su limpieza usaba hasta 17 bytes de pila.
El adaptador completo crece 30 bytes de código, mantiene sus 20 bytes de
estado y conserva idéntico el binario mínimo.

La verificación `make -C driver check persistence-proof` pasó en Windows con
z88dk. La suite de herramientas omitió su caso de enlaces simbólicos en
Windows. Los arneses Z80 comprobaron el adaptador, el reemplazo atómico y
las cuatro combinaciones de paginación e interrupciones del puente ROM.

El TAP de Q15 del primer lote (`driver/build/persistence-proof.tap`)
ocupa 11 159 bytes y tiene SHA-256
`364b3d78c9ea34d255018e274e595a73fad071ab40c67d86df834d5703cc2d2b`.
El cartucho mostró `PASS XFS Q15 3/3` con este TAP y los valores
`0 / 0 / 0 / 3`. La atribución a `1.5-540277fd` requiere identificar el
firmware del cartucho. [Registro de la prueba física](status.md#q15-persistence-on-cartridge-2026-11-27).

## Implementación y pruebas en FuseX

El código implementa la API `0.15.0`. FuseX `1.10.1-fusex-0.3` ejecutó en
Classic 48K la misma ROM Z80 de 128 KiB de la OTA estable. El instalador y el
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
