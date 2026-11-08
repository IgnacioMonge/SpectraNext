# Wi-Fi management

`driver/spxwifi.h` / `spxwifi.c` add an optional, stateless API in driver
version **0.11.0**. Link those files with `spxn_rom.asm`; no SDK library,
TCP state machine, VFS, firmware-version query, background worker or credential
store is required. All calls are foreground-only, non-reentrant, and preserve
the existing bridge's IX/IY, paging and caller interrupt contract.

## API

| Function | Result and ownership |
| --- | --- |
| `spxwifi_scan()` | Number of APs, 0..255, or negative `SPXN_*`. Zero APs and one AP are valid successes. Firmware owns the list until the next scan. |
| `spxwifi_get_ap(index, out)` | Reads the latest scan entry into a caller-owned 71-byte `struct spxwifi_ap`: SSID[64], BSSID[6], signed RSSI in dBm. Clears the object before calling ROM and on errors; forces SSID termination. |
| `spxwifi_connect(credentials)` | Submits a join request from a caller-owned 134-byte `struct spxwifi_credentials`: SSID[64], password[64], BSSID[6]. Success means request acceptance, not association or DHCP success. |
| `spxwifi_disconnect()` | Submits a disconnect request. Close your sockets first; the Wi-Fi module does not own socket state or reconnect policy. |

Invalid required pointers, empty SSID, or a missing NUL inside either credential
text field return `SPXN_EINVAL` without a ROM call. Empty passwords support
open APs. Detection other than Spectranext returns `SPXN_ENOTSUP`; carry from
ROM returns `SPXN_EROM`, with its byte retained by `spxn_rom_error()`.
The AP index is checked by firmware; the driver keeps no cached scan count.

Both credential text fields must be readable for **all 64 bytes**, because
old and current ROMs use fixed-length copies even after NUL. The struct makes
that storage explicit. Zero-initialize it, then fill bounded strings; do not
cast short string literals to a credential object. It supports at most 63
bytes plus NUL per field. Buffers and the full structs must stay in Spectrum
RAM (`$4000+`) throughout the call.

```c
#include <string.h>
#include "spxwifi.h"

/* This example's AP selection/password belong to the product UI. */
struct spxwifi_ap selected;
struct spxwifi_credentials join = {0};

/* After a successful scan and an explicit user selection: */
if (spxwifi_get_ap(selected_index, &selected) == SPXN_OK) {
    memcpy(join.ssid, selected.ssid, sizeof join.ssid);
    memcpy(join.bssid, selected.bssid, sizeof join.bssid);
    /* Fill join.password with a bounded, NUL-terminated value from the UI. */
    result = spxwifi_connect(&join);
}
```

All-zero BSSID requests no preference. A nonzero BSSID is forwarded through
BC as an AP hint on supporting firmware; it is not a strict pinning guarantee.
Do not send passwords to logs. The module makes no persistent copy; the
consumer owns clearing its object and firmware owns any credential persistence.

## Compatibility

No version probe or version-string parsing is needed. Legacy operation 2
writes just the first 64 bytes of the result; preclearing all 71 bytes makes
the absent BSSID/RSSI deterministic zeros. Current operation 2 writes all 71.
Zero RSSI and an all-zero BSSID indicate unavailable metadata, including FuseX
stubs; do not interpret zero as a real signal-strength measurement.

Legacy operation 3 ignores BC and joins by SSID/password. Current ROM copies
the optional BSSID from BC; passing zero explicitly clears that preference.
There is no retry that silently changes authentication after a ROM failure.
The platform minimum remains `0.9-6fc153a3`. The 0.8 ROM is only a historical
compatibility control, not a supported production target.

For connection completion, query `spxn_status()` from a consumer already using
TCP. `wifi` uses `SPXWIFI_STATE_DISCONNECTED`, `_CONNECTING`, `_ASSOCIATED`, and
`_IP_OBTAINED`; require the last state and a nonzero IPv4 before opening sockets.
The application owns timeout/UI policy. ROM calls themselves can block with
interrupts masked; an outer poll budget cannot interrupt a stuck ROM call.
Never call the module from ISR/NMI.

Firmware `1.4-32d4e8c5` retries once before it reports a lost or failed
association ([listing evidence](firmware-image.md#wi-fi-reporting), not yet
observed on hardware). `wifi` can still read `_IP_OBTAINED` with the old IPv4
while the link is down, and a failing join stays at `_CONNECTING` through a
second attempt. Treat a failing socket call as the loss signal, and size join
timeouts for two attempts. `spxwifi_disconnect()` is not retried.

## Deterministic checks and hardware artifacts

From `driver/`:

```text
make wifi-check
make wifi-proof
```

`wifi-check` runs the API host suite, scan-proof verdict tests, join-proof
verdict tests, and a standalone `sdcc_iy` link/footprint gate. The gate compares
against the same caller-owned objects and ROM bridge without Wi-Fi calls,
rejects unrelated TCP/VFS/version services and requires zero added resident BSS.
The full `make test` and `z80-check` aggregates include these checks too.

`build/wifi-proof.tap` only scans and reads AP results. It checks canaries around
the 71-byte result and mirrors output to the screen and cart console. It never
joins or disconnects. An emulator run is:

```text
tools/dev fusex-test driver/build/wifi-proof.tap --expect "PASS WIFI SCAN" --reject "FAIL WIFI"
```

Run that command from the repository root. `--exe` selects an older FuseX.
FuseX Wi-Fi is simulated; its PASS validates the real ROM/bridge/C ABI and
legacy result handling, not radio scanning, RSSI, authentication or DHCP.
The reviewed FuseX controller sets join status to associated (2) and never
advances it to IP-obtained (3). The strict join proof therefore reports
`FAIL WIFI` / `WAIT IP` there; that is an emulator limitation, not a positive
join acceptance. Host verdict tests provide a scripted positive DHCP case.

For an **owned test AP** on a cartridge, copy
`wifi_proof/config.example.h` to ignored `build/wifi_proof_config.h`, set its
SSID/password and optional BSSID, then run `make wifi-join-proof`.
Only this explicit target builds `build/wifi-join-proof.tap`. That TAP first
disconnects, submits the join, waits for operational/IP-obtained with nonzero
IPv4, disconnects again, and checks the final disconnected state. Waits are
limited to 750 frame polls (about 15 seconds on 50 Hz), excluding ROM latency;
its build gate requires startup interrupts for the frame counter.

The join TAP **contains the configured credentials and changes the cartridge's
Wi-Fi connection**. Keep it private, use a test AP, and do not include it in a
published resource. No physical join test is performed by building it.
The default scan TAP has no credential object.

Physical acceptance checklist for each supported firmware under test:

1. Record exact firmware/board, artifact hash, initial Wi-Fi state and AP setup.
2. Scan zero/one/multiple APs; compare SSID, BSSID and signed RSSI with the owned
   AP. On legacy firmware, expect zero metadata; preserve both canaries.
3. Join the owned AP with BSSID absent, then with its BSSID supplied. For legacy
   firmware, verify SSID-based success without claiming AP pinning.
4. Require association **and DHCP/IP**, then verify disconnect. Repeat to expose
   stale metadata/preferences. Do not infer success from request acceptance.
5. Try an invalid password and an unavailable AP: require failure/timeout and
   cleanup, never `PASS WIFI JOIN/DISCONNECT`. Restore the test credentials.
6. Observe the actual ROM call latency and input pause on the cartridge. Keep
   that measurement distinct from the bounded post-call polling budget.

Acceptance, exact sizes and hashes belong in [status.md](status.md). There is
no new physical acceptance yet. The SDK and ROM provenance is recorded in
[sources.md](sources.md) and [the 1.1 review](firmware-1.1.md).
