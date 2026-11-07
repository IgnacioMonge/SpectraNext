# Corpus del backend Spectranext

Referencia transversal compacta. Explica cómo se relacionan las superficies;
no replica sus tablas, pruebas ni historial. El contrato vinculante está en el
documento especializado y la evidencia mutable en [status.md](status.md).

## Ruta de lectura

| Necesidad | Autoridad |
| --- | --- |
| Identidad y exclusiones | [identity.md](identity.md) |
| Paging, ventanas y trampolines | [memory.md](memory.md) |
| TCP, DNS y registros ROM | [sockets.md](sockets.md) |
| VFS, XFS, slots y handles | [storage.md](storage.md) |
| Servicios propios del cartucho | [cart.md](cart.md) |
| Gestión Wi-Fi y compatibilidad anterior | [wifi.md](wifi.md) |
| Backend, seams y composición | [driver.md](driver.md) |
| Pipeline de consumidores | [porting.md](porting.md) |
| Build, FuseX y hardware | [toolchain.md](toolchain.md) |
| Procedencia del canon | [sources.md](sources.md) |
| Aceptaciones y hashes | [status.md](status.md) |
| Firmware 1.1, SDK y capacidades por portar | [firmware-1.1.md](firmware-1.1.md) |

Use este corpus cuando el trabajo cruce varias superficies. Para un cambio
local, lea solo su autoridad especializada.

## Modelo estable

Spectranext es un cartucho para ZX Spectrum clásico. No es ZX Spectrum Next,
DivMMC, SD, UART ni un módem ESP-AT. El Z80 usa servicios de alto nivel del ROM
del cartucho; no programa el W5100 ni habla con el ESP32-C3.

El target es una tercera plataforma que compone dos contratos independientes:

```text
aplicación / UI / reglas / sesión / protocolo       sin cambios
                         |
                    seam de red
                         |
        ESP-AT + UART          ROM Spectranext

assets y estado del producto
             |
        esxDOS o XFS           eje separado
```

El backend no posee MQTT, reglas de juego, UI, reconexión de producto, zona
horaria ni formatos de configuración. Un port cambia las seams y el build, no
reescribe la aplicación.

## Invariantes Z80

- Programa y buffers viven en RAM del Spectrum, `$4000+`; el presupuesto es
  Classic 48K.
- Con el cartucho paginado, el ROM del Spectrum no está disponible. Use
  `CALLBAS` o deje el cartucho fuera.
- `HLCALL $3FFA` e `IXCALL $3FFD` pagan entrada, llamada y salida. No requieren
  un `PAGEIN` previo.
- Use los helpers ROM para cambiar páginas; no programe puertos de paging.
- z88dk usa perfil `sdcc_iy`: preserve IX e IY en los puentes ASM.
- Las llamadas son de primer plano, no reentrantes y nunca desde ISR/NMI.
- Socket fd, file fd y directory handle son namespaces distintos aunque todos
  sean bytes en `A`. Socket cierra con `CLOSE`; fichero con `VCLOSE`;
  directorio con `CLOSEDIR`.
- Para assembly manda la tabla ROM (`A`, `BC`, `DE`, `HL` y trampolín), no una
  API BSD-shaped.

## Componentes

| Superficie | Implementación | Responsabilidad |
| --- | --- | --- |
| Puente ROM | `spxn_rom.asm` | Paging, registros, carry/zero y error ROM |
| TCP | `spxn.c` | Detect, estado, connect/listen/accept/poll/send/recv/close |
| DNS | `spxresolve.c` | Resolución independiente del estado TCP |
| Wi-Fi | `spxwifi.c` | Scan, SSID/BSSID/RSSI, conexión y desconexión; objetos del consumidor |
| Stream | `spxn_stream.c` | Completar short sends con presupuesto |
| UDP/SNTP | `spxudp.c`, `spxtime.c` | Datagramas caller-owned y UTC |
| TLS/SSH | `spxtls.c`, `spxssh.c` | Hostname, DNS, SNI y conexión 443; otros puertos y SSH por selector, sin prueba en hardware |
| VFS nativa | `spxf.c` | Archivos, directorios, seek, slots y persistencia |
| Compatibilidad VFS | `adapters/xfs_compat.asm` | Seam compacta `esx_*` parametrizada |
| Montajes | `spxmount.c`, `spxmount_rom.asm` | Bindings XFS/HTTP(S)/TNFS |
| Carga a SRAM | `spxload.c` | Operación 8 a páginas SRAM reservadas, sin prueba en hardware |
| Controlador | `spxinfo.c`, `spxengine.c` | Texto/mensajes opacos, versión y engine |
| Pipeline | `tools/dev.py`, `tools/port_pipeline.py` | Gates, build y entrega |
| Instalador | `tools/build_installer.py`, `driver/installer/` | Recurso SPXI genérico |

El C ordinario conserva política y validación comprobables en host. El ASM se
limita al cruce de ABI, paging y seams compactas.

## Contratos de red

La seam del consumidor debe absorber:

1. detección y estado antes de abrir recursos;
2. DNS antes de conectar por hostname;
3. short sends hasta completar o agotar presupuesto;
4. `POLLIN` antes de cada `RECV`;
5. drain de `POLLIN|POLLHUP` antes de cerrar;
6. listener y accepted fd como recursos distintos;
7. cierre y rollback en toda salida;
8. TLS mediante su wrapper, no raw TCP 443.

No introduzca UART virtual, comandos AT, `+IPD`, anillos RX ni otra máquina de
estados para imitar el backend antiguo.

## Contratos de almacenamiento

Estas reglas describen la aceptación existente en 0.9/1.0. Firmware 1.1
documenta prioridad USB > RAM > flash > ROMFS y reemplazos temporales sobre
archivos committed. No extrapole la durabilidad anterior a esa versión:
[evaluación y pruebas pendientes](firmware-1.1.md#storage-requires-renewed-acceptance).

- Seleccione explícitamente el slot antes de cada lookup controlado.
- Assets remotos son de solo lectura; configuración y partidas van a XFS local.
- Un fichero nuevo requiere commit una vez. Sobrescribir un path flash existente
  no requiere ni admite un segundo commit.
- El adaptador genérico resuelve la creación bajo un padre flash: escanea el
  padre, materializa su capa RAM con `MKDIR` cuando falta el hijo y realiza una
  única apertura de escritura. El consumidor no replica esta transacción.
- `READDIR` necesita 256 bytes y no devuelve dirents esxDOS.
- El límite de handles de archivos y directorios es compartido.
- Estado del adaptador, scratch de directorio y rangos vivos del consumidor se
  enlazan explícitamente; el ensamblador rechaza solapes inválidos.
- Limpie solo temporales creados por la operación fallida. No borre estado
  preexistente durante rollback.

En el modelo instalado, el instalador descarga el paquete a SRAM y cierra
su handle remoto. Valida y expande desde SRAM hacia temporales XFS de cada
archivo; los cierra, hace commit, verifica y promueve con RENAME.
No intercala handles TNFS y XFS.

El [arranque directo HTTP(S)](porting.md#direct-https-launch-without-installation)
es otra opción: abrir los assets antes del primer acceso local o de la sesión
de red, conservar sus descriptores y reutilizar READ/SEEK. El adaptador compacto
ofrece `SPXN_XFS_KEEP_HANDLES`; configuración y partidas siguen en slot 0.
La guía incluye empaquetado, errores, límite de cuatro handles y prueba real
apagando solo el servidor. Los assets se descargan de nuevo tras apagar el
Spectrum; su caché de sesión no es persistencia de partidas.

## Pipeline de un consumidor

El trabajo se ejecuta desde el checkout consumidor:

```text
<SpectraNext>/tools/dev port request
        -> port check
        -> port run
        -> checklist hardware generado
```

El consumidor posee manifest, fuentes de pantalla, outputs, reportes,
artefactos e historia Git. SpectraNext aporta tooling y runtime genéricos sin
guardar estado del consumidor.

Una solicitud del consumidor no autoriza escrituras en SpectraNext. Durante el
port, este checkout es una dependencia committed y de solo lectura. La
adaptabilidad se resuelve en tres niveles:

1. opciones declaradas del manifest/build y seams autorizadas del consumidor;
2. cambios específicos del producto, autorizados y realizados por separado en
   el repositorio del producto;
3. una capacidad genérica bloqueante, implementada aquí como cambio mínimo,
   agnóstico, compatible y con commit propio antes de reanudar el consumidor.

Que una idea parezca reutilizable no le concede autoridad para entrar en el
canon. Sin embargo, una reparación genérica que cumpla esas condiciones tiene
autorización permanente y no requiere interrumpir al usuario. Reserve
`PLATFORM_CHANGE_REQUIRED` para cambios incompatibles, decisiones globales de
UX, firmware/hardware, acciones destructivas o alternativas de diseño reales.
Una vez probada y comprometida la extensión, el port continúa contra el nuevo
commit de autoridad.

Cambios permitidos en el producto:

- variables y targets de build;
- listas de fuentes;
- backend de almacenamiento;
- guards en la seam.

Reglas, UI, sesión y protocolo quedan intactos. El target selecciona juntos red
Spectranext y XFS, elimina ESP-AT/UART/esxDOS y enlaza las fuentes genéricas
desde `SPXN_DIR`. Un producto no copia ni bifurca el runtime del instalador.

`port check` fija la frontera de cambios y contratos. `port run` enlaza los
builds host, Classic y Spectranext con los artefactos candidatos. Solo después
se usa la lista hardware generada.

## Instalador genérico

El manifest declara el producto, versión, firmware mínimo, TAP de lanzamiento,
archivos inmutables, pantalla y una colocación `top` o `bottom`.

Contrato visual:

- el usuario entrega `.scr` o PNG;
- la imagen original compilada permanece intacta;
- si el PNG no tiene geometría Spectrum, el compilador lo adapta conservando
  proporción e informa la transformación;
- runtime y preview sobreimprimen un panel compacto centrado arriba o abajo;
- panel, barra y mensajes usan PAPER negro, INK blanca y fuente condensada;
- el panel no reserva ni borra el resto de filas de la imagen.

El compilador emite `boot.zx`, launcher local, paquete SPXI, pantalla,
`package.json`, `index.txt`, `index.html` y `.nojekyll`. Valida nombres,
cardinalidad del launcher y del marcador de versión, offsets, tamaños, CRC y
límites conjuntos de RAM y SRAM. `index.html` es un extra de host para que
GitHub Pages no 404 la raíz HTTPS que monta el cartucho; no entra en
`index.txt` ni en el paquete SPXI. La pantalla nunca se usa como staging del
paquete. La URL canónica es la raíz HTTPS con barra final; un acortador solo
es alias de tecleo y no se envía al Resource Index.

El recurso publicado es de solo lectura y usa el montaje heredado del launcher
(el Index usa slot 2). En el modelo instalado, programa y estado viven en
slot 0; en el directo, solo el estado necesita almacenamiento local.
`boot.zx` es remoto y reservado; no se instala como autoboot local.

## Operación

Use `tools/dev` (`tools\dev` en Windows) como entrada única:

| Comando | Propósito |
| --- | --- |
| `doctor` | Comprobar dependencias y entorno |
| `build` | Gates y artefactos de plataforma |
| `port ...` | Pipeline de consumidores |
| `installer ...` | Compilar recurso SPXI |
| `deploy` | Publicar artefacto e índice de forma atómica |
| `tnfs` / `probe` | Servir y verificar TNFS |
| `http` | Fallback remoto de solo lectura |
| `fusex` | Sesión interactiva con perfil local saneado |
| `fusex-test` | TAP desatendido con veredicto por stdout |

Hardware se alimenta por pull Wi-Fi. No retire el cartucho ni conecte USB-C con
el Spectrum encendido. TNFS es el transporte normal; HTTP es fallback de solo
lectura. FuseX valida integración emulada donde es representativo, pero no
modela Wi-Fi, TNFS ni todas las capas físicas XFS.

## Autoridad de validación

1. Tests host: lógica, registros, errores y rollback.
2. Gates Z80: ABI, layout y artefacto real.
3. FuseX: integración ROM emulada soportada.
4. Cartucho físico: binding final de firmware y hardware.

No repita pruebas físicas cerradas para obtener el mismo dato. Consulte
[status.md](status.md) y abra una prueba nueva solo cuando una capacidad
concreta carezca de evidencia vinculante.

## Diagnóstico rápido

| Síntoma | Comprobación decisiva |
| --- | --- |
| `recv` bloquea | Último `poll` debe contener `POLLIN` |
| Datos finales se pierden | Drenar `POLLIN|POLLHUP` antes del cierre |
| Inbound conecta sin datos | Usar accepted fd, no listener |
| Envío incompleto | Completar short sends con presupuesto |
| Save aparece en TNFS | Fijar slot 0 antes de escribir |
| Fichero desaparece al apagar | Faltó commit del fichero nuevo |
| Segundo commit falla | El path ya era flash; sobrescribir sin recommit |
| Crear hijo bajo padre flash falla | Usar la transacción del adaptador genérico |
| Apertura devuelve `$23` | Slot seleccionado pero no montado |
| Texto vivo se corrompe tras file UI/save | Revisar solape del scratch XFS enlazado |
| FuseX arranca con estado anterior | Lanzar mediante `tools/dev fusex` |
| FuseX pasa y hardware falla | Reducir al contrato físico no emulado |
| Instalador abre el slot equivocado | Fuente publicada es slot 2; destino es slot 0 |

## Límites soportados

El backend es foreground, no reentrante, Classic 48K, con un TCP conectado por
instancia y recursos VFS limitados por el ROM. No ofrece UART, AT, W5100 raw,
esxDOS, SD, NextRegs, `.nex`, NMI propio, banking host, TLS fuera de 443 ni
SSH con prueba en hardware, ni llamadas desde interrupciones. Una necesidad fuera de este contrato requiere
una capacidad y una prueba explícitas; no constituye trabajo implícito del
pipeline.

## Cierre

- Gates deterministas verdes.
- Artefactos candidatos identificados por hash.
- Consumidor dentro de la frontera autorizada.
- Instalación, lanzamiento, estado y sesión probados según su checklist.
- Confirmación final en cartucho registrada en `status.md`.
- Un commit semántico y push solo con árbol limpio y upstream sincronizado.
