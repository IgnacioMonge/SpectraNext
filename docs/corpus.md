# Corpus del backend Spectranext

Referencia integral del backend mantenido por este repositorio. Explica por
qué existe, qué ofrece, cómo funciona, cómo se integra, cómo se prueba y qué
límites siguen abiertos.

Este corpus es la entrada de lectura transversal. Los documentos especializados
de `docs/` siguen siendo el contrato vinculante de cada superficie; los headers
públicos fijan la API que compila y [sources.md](sources.md) fija la procedencia
de los hechos del dispositivo. Si una descripción resumida aquí queda antigua,
manda la fuente especializada enlazada.

## Baseline actual

| Elemento | Contrato |
| --- | --- |
| Dispositivo | Cartucho **Spectranext** para ZX Spectrum clásico |
| No es | ZX Spectrum Next/TBBlue, UART, módem ESP-AT, DivMMC ni SD |
| Máquina objetivo | Classic 48K; imagen y buffers en `$4000+` |
| API pública | `0.8.0` (`SPXN_API_VERSION=0x000800`) |
| Firmware mínimo | `0.9-6fc153a3` o posterior |
| Compilador objetivo | z88dk newlib, target `zx`, `sdcc_iy` |
| Transporte normal de desarrollo | TNFS por Wi-Fi, UDP 16384 |
| Alternativa de lectura | HTTP, TCP 8000, solo lectura |
| Autoridad final | Prueba en cartucho físico |
| Última prueba integral | 2026-08-23: 11 PASS, 0 FAIL |

## Cómo consultar este corpus

| Pregunta | Empieza aquí | Contrato detallado |
| --- | --- | --- |
| ¿Qué es el cartucho? | [Identidad y propósito](#identidad-y-propósito) | [identity.md](identity.md) |
| ¿Qué puede hacer el backend? | [Capacidades](#capacidades) | [driver.md](driver.md) |
| ¿Cómo entra al ROM? | [Memoria, paging y ABI](#memoria-paging-y-abi) | [memory.md](memory.md) |
| ¿Cómo funcionan TCP, DNS o UDP? | [Red](#red) | [sockets.md](sockets.md) |
| ¿Cómo se guardan archivos? | [Almacenamiento y XFS](#almacenamiento-y-xfs) | [storage.md](storage.md), [cart.md](cart.md) |
| ¿Cómo lo integro en otro proyecto? | [Integración](#integración-en-un-proyecto) | [porting.md](porting.md), [driver.md](driver.md) |
| ¿Cómo compilo o despliego? | [Operación](#operación-desarrollo-y-entrega) | [toolchain.md](toolchain.md) |
| ¿Qué está probado realmente? | [Evidencia](#evidencia-y-estado-de-validación) | [status.md](status.md) |
| ¿Qué no está resuelto? | [Límites](#límites-no-objetivos-y-preguntas-abiertas) | [porting.md](porting.md) |
| ¿De dónde sale un dato del dispositivo? | [Mapa de fuentes](#mapa-exhaustivo-de-fuentes) | [sources.md](sources.md) |

## Identidad y propósito

Spectranext es un cartucho de red para el conector de expansión de un ZX
Spectrum clásico. Es compatible con Spectranet en la tabla de saltos del ROM,
pero añade un controlador RP2350, Wi-Fi mediante ESP32-C3, emulación W5100,
XFS, TLS y servicios propios.

El Z80 no habla con el ESP32-C3. Tampoco procesa comandos AT, tramas `+IPD` ni
registros W5100. Solo ve llamadas de alto nivel al ROM del cartucho mediante
`HLCALL` y `IXCALL`.

El backend existe porque los productos hermanos ya tienen una interfaz de red
estable, pero sus backends históricos dependen de una tubería UART y ESP-AT.
Imitar esa UART sobre `POLLFD`/`RECV` añadiría un búfer y una máquina de estados
falsos, ocultaría el bloqueo real de `RECV` y duplicaría responsabilidades que
el cartucho ya resuelve.

La solución es una tercera plataforma:

```text
aplicación / UI / reglas / sesión / protocolo       sin cambios
                         |
                  transport/link.h
                         |
            +------------+-------------+
            |                          |
       ESP-AT + UART             backend Spectranext
       NET_BACKEND=esp_at        NET_BACKEND=spectranext
            |                          |
       tubería de bytes          tabla de saltos ROM

almacenamiento del producto
            |
       esxDOS o XFS, como eje separado
```

Red y almacenamiento son contratos distintos porque sus handles y llamadas son
distintos. El target Spectranext selecciona ambos: red Spectranext más XFS.

### Qué permanece intacto en un port

- Reglas, UI, render, entrada, fuentes y lógica de producto.
- Sesión, MQTT, chat, protocolo, framing y formato en el cable.
- Parsers y buffers de producto, siempre que se alimenten desde la nueva
  interfaz de transporte.
- El header de seam existente, por ejemplo `transport/link.h`.

### Qué desaparece

- UART, ESP-AT, `AT+CIPSTART`, `AT+CIPSEND`, `+IPD` y `CIPMODE`.
- esxDOS/DivMMC, `RST 8` y la SD como almacenamiento.
- Dependencias de ZX Spectrum Next: NextRegs, Layer 2, sprites, Next UART y
  artefactos `.nex`.
- Cualquier NMI propio: el botón Magic y su menú pertenecen al cartucho.
- Suposiciones de RAM bancaria 128K hasta que exista prueba física.

## Capacidades

| Superficie | API o mecanismo | Estado |
| --- | --- | --- |
| Detección | `spxn_detect()`, `CTRLREG $033B` | Hardware probado |
| Estado de controlador/Wi-Fi/IP | `spxn_status()`, operación `$3EF0/0` | Hardware probado |
| DNS | `spxn_resolve()`, `GETHOSTBYNAME` | Hardware probado |
| TCP saliente | connect, poll, send, recv, close | Hardware probado |
| TCP entrante | listen, poll, accept, fd aceptado | Hardware probado, incluida ruta Q→R |
| Envío TCP completo | `spxn_send_all()` | Host probado; integra short sends y backpressure |
| UDP | `spxudp_*` | ABI y composición host probadas |
| Hora UTC por SNTP | `spxtime_sntp()` | Host probado; hardware/consumidor pendiente ([driver.md](driver.md)) |
| TLS 1.2 cliente | `spxtls_connect(hostname)` en 443 | Hardware probado |
| Archivos y directorios XFS | `spxf_*` | Host y hardware probados por operaciones |
| Montajes | `spxmount_*` | FuseX y hardware probado históricamente; target actual `0.9-6fc153a3+` |
| Persistencia XFS | `spxf_commit()` | Hardware probado tras power cycle |
| Info de controlador | `spxinfo_read()` | Hardware probado; texto opaco |
| Engine/JSONPath | `spxengine_call()` | FuseX y hardware probados |
| Empaquetado HTTPS | `tools/package_resource.py` | Tests host |
| Instalador SPXI | `tools/dev installer` | 15 tests y gates de artefacto |

El backend no incluye MQTT, un cliente SSH, política de reconexión, zona
horaria, configuración de producto ni UI. Esas responsabilidades siguen por
encima de la seam.

## Arquitectura del cartucho y del repositorio

### Hardware visto desde el Z80

| Componente | Responsabilidad |
| --- | --- |
| RP2350 | ROM, tabla de saltos, emulación W5100, sockets, XFS, USB y TLS |
| ESP32-C3 | Wi-Fi 2.4 GHz |
| Z80 | Llama al ROM; no controla el enlace interno ni programa el W5100 |

Tras inicializar, el Spectrum opera como 48K. El cartucho ocupa el borde y
elimina el modelo DivMMC/esxDOS. La red obtiene IP por DHCP. El menú NMI puede
configurar Wi-Fi, pero no entrega una API de IP a la aplicación distinta de
los servicios del ROM.

### Capas de software

| Capa | Archivos | Responsabilidad |
| --- | --- | --- |
| Puente ROM | `spxn_rom.asm`, `spxn_rom.h` | Único punto general que toca la tabla de saltos |
| Estado TCP | `spxn.c`, `spxn.h` | Detect, estado, rollback, puertos y poll-before-recv |
| DNS | `spxresolve.c` | Resolver sin arrastrar estado TCP |
| Stream | `spxn_stream.c` | Completar short sends con presupuesto acotado |
| UDP | `spxudp.c` | Socket datagrama con estado propiedad del llamador |
| Tiempo | `spxtime.c` | DNS + UDP/123 + validación SNTP + UTC/FAT |
| TLS | `spxtls.c` | Secuencia hostname/DNS/SNI/connect 443 |
| VFS | `spxf.c` | Archivos, directorios, seek, slot y commit |
| Montajes | `spxmount.c`, `spxmount_rom.asm` | Crear/eliminar bindings de slots |
| Extras | `spxinfo.c`, `spxengine.c` | Info opaca y engine del controlador |
| Compatibilidad | `adapters/xfs_compat.asm` | Seam compacta `esx_*` para consumidores existentes |
| Operación | `tools/dev.py` | Descubrimiento, build, deploy, servidores y collectors |
| Distribución | `tools/package_resource.py`, `driver/installer/` | Recurso HTTPS e instalador genérico SPXI |

El C ordinario contiene estado y validación para poder probarse en host contra
un ROM scriptado. El ASM queda concentrado en el cruce de ABI y paging.

## Memoria, paging y ABI

### Mapa con el cartucho paginado

| Rango | Uso |
| --- | --- |
| `$0000-$0FFF` | Flash permanente: librería de sockets y utilidades |
| `$1000-$1FFF` | Página A |
| `$2000-$2FFF` | Página B |
| `$3000-$3FFF` | SRAM permanente: sysvars, tabla y workspace |
| `$4000-$FFFF` | RAM del Spectrum; aquí viven programa y buffers |

Con el cartucho dentro, el ROM del Spectrum no está en `$0000-$3FFF`.
`RST 10`, `RST 16` o llamadas directas a BASIC ROM son inválidas; se usa
`CALLBAS` o se deja el cartucho fuera.

### Entrada y salida

| Dirección | Símbolo | Regla |
| --- | --- | --- |
| `$3FF9` | `PAGEIN` | Solo `CALL`; deja el cartucho dentro |
| `$3FFA` | `HLCALL` | Dirección objetivo en HL; pagina, llama y sale |
| `$3FFD` | `IXCALL` | Dirección objetivo en IX; pagina, llama y sale |
| `$007C` | `PAGEOUT` | Fetch M1 que despagina; contiene `RET` |

Las APIs públicas terminan siempre con el cartucho fuera. La aplicación no
debe envolver cada llamada con `PAGEIN`. Solo un bucle ASM dueño de un burst
directo puede paginar una vez y salir explícitamente.

Las páginas A/B se cambian con `SETPAGEA $3E33` y `SETPAGEB $3E36`, no con
`OUT ($003B)` o `OUT ($013B)`. SRAM de desarrollo empieza en `$C3`; `$C0`,
`$C1-$C2` y `$DC-$DF` están reservadas.

### ABI C/ASM

| Aspecto | Contrato |
| --- | --- |
| Toolchain | z88dk `sdcc_iy` |
| Símbolos | ABI SDCC habitual, `_name` |
| Cero argumentos | Convención C normal |
| Un argumento word/puntero | `__z88dk_fastcall`, valor en HL |
| Dos o más argumentos | `__z88dk_callee` |
| Resultado público | `int16_t` en HL |
| IX | Preservado; SDCC lo usa como frame pointer |
| IY | Preservado; z88dk/IM1 lo reservan |
| Interrupciones | Estado del llamador restaurado |
| Reentrancia | No |
| Contexto | Primer plano; nunca ISR ni NMI |

El ROM necesita combinaciones de A, BC, DE y HL que una firma C no expresa.
`struct spxn_regs` es un bloque de 7 bytes que el puente carga y vuelve a
escribir. El resultado del puente marca carry/zero y `spxn_rom_error()` conserva
el A del último carry. Ese byte es estado compartido y transitorio: hay que
copiarlo antes de otra llamada ROM.

`MOUNT` es la excepción: necesita el descriptor en IX mientras `IXCALL` también
necesita IX para la dirección. `spxmount_rom.asm` hace `PAGEIN`, llamada raw y
`PAGEOUT`, preservando IX, IY, carry y zero.

### Detección

`spxn_detect()` prueba el bit 7 de `CTRLREG $033B` con la secuencia corregida
del SDK:

1. Guarda el registro y conserva solo el bit 3 en las escrituras de prueba.
2. Escribe bit 7 a 0; Spectranext lo lee como 1.
3. Escribe bit 7 a 1; Spectranext lo lee como 0.
4. Si coincide el par invertido, deja esa última escritura. Restaurar el valor
   original en este camino puede dejar el cartucho paginado.
5. En otros resultados, restaura el byte guardado y sigue la detección clásica.

Devuelve `1` para Spectranext, `0` para Spectranet clásico y `-1` si no hay
cartucho. Solo `1` está soportado.

## Red

### Tabla ROM de sockets

El fd del ROM es siempre un byte en **A**, nunca HL. Carry indica error y A
contiene el código.

| Llamada | Dirección | Vía | Entrada principal | Salida |
| --- | --- | --- | --- | --- |
| `SOCKET` | `$3E00` | HLCALL | C=`SOCK_STREAM`/`SOCK_DGRAM` | A=fd |
| `CLOSE` | `$3E03` | HLCALL | A=fd | — |
| `LISTEN` | `$3E06` | HLCALL | A=fd | — |
| `ACCEPT` | `$3E09` | HLCALL | A=listener | A=nuevo fd |
| `BIND` | `$3E0C` | HLCALL | A=fd, DE=puerto | — |
| `CONNECT` | `$3E0F` | HLCALL | A=fd, DE→IPv4 BE, BC=puerto host | — |
| `SEND` | `$3E12` | HLCALL | A=fd, DE=buf, BC=len | BC=enviados |
| `RECV` | `$3E15` | HLCALL | A=fd, DE=buf, BC=max | BC=recibidos; bloquea |
| `SENDTO` | `$3E18` | IXCALL | A, DE, BC, HL→endpoint | BC=enviados |
| `RECVFROM` | `$3E1B` | IXCALL | A, DE, BC, HL→endpoint | BC=recibidos; bloquea |
| `POLL` | `$3E1E` | HLCALL | DE→fds, B=count | A=fd, B=flags |
| `POLLALL` | `$3E21` | HLCALL | — | A=fd, C=flags |
| `POLLFD` | `$3E24` | HLCALL | A=fd | C=flags, Z=idle |
| `GETHOSTBYNAME` | `$3E27` | IXCALL | HL=nombre, DE→4 bytes | IPv4 BE |

Flags de poll: `POLLCON=1`, `POLLHUP=2`, `POLLIN=4` y `POLLNVAL=128`.
`POLLCON` observa el handshake de un listener, pero no acepta por sí mismo.
`RECV` y `RECVFROM` bloquean: solo se llaman después de `POLLIN`.

### API TCP pública

```c
int16_t spxn_detect(void);
int16_t spxn_status(struct spxn_status *out);
int16_t spxn_resolve(const char *name, uint8_t *ip4be);
int16_t spxn_connect(const uint8_t *ip4be, uint16_t port);
int16_t spxn_listen(uint16_t port);
int16_t spxn_accept(void);
int16_t spxn_poll(void);
int16_t spxn_send(const void *buf, uint16_t len);
int16_t spxn_recv(void *buf, uint16_t max);
void    spxn_close(void);
uint8_t spxn_rom_error(void);
```

Todos los punteros requeridos son precondiciones no NULL. Buffers, hostname e
IPv4 deben permanecer en `$4000+` durante la llamada. `send` y `recv` aceptan
como máximo `SPXN_MAX_IO_SIZE=32767` porque el resultado es `int16_t`.

### Máquina de estados

```text
CLOSED --connect--------------------------> CONNECTED
CLOSED --listen---------------------------> LISTENING
LISTENING --accept------------------------> CONNECTED
cualquier estado --close-----------------> CLOSED
```

| Llamada | Estado legal |
| --- | --- |
| connect, listen | CLOSED |
| accept | LISTENING |
| send, recv | CONNECTED |
| poll | LISTENING o CONNECTED |
| close, detect, status, resolve | cualquiera |

Solo hay una conexión propiedad del driver. En escucha mantiene `listen_fd` y
el `conn_fd` devuelto por `ACCEPT` por separado. Poll, recv y send de datos
usan el segundo. `close` libera ambos si existen.

Si `SOCKET` funciona pero `BIND`, `LISTEN` o `CONNECT` fallan, el driver cierra
el fd antes de devolver. Un fallo ROM de `CLOSE` también hace olvidar el
handle, porque ya no es utilizable.

### Errores públicos

| Código | Valor | Significado |
| --- | --- | --- |
| `SPXN_OK` | 0 | Éxito |
| `SPXN_EROM` | -1 | Carry del ROM |
| `SPXN_EBADSTATE` | -2 | Estado incorrecto |
| `SPXN_EPORT` | -3 | Puerto destino reservado |
| `SPXN_ENOTSUP` | -4 | Hardware/API no soportado |
| `SPXN_EPOLLIN` | -5 | recv sin permiso POLLIN |
| `SPXN_EINVAL` | -6 | Argumento, puntero o tamaño inválido |
| `SPXN_EPROTO` | -7 | Resultado ROM fuera de contrato |
| `SPXN_ESENDSTALL` | -8 | Envío completo agotó su presupuesto sin progreso |

`spxn_poll()` sustituye el permiso anterior en cada llamada. Solo un
`POLLIN` conectado concede un único `recv`. Idle, error, otros flags o poll del
listener revocan cualquier permiso previo.

Cuando aparecen `POLLIN|POLLHUP` juntos, primero se drenan los datos y después
se trata el cierre.

### DNS, orden de bytes y estado

| Origen | IPv4 | Puerto |
| --- | --- | --- |
| `GETHOSTBYNAME`/`spxn_resolve` | big-endian/network | — |
| `CONNECT` | big-endian | BC host-order |
| `BIND` | IP implícita | DE, D alto/E bajo |
| Endpoint UDP | big-endian | words host-order |
| `$3EF0` op 0/op 5 | **host-order** | — |

No se pasa directamente una IP de `spxn_status()` a `spxn_connect()`.
`spxn_resolve()` ya produce el formato que `CONNECT` necesita.

### Flujos TCP

Salida:

```text
resolve(host) -> SOCKET -> CONNECT -> POLL/SEND/RECV -> CLOSE
```

Entrada:

```text
SOCKET -> BIND -> LISTEN -> POLLCON -> ACCEPT -> conn_fd
       -> POLL/RECV/SEND sobre conn_fd -> CLOSE conn_fd y listener
```

`ACCEPT` bloquea esperando peer. Debe entrar solo desde la seam existente de
“esperar cliente”, nunca desde ISR o loop de frame que deba seguir respondiendo.

### Short sends

`spxn_send()` devuelve `0..len`. Un resultado corto positivo es éxito parcial.
Cero es backpressure W5100, no desconexión.

`spxn_send_all(buf, len, zero_budget)` completa el buffer, avanzando tras cada
resultado positivo. Cada cero consume una unidad y llama al hook cooperativo
`spxn_send_idle()`. Devuelve `SPXN_OK`, el error negativo original o
`SPXN_ESENDSTALL`. El hook no debe reentrar en red ni llamar de nuevo al helper.

## UDP, SNTP y TLS

### UDP

`struct spxudp_socket` pertenece al llamador; así un servicio temporal no añade
estado TCP residente. La API es `open/sendto/poll/recvfrom/close`.

El endpoint ROM ocupa exactamente 8 bytes:

| Offset | Campo |
| --- | --- |
| 0..3 | IPv4 big-endian |
| 4..5 | Puerto remoto/origen, `uint16_t` host-order |
| 6..7 | Puerto local, host-order; 0 pide efímero al enviar |

Un datagrama mide como máximo 2047 bytes. Un `POLLIN` concede exactamente un
`recvfrom`. Cerrar olvida el fd incluso si el ROM devuelve error.

### SNTP

`spxtime_sntp()`:

1. Resuelve el servidor con el resolver común.
2. Abre UDP y envía una petición VN4 canónica de 48 bytes a puerto 123.
3. Espera usando el `timeout_ticks` y `spxtime_idle()` del producto.
4. Valida la respuesta.
5. Convierte el timestamp NTP era cero a UTC y a fecha/hora FAT.
6. Cierra en toda salida que haya abierto socket.

El producto aporta servidor, scratch, timeout, hook y destino. La zona horaria
y la política civil no pertenecen al backend. El rango soportado es 2018 hasta
el rollover de 32 bits del 7 de febrero de 2036.

El consumidor debe implementar `void spxtime_idle(void)`. El hook cede de
forma cooperativa durante la espera y no reentra en ninguna llamada de red.
`spxtime_parse_sntp(packet, length, out)` es también API pública: valida y
decodifica un paquete completo de al menos 48 bytes sin abrir red. Acepta la
era cero en el rango 2018-2036 y devuelve `SPXTIME_EINVAL` o
`SPXTIME_EPACKET` cuando la entrada o el paquete no cumplen el contrato.

Errores propios: `SPXTIME_EINVAL=-20`, `SPXTIME_ETIMEOUT=-21` y
`SPXTIME_EPACKET=-22`.

### TLS 1.2

El puerto destino 443 activa el offload TLS del cartucho; el Z80 envía y recibe
plaintext. SNI y validación de certificado dependen del hostname guardado por
DNS. La única secuencia segura es:

```text
spxtls_connect(hostname)
  = GETHOSTBYNAME(hostname) inmediatamente seguido de CONNECT(ip, 443)
después: spxn_poll/send/recv/close
```

No hay TLS por IP, TLS servidor ni TLS en 8883/6697. `spxn_connect()` raw
rechaza 443. También rechaza 22 porque ese destino activa el offload SSH y no
es un stream TCP ordinario.

## Almacenamiento y XFS

### Tres namespaces de handle

| Tipo | Apertura | Cierre |
| --- | --- | --- |
| Socket | `SOCKET $3E00` | `CLOSE $3E03` |
| Archivo | `OPEN $3EB1` | `VCLOSE $3ED2` |
| Directorio | `OPENDIR $3EAE` | `CLOSEDIR $3EDB` |

Los tres son bytes en A y pueden repetir el mismo valor. El tipo forma parte
de la identidad. Cruzar un cierre es un bug que el ROM no detecta.

### Tabla ROM VFS

| Llamada | Dirección | Contrato resumido |
| --- | --- | --- |
| `MOUNT` | `$3EA8` | IX→descriptor de 10 bytes, A=slot |
| `UMOUNT` | `$3EAB` | A=slot |
| `OPENDIR` | `$3EAE` | HL=path; A=dir |
| `OPEN` | `$3EB1` | HL=path, DE=flags, BC=mode; A=fd |
| `UNLINK` | `$3EB4` | HL=path |
| `MKDIR` | `$3EB7` | HL=path |
| `RMDIR` | `$3EBA` | HL=path |
| `SIZE` | `$3EBD` | No expuesto; inutilizable en XFS estable |
| `FREE` | `$3EC0` | No expuesto; inutilizable en XFS estable |
| `STAT` | `$3EC3` | HL=path, DE=resultado variable |
| `CHMOD` | `$3EC6` | HL=path, DE=mode/commit |
| `READ` | `$3EC9` | A=fd, **DE=buffer**, BC=max |
| `WRITE` | `$3ECC` | A=fd, **HL=buffer**, BC=len |
| `LSEEK` | `$3ECF` | A=fd, C=origen, DEHL=offset; DEHL=posición |
| `VCLOSE` | `$3ED2` | A=fd |
| `VPOLL` | `$3ED5` | No verificado |
| `READDIR` | `$3ED8` | A=dir, DE=buffer de 256 bytes |
| `CLOSEDIR` | `$3EDB` | A=dir |
| `CHDIR` | `$3EDE` | HL=path |
| `GETCWD` | `$3EE1` | DE=buffer |
| `RENAME` | `$3EE4` | HL=origen, DE=destino |
| `SETMOUNTPOINT` | `$3EE7` | A=slot 0..3 |
| `FREEMOUNTPOINT` | `$3EEA` | No verificado |
| `RESALLOC` | `$3EED` | No verificado |

`READ` usa DE y `WRITE` usa HL. `OPEN` recibe los words completos: flags en DE
y mode en BC. Flags públicos:

| Flag | Valor |
| --- | --- |
| `SPXF_RDONLY` / `WRONLY` / `RDWR` | `0x0001` / `0x0002` / `0x0003` |
| `SPXF_APPEND` | `0x0008` |
| `SPXF_CREAT` | `0x0100` |
| `SPXF_TRUNC` | `0x0200` |
| `SPXF_EXCL` | `0x0400` |
| `SPXF_COMMIT` | `0x8000` |

Seek usa `SPXF_SEEK_SET=0`, `CUR=1` y `END=2` con offset firmado de 32 bits.

### API nativa

`spxf.c` expone selección de slot, open/read/write/seek/close, unlink, mkdir,
rmdir, rename, commit, opendir/readdir/closedir, contador de handles y
`spxf_close_all()`.

`spxf_open_raw(path, de)` existe solo para proofs: pasa DE al ROM sin
interpretarlo y pone BC a cero. Consumidores normales usan `spxf_open()` con
flags y mode tipados.

Errores propios:

- `SPXF_EMAXOPEN=-10`: ya hay cuatro handles VFS.
- `SPXF_EBADF=-11`: handle ajeno o tipo incorrecto.
- `SPXF_EOF=-12`: fin normal de `READDIR`.

`spxf_read/write` también se limitan a 32767 bytes. `READDIR` puede producir
255 caracteres más NUL y exige buffer de 256. Al devolver carry, ese buffer no
se inspecciona.

`STAT` tiene 22 bytes fijos y después strings de longitud variable sin
capacidad en la llamada ROM. `spxf_stat()` está desactivado por defecto y solo
existe con `SPXF_ENABLE_STAT` para el canary acotado. No se habilita en
producto hasta probar que `SPXF_STAT_RAW_SIZE=278` basta. Tampoco está probado
que `mtime` sea un reloj real.

### Slots y capas

Hay cuatro slots, 0..3. Slot 0 arranca como `xfs://ram/` y presenta:

| Capa | Propiedad |
| --- | --- |
| ROMFS | Firmware, solo lectura |
| Flash | 4 MiB, persistente |
| RAM | 4 MiB PSRAM, temporal |

Lookup: ROMFS, flash, RAM. Los archivos nuevos nacen en RAM. Un commit los
mueve a persistencia flash. Un path ya respaldado por flash se sobrescribe en
sitio y **no** se commitea por segunda vez.

Un directorio visible solo desde flash no sirve todavía como padre RAM para un
hijo nuevo: tras confirmar por `READDIR` que el hijo no existe, cerrar el
directorio y repetir `MKDIR` sobre el padre materializa su vista RAM. `EEXIST`
es aceptable si esa vista ya estaba presente; el `OPEN O_CREAT` posterior es la
operación autoritativa. Este orden pasó el proof físico del adaptador el
2026-08-25. `O_EXCL` no discrimina existencia en el firmware probado.

HTTP(S) es solo lectura. TNFS puede ser lectura/escritura. Toda búsqueda usa el
slot actual salvo prefijo opcional `N:`. `spxf_select_slot()` solo selecciona;
no monta. El producto debe fijar explícitamente su slot antes de cada lote de
lookups. Las escrituras van al slot actual.

Archivos y directorios comparten un máximo total de cuatro handles. Nada se
cierra al volver a BASIC.

### Montajes

`spxmount_spec` contiene cinco punteros Z80 consecutivos: protocol, host, path,
user y password. Los campos opcionales vacíos son strings `""`, nunca NULL.

`spxmount_mount(slot, spec)` crea el binding sin seleccionar el slot.
`spxmount_unmount(slot)` lo elimina después de cerrar sus handles. Cero sin
carry significa protocolo desconocido y se traduce a `SPXN_ENOTSUP`; carry,
a `SPXN_EROM`. Una aplicación debe reservar normalmente slot 3 para recursos
externos y dejar slot 0 como XFS local.

### Persistencia correcta

Para un archivo o directorio nuevo:

1. Seleccionar slot 0.
2. Crear/escribir/cerrar.
3. Verificar éxito.
4. Commit exactamente una vez con `spxf_commit(path)`.

Para actualizar un path flash existente: abrir/escribir/cerrar, sin otro
commit. Si la primera escritura o cierre de un archivo nuevo falla, eliminar
solo ese path temporal para que un retry no lo confunda con contenido durable.

La prueba física confirmó tanto el commit directo de directorio como la
persistencia del padre al commitear un hijo nuevo.

## Servicios del controlador

### `$3EF0 SPECTRANEXT`

| Operación A | Función | Entrada/salida principal |
| --- | --- | --- |
| 0 | Estado | DE→IPv4 host-order; B=controller, C=Wi-Fi |
| 1 | Scan Wi-Fi | A=count |
| 2 | SSID escaneado | C=index, DE→buffer de al menos 64 |
| 3 | Conectar AP | HL=SSID, DE=password |
| 4 | Desconectar | — |
| 5 | DNS | HL=hostname, DE→IPv4 host-order |
| 6 | Engine | HL=input `N:path`, DE=output RAM XFS, BC=operación |
| 7 | Info | HL→128 bytes; A=status |

8 o superior devuelve carry. No hay operación de hora.

### Estado e info

`spxn_status()` usa op 0 para preflight sin UART ni reconfiguración de radio.
Entrega estado de controlador, Wi-Fi e IP host-order.

`spxinfo_read()` usa op 7. Entrega status y un texto opaco de 128 bytes, siempre
terminado en NUL por el wrapper. Sirve para diagnóstico; no se parsea para
decidir capacidades o versión.

### Engine

`spxengine_call(input, output, operation)` usa op 6:

- input obligatorio con prefijo `N:path`;
- output sin prefijo, siempre temporal en RAM XFS;
- operation estilo argv, por ejemplo `jsonpath $.answer`;
- capacidades, incluido NUL: 128, 128 y 256 bytes;
- el ROM copia las strings al mailbox antes de ejecutar.

Errores traducidos: `SPXENGINE_EENGINE=-30`, `EIO=-31`, `EJSON=-32`,
`EJSONPATH=-33`, `ENONSCALAR=-34`, `EARGV=-35` y `EREMOTE=-36`. El error raw
sigue disponible en `spxn_rom_error()`.

El resultado se abre después por XFS en slot 0. Esta ruta evita un parser JSON,
árbol de resultados y buffer de comando residente en el Z80.

## Integración en un proyecto

### Condiciones previas

Un producto es candidato cuando:

- tiene build Classic 48K y cabe sin bancos;
- su imagen, stack útil y buffers dejan libres las ventanas del cartucho;
- red y archivos ya pasan por seams únicas;
- tolera short sends y entrada fragmentada;
- distingue assets de solo lectura de estado escribible;
- no necesita NMI propio ni llamadas de red/VFS desde ISR;
- usa plaintext o TLS explícito en 443;
- acepta la plataforma mínima de firmware;
- mantiene reglas, UI, sesión y protocolo fuera del cambio.

### Frontera autorizada

El código reusable permanece en este repositorio. Un árbol consumidor solo se
edita tras prueba física del backend y autorización explícita para ese árbol.
Los cambios quedan limitados a:

- variables y targets de build;
- listas de fuentes;
- backend de almacenamiento;
- guards `#ifdef` en la seam.

No se cambian reglas, UI, sesión o protocolo. No se copia `spxn_*` al
consumidor.

### Ejes de build

```make
NET_BACKEND ?= esp_at
FS_BACKEND  ?= esxdos
SPXN_DIR    ?=
```

| Eje | Valores |
| --- | --- |
| `NET_BACKEND` | `esp_at` o `spectranext` |
| `UART_BACKEND` | `divmmc` o `next`; solo con ESP-AT |
| `FS_BACKEND` | `esxdos` o `xfs` |

El Makefile debe rechazar `spectranext+esxdos` y `xfs` sin Spectranext.
`SPXN_DIR` apunta a `driver/` y se normaliza a path absoluto antes de cambiar
el directorio de build.

Cada consumidor usa su propio prefijo para los defines de selección y rechaza
las combinaciones incompatibles en parseo. El backend no prescribe ni hereda
nombres de otro producto.

### Composición mínima de fuentes

| Necesidad | Añadir |
| --- | --- |
| TCP + DNS | `spxn.c spxresolve.c spxn_rom.asm` |
| Completar envíos | `spxn_stream.c` |
| UDP temporal | `spxudp.c` |
| SNTP | `spxudp.c spxtime.c spxresolve.c spxn_rom.asm` |
| VFS nativa | `spxf.c` y puente ROM común |
| Seam compacta `esx_*` | `adapters/xfs_compat.asm` |
| Montar/desmontar | `spxmount.c spxmount_rom.asm` |
| TLS | `spxtls.c` sobre el núcleo TCP |
| Info | `spxinfo.c` |
| Engine | `spxengine.c` más VFS elegida |

Al elegir Spectranext se eliminan `esp_at.c`, ASM UART, preflight AT y
recuperación de baud. No se enlaza `libsocket`: el backend llama al jump table.

### Adaptar la seam de red

Mapeo de la familia de referencia:

| Seam existente | Implementación Spectranext |
| --- | --- |
| start UART | detect + status |
| preflight | `$3EF0` op 0 |
| resolve/connect host | `GETHOSTBYNAME -> CONNECT` |
| listen | `SOCKET -> BIND -> LISTEN` |
| wait peer | `ACCEPT` y guardar fd distinto |
| read payload | `POLLFD -> RECV` al buffer existente |
| send text/ping | `spxn_send_all()` |
| background drain | poll; recv solo con POLLIN |
| sync time | `spxtime_sntp()` antes del socket de sesión |
| abort stream | cerrar y limpiar buffering local |
| MQTT | mismo protocolo sobre TCP 1883 |

Obligaciones que la seam debe absorber:

1. Terminar short sends con presupuesto.
2. Poll antes de recv.
3. Drenar `POLLIN|POLLHUP` antes del cierre.
4. Separar listener y accepted fd.
5. Mantener todos los buffers en `$4000+`.
6. Ejecutar solo en foreground y preservar el contrato IY del producto.
7. Cerrar todos los recursos al salir.
8. No exponer ni reusar fds de una namespace en otra.
9. Rechazar raw 22/443 y usar el wrapper TLS cuando corresponda.

### Migrar almacenamiento

1. Separar assets inmutables de config/saves.
2. Reemplazar wrappers `RST 8` por VFS o por una seam de compatibilidad.
3. Fijar slot antes de cada lookup controlado.
4. Usar slot 0 + commit para estado durable.
5. Dar 256 bytes a `READDIR` y formatear nombres, no dirents esxDOS.
6. Presupuestar cuatro handles totales.
7. En error de primer create, limpiar solo el temporal nuevo.
8. En salida limpia, cerrar archivos, directorios y sockets.

El adaptador compacto de referencia posee un solo archivo o directorio vivo.
Publica `fd+1` porque cero significa fallo para el legado, pero usa un
`active_fd` privado. Rechaza fd ROM `$FF` para evitar wrap a cero. Su seek usa
`LSEEK` real y no reabre ni descarta prefijos.

### Aplicaciones con TAP + OVL + DAT

Desarrollo puede leer assets desde slot 3 de red, pero overlays frecuentes
pagan latencia de red. La distribución standalone instala TAP/OVL/DAT en
flash slot 0.

No se debe alternar un handle TNFS con otro XFS: hardware mostró un stall del
cartucho. El instalador usa dos fases estrictas:

1. Descargar y cerrar un paquete completo e íntegro desde red.
2. Escribirlo como temporal XFS.
3. Sin volver a red, seek/read/expand/verificar cada entrada localmente.
4. Cerrar y commitear cada final nuevo.
5. Borrar el temporal en éxito o fallo.

Las entradas ZX0 independientes permiten que un conjunto mayor que la RAM de
staging se expanda una por una.

### Verificación del consumidor

Antes de integrar el segundo árbol, el primero debe:

- pasar sus builds y mapas de ABI;
- conservar sus overlays y protocolo;
- ejecutar una sesión real de dos instancias;
- probar XFS, tiempo si lo usa, conexión y tráfico sostenido;
- hacerlo en hardware físico con los artefactos exactos;
- registrar hashes y versión mínima.

## Operación: desarrollo y entrega

### Seguridad física

- Insertar o retirar el cartucho solo con el Spectrum apagado.
- No conectar USB-C del cartucho con el Spectrum encendido.
- Desarrollo físico por pull Wi-Fi: TNFS primero, HTTP como fallback.
- No borrar módulos ROM desde el menú NMI: una retirada medida borró un sector
  flash completo y módulos adyacentes.

### Entrada única

Python 3.9+ y stdlib. En Unix:

```sh
tools/dev doctor
```

En PowerShell:

```powershell
tools\dev.cmd doctor
```

| Comando | Función |
| --- | --- |
| `doctor` | Descubre OS, CPU, LAN, make, gcc, zcc, TNFS, SDK y FuseX local |
| `bootstrap-tnfs` | Instala `tnfsd` oficial en ruta ignorada |
| `bootstrap-fusex` | Descarga, verifica y extrae FuseX fijado en ruta ignorada |
| `build` | Tests host + proof TAP con IP del collector |
| `installer MANIFEST OUTPUT` | Compila instalador y recurso publicable |
| `deploy PATH` | Copia atómicamente como TAP servido, índice y RAMFS FuseX |
| `tnfs` | Sirve `serve/` RW por UDP 16384 |
| `probe` | Mount/list/write/verify/delete/unmount local contra TNFS |
| `http` | Sirve `serve/` RO por TCP 8000 |
| `proof` | Collector normal TCP 2000 |
| `fusex` | Lanza FuseX local en Launcher/menu, 48K, GDB 1337 y 100% |
| `fusex-test TAP` | Ejecuta TAP sin UI y decide por stdout del cartucho |

Overrides locales: `SPXN_LAN_IP`, `TNFSD`, `FUSEX_EXE` y `FUSEX_RAMFS`.
No se guardan IP ni paths de una máquina en código o docs.

### Ciclo hardware normal

```powershell
tools\dev.cmd doctor
tools\dev.cmd build
tools\dev.cmd deploy driver/build/proof.tap
tools\dev.cmd bootstrap-tnfs
tools\dev.cmd tnfs
```

`bootstrap-tnfs` solo hace falta si `doctor` no encuentra un daemon. En otra
terminal se lanza el collector exacto:

```powershell
tools\dev.cmd proof
```

TCP 2000 debe alcanzar el host. TCP 2001 debe alcanzar un puerto cerrado y
recibir RST; si el firewall descarta el SYN, el `CONNECT` bloqueante puede
quedar esperando. Después, en el Spectrum:

```text
%mount 3, "tnfs://<ip>/"
%fs 3
%tapein "app.tap"
LOAD ""
```

`deploy` valida el nombre, reemplaza atómicamente, regenera `index.txt`,
imprime SHA-256 y copia a RAMFS FuseX si existe.

TNFS no funciona en FuseX. HTTP es solo lectura:

```text
%mount 3, "http://<ip>:8000/"
%fs 3
%cat
```

`%fs` selecciona; no monta.

### FuseX

FuseX emula sockets, DNS, TLS 443, XFS, HTTP(S), stdout y GDB. No emula Wi-Fi
real ni TNFS. Su DNS del controlador no llena la reverse cache SNI, por lo que
un TLS dependiente de SNI puede fallar allí y pasar en cartucho.

En Windows x64, `bootstrap-fusex` instala la release oficial
`1.8.0-fusex-0.7` bajo `tools/fusex/`, con SHA-256 fijado. No ejecuta el
instalador global. El launcher usa un `USERPROFILE` privado, regenera la ROM
mutable desde la ROM pristine y neutraliza en esa copia el salto del Launcher
al Resource Index. Valida `xfs://ram/` y autoboot
desactivado: empieza en Launcher/menu, nunca en Resource Index por estado
heredado. Classic 48K y velocidad **100%**, no 1000%.

`fusex-test` instala automáticamente la distribución local si falta, crea un
perfil temporal y carga el TAP mediante un `boot.zx` XFS efímero después del
arranque del cartucho, sin depender del autoload inicial que consume FuseX.
Captura stdout del puerto `$043B` y comprueba
textos esperados/rechazados. No usa automatización externa de UI ni persiste
configuración. El consumidor declara sólo TAP y veredicto; la instalación y
operación de FuseX pertenecen a SpectraNext. La interacción visual manual no
sustituye gates ni hardware.

### Trampas BASIC

| Objetivo | Comando |
| --- | --- |
| TAP | `%tapein "file.tap"` y `LOAD ""` |
| Binario | `%aload "file.bin" CODE address` |
| BASIC `.zx` | `%load "file.zx"` |
| Stream texto | `%open #4,"file","r"`, no `%fopen` |
| Browser | Seleccionar slot 0 antes de `%browser` |

Una rutina llamada con `USR` devuelve el valor a BASIC en **BC**, no HL.

## Gates y pruebas

### Gates deterministas

En `driver/`:

| Target | Cubre |
| --- | --- |
| `make` / `make check` | Tests host, adapter-check, z80-check e instalador |
| `make test` | Estado, rollback, poll, short sends, UDP/SNTP, VFS y extras |
| `make adapter-check` | Ensamblado/link y mapa del adaptador compacto |
| `make z80-check` | ABI real z88dk de superficie completa y composición time-only |
| `make proof` | TAP normal con collector explícito |
| `make mount-proof` | MOUNT/HTTPS/XFS/restore |
| `make info-proof` | Op 7 |
| `make tls-proof` | DNS/SNI/TLS/HTTP |
| `make engine-proof` | Engine JSONPath |
| `make vfs-proof` | RMDIR |
| `make seek-proof` | LSEEK + siguiente READ |
| `make rename-proof` | RENAME en firmware mínimo |
| `make commit-proof` | Persistencia tras power cycle |
| `make accept-proof` | Artefacto cerrado de retorno ACCEPT |
| `make accept-data-proof` | Artefacto cerrado Q→R |

Los tests host usan `driver/tests/fake_rom.c` para fijar registros, estados,
errores y rollback sin depender del hardware.

### Pruebas que no se repiten

`accept-proof.tap` y `accept-data-proof.tap` resolvieron preguntas cerradas.
Pueden reconstruirse para auditoría estática, pero no deben volver a ejecutarse
en cartucho ni generar variantes de timing. La ruta de producción ya usa
`ACCEPT` y el fd retornado.

La prueba normal termina tras guardar snapshots PRE/LIVE. No llama ACCEPT ni
VFS; esas superficies tienen pruebas separadas e historial registrado.

### Autoridad de resultados

1. Tests host: lógica, marshalling y rollback.
2. Link/gates Z80: ABI y artefacto real.
3. FuseX: integración ROM emulada donde aplica.
4. Cartucho físico: binding final de firmware/hardware.

Un PASS de FuseX no reemplaza hardware para Wi-Fi, TNFS, TLS SNI ni defectos de
firmware.

## Empaquetado e instalación

### Recurso HTTPS

`tools/package_resource.py MANIFEST OUTPUT` crea un directorio nuevo/vacío con:

- `boot.zx` remoto reservado;
- payload exacto;
- `index.txt` compatible con el filesystem HTTP;
- `package.json` con resource, versión, firmware mínimo, tamaños y SHA-256.

Rechaza nombres no representables, slash/backslash/equals, duplicados y
colisiones con nombres reservados. Se publica el directorio byte-for-byte,
se verifican `boot.zx`, `index.txt` y `package.json` en un browser y se envía
el root HTTPS al formulario oficial
`https://spectranext.net/submit-resource.html`.

### Namespaces de distribución

| Namespace | Lugar | Contenido |
| --- | --- | --- |
| Recurso publicado | HTTPS slot 2, RO | `boot.zx` remoto, paquete, índice |
| Programa instalado | XFS flash slot 0 | Loader con nombre de producto + assets |
| Estado mutable | XFS flash slot 0 | `/CFG/APP.CFG` y saves propios |

El `boot.zx` remoto nunca se copia a slot 0. Allí ese nombre pertenece al
autoboot global del propietario. El loader local tiene nombre de producto y
su propio `LINE` de autostart.

### Instalador genérico

`tools/dev installer MANIFEST OUTPUT --preview ...` recibe stem, versión,
firmware mínimo, pantalla, barra de progreso, TAP de lanzamiento y archivos
inmutables. Emite:

- `boot.zx` remoto;
- launcher local con nombre de producto;
- paquete `SPXI v1`;
- pantalla `.SCR`;
- `package.json` e `index.txt`.

La pantalla es un `.scr` nativo de 6912 bytes o un PNG exactamente 256x192,
no interlaced y de 8 bits RGB, RGBA, grayscale o indexed. La conversión
determinista usa solo stdlib, cuantiza por celdas Spectrum de 8x8, no activa
FLASH y nunca redimensiona silenciosamente. La preview se revisa porque la
pérdida de color dentro de una celda de atributos es inherente.

El formato `SPXI v1` usa header de 12 bytes, 1..15 records fijos de 32 bytes y
streams ZX0 independientes con CRC-16/CCITT. El host decodifica y verifica cada
stream antes de emitir. El runtime valida paquete y tabla antes de la primera
mutación XFS.

Los nombres instalados son ASCII planos de hasta 15 bytes. El manifest no puede
instalar `boot.zx`, paths, `/CFG`, duplicados, entradas de 16 bits demasiado
grandes ni paquetes que excedan `min(44.032, 44.800 - S)` bytes, donde `S` es
el tamaño ZX0 de la pantalla de carga.
(`$AC00`: 37.888 bytes primarios y hasta 6.144 bytes de bitmap compartido). En
el caso dividido, ese spill y el backup ZX0 deben caber juntos en los 6.912
bytes de pantalla `$4000..$5AFF`; el generador lo valida antes de ensamblar.

Actualizaciones reemplazan solo loader/assets inmutables y preservan
`/CFG/APP.CFG`. Un config inválido, truncado o de versión desconocida vuelve a
defaults; nunca deja estado parcialmente decodificado.

USB WebUSB o `spx put/commit` sigue siendo una alternativa de usuario final con
el Spectrum apagado al conectar. No forma parte del ciclo de desarrollo físico.

## Evidencia y estado de validación

La evidencia completa y cronológica está en [status.md](status.md). Hitos:

| Fecha | Evidencia cerrada |
| --- | --- |
| 2026-08-18 | TCP saliente, rollback, listen, POLLCON y registro LISTEN→ESTABLISHED |
| 2026-08-18 | ACCEPT devuelve fd distinto; POLLIN/RECV Q/SEND R sobre él |
| 2026-08-18 | TNFS bidireccional y VFS básico |
| 2026-08-19 | ABI UDP, engine y causa del coste de overlays; LSEEK nativo |
| 2026-08-20 | RMDIR, LSEEK, RENAME, MOUNT, info, TLS y engine |
| 2026-08-21 | Commit de directorio/hijo y persistencia tras power cycle |
| 2026-08-23 | Prueba integral final y corrección CTRLREG/FuseX/launcher |
| 2026-08-25 | Creación bajo padre flash, scan positivo, guardado y power-cycle de configuración sampleboard 1.0.19 |

Prueba final física:

- TAP: 12.016 bytes.
- SHA-256:
  `ACCEC05CCC9C1C67903972F4F6867DF24C01325E00B80CDDBABAD58EE8314B7A`.
- Collector: 11 PASS, 0 FAIL.
- Pantalla legible desde `INFO ctrlreg probe 0080 detect 1` hasta `DONE`.
- Listener S1: `SR=$14` → `SR=$17` con `IR.CON`.
- Gates finales: 68 tests Python/C, uno skipped; dos links Z80; 15 tests del
  instalador; gates de TAP normal, ACCEPT y accepted-data.

El firmware `0.9-0881254b` tenía una fuga confirmada y provocaba
`SYSTEM FAILURE` tras juego sostenido. `0.9-6fc153a3` corrige esa regresión y
el vector público RENAME. Stable 0.8 queda como evidencia histórica, no como
target soportado.

## Límites, no objetivos y preguntas abiertas

### Límites deliberados

- Un TCP conectado propiedad del driver; listeners se gestionan aparte.
- Foreground, no reentrante, sin ISR/NMI.
- 48K; host banking `$7FFD` no verificado.
- TLS cliente solo puerto 443.
- Puerto 22 no es raw TCP.
- UDP máximo 2047; API de bytes signed máximo 32767.
- Cuatro handles VFS totales.
- HTTP(S) mounts solo lectura.
- `STAT` de producción desactivado por output variable sin bound.
- No UART, AT, W5100 raw, SD, esxDOS, NextRegs ni `.nex`.

### Preguntas todavía abiertas

| Pregunta | Qué bloquea |
| --- | --- |
| ABI `VPOLL` | File polling asíncrono |
| Bound real y `mtime` de `STAT` | Stat público/reloj sin socket |
| Throughput/latencia/max práctico SEND/RECV | Presupuesto fino de game loop |
| Banking host `$7FFD` tras init | Productos mayores de 48K |
| Estado restaurado por Magic/NMI | Reanudación garantizada |
| Número exacto de sockets concurrentes | Dos sesiones simultáneas |
| `FREEMOUNTPOINT` y `RESALLOC` | Uso de esas llamadas |

No se abren ramas de diagnóstico sobre estas preguntas hasta que una capacidad
de producto concreta dependa de una. La observación decisiva debe definirse
antes del experimento.

## Diagnóstico rápido

| Síntoma | Comprobación decisiva |
| --- | --- |
| Detect funciona pero texto/pantalla se corrompe | Verificar secuencia CTRLREG corregida; no restaurar en match |
| `recv` cuelga | Confirmar último `poll` con POLLIN y grant no consumido |
| Datos perdidos al cerrar | Si había POLLIN|POLLHUP, drenar antes |
| Inbound conecta pero no hay datos | Usar fd devuelto por ACCEPT, no listener |
| Envío incompleto | Tratar retorno corto; usar `spxn_send_all` |
| CONNECT 443 falla | Resolver hostname justo antes; no IP raw; probar hardware |
| CONNECT 22/443 da EPORT | Comportamiento esperado del raw backend |
| Archivo se pierde al apagar | Era nuevo y faltó commit |
| Segundo commit da I/O Error | Path ya flash-backed; sobrescribir sin commit |
| Crear hijo bajo directorio flash da `$02` | Re-`MKDIR` del padre para materializar RAM antes de `OPEN O_CREAT` |
| Save aparece en host TNFS | Slot 3 seguía seleccionado; fijar slot 0 |
| Apertura en slot falla `$23` | Slot seleccionado pero no montado |
| Quinto archivo/directorio falla | Límite compartido de cuatro |
| RENAME falla en stable 0.8 | Firmware no soportado; usar mínimo fijado |
| FuseX TLS falla con servidor SNI | Limitación conocida de reverse DNS cache |
| FuseX global/Index contamina una prueba | `bootstrap-fusex`; el runner usa distribución y perfil locales con autoboot off |
| FuseX arranca demasiado rápido | Lanzar con `tools/dev fusex`; fija 100% |
| TNFS no aparece en FuseX | No está emulado; usar cartucho o HTTP |
| Overlay tarda mucho | Usar LSEEK nativo y assets locales en slot 0 |
| `SYSTEM FAILURE` sostenido | Confirmar firmware; build defectuosa conocida 0.9-0881254b |

## Mapa exhaustivo de fuentes

### Canon documental

| Archivo | Autoridad |
| --- | --- |
| [identity.md](identity.md) | Identidad, hardware, host y exclusiones |
| [memory.md](memory.md) | Ventanas, paging, páginas, puertos y banking |
| [sockets.md](sockets.md) | Tabla ROM de sockets, flags, secuencias y byte order |
| [storage.md](storage.md) | Tabla VFS, flags, handles, slots y wrappers |
| [cart.md](cart.md) | Detect, `$3EF0`, TLS/SSH, XFS y stdout |
| [driver.md](driver.md) | Contrato del backend reusable y composición |
| [porting.md](porting.md) | Requisitos, migración, distribución y checklist |
| [toolchain.md](toolchain.md) | Build, TNFS, HTTP, FuseX, hardware y proofs |
| [status.md](status.md) | Ledger de evidencia física y hashes |
| [sources.md](sources.md) | Fuentes vendor/ROM que vinculan los hechos |

### API y código

| Archivo | Contenido |
| --- | --- |
| [spxn.h](../driver/spxn.h) | API TCP, versión, errores y flags |
| [spxn.c](../driver/spxn.c) | Estado, gating, rollback y política de puertos |
| [spxn_rom.asm](../driver/spxn_rom.asm) | Trampolines ROM |
| [spxn_rom.h](../driver/spxn_rom.h) | Direcciones y register block |
| [spxresolve.c](../driver/spxresolve.c) | DNS standalone |
| [spxn_stream.h](../driver/spxn_stream.h) | Send-all acotado |
| [spxudp.h](../driver/spxudp.h) | UDP caller-owned |
| [spxtime.h](../driver/spxtime.h) | SNTP integrado, parser público y hook de espera |
| [spxtls.h](../driver/spxtls.h) | TLS hostname-safe |
| [spxf.h](../driver/spxf.h) | API VFS, open raw de proof y STAT condicional |
| [spxmount.h](../driver/spxmount.h) | Gestión de mounts |
| [spxinfo.h](../driver/spxinfo.h) | Info opaca |
| [spxengine.h](../driver/spxengine.h) | Engine y errores |
| [xfs_compat.asm](../driver/adapters/xfs_compat.asm) | Adaptador compacto `esx_*` |
| [Makefile](../driver/Makefile) | Composición y gates |

Los `.c` correspondientes a cada header contienen la implementación. Los
directorios `driver/proof/` y `driver/*_proof/` contienen artefactos acotados;
`driver/installer/` contiene el runtime SPXI.

### Tests y herramientas

- `driver/tests/test_spxn.c`: estado TCP, rollback, puertos y poll.
- `test_spxn_stream.c`: short/zero sends.
- `test_spxudp.c` y `test_spxtime_udp.c`: registros UDP y composición SNTP.
- `test_spxtime.c`: validación y calendario.
- `test_spxf.c`: VFS, handles, registros, seek y directorios.
- `test_spxmount.c`, `test_spxinfo.c`, `test_spxtls.c` y
  `test_spxengine.c`: superficies opcionales.
- `test_accept_proof.c` y `test_accept_data_proof.c`: harnesses cerrados.
- `z80_surface_check.c` y `z80_time_check.c`: ABI/link real z88dk.
- `check_adapter_artifact.py` y `check_mount_artifact.py`: gates del binario.
- `tools/tests/`: dev loop, collectors, dumps, pantalla, empaquetado e instalador.
- `tools/dev.py` y launchers `tools/dev`/`tools/dev.cmd`: entrada operativa.
- `tools/package_resource.py`: staging determinista.

### Fuentes externas vinculantes

[sources.md](sources.md) enumera:

- documentación oficial Spectranet de assembly y llamadas;
- documentación oficial Spectranext de syscalls, detect, memoria, TLS, XFS,
  SDK, BASIC, mounts y publicación;
- fuente del ROM Spectranet: `spectranet.inc`, `vfsinterface.txt`,
  `fcntl.inc`, `stat.inc` y `save7ffd.asm`.

No se usa como ABI la página BSD-shaped que pone fd en HL. Para assembly manda
la tabla ROM: fd en A y llamada por HLCALL/IXCALL.

## Checklist de cierre

- [ ] `spxn_detect()==1` y firmware mínimo confirmado.
- [ ] Imagen y buffers en `$4000+`; sin banking no probado.
- [ ] Build selecciona juntos red Spectranext y XFS.
- [ ] UART/ESP-AT/esxDOS fuera del target.
- [ ] Short sends, poll-before-recv y drain-before-hangup absorbidos.
- [ ] Listener y conexión aceptada separados.
- [ ] Slots fijados explícitamente; handles tipados y cerrados.
- [ ] Archivos nuevos commiteados una vez; updates sin segundo commit.
- [ ] Tests host, adapter/link e instalador verdes.
- [ ] FuseX usado solo donde es representativo.
- [ ] Artefactos exactos identificados por hash.
- [ ] Sesión del consumidor y prueba final en cartucho físico completadas.
- [ ] Estado, versión mínima y evidencia actualizados antes de release.
