"""Check standalone Wi-Fi composition and report incremental linked footprint."""

import argparse
from pathlib import Path
import re

from check_atomic_artifact import require, section_size, symbol


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--map", required=True)
    parser.add_argument("--baseline-map", required=True)
    args = parser.parse_args()
    current = Path(args.map).read_text(encoding="utf-8", errors="replace")
    baseline = Path(args.baseline_map).read_text(encoding="utf-8", errors="replace")
    names = set(re.findall(r"^(\w+)\s*=", current, re.M))
    required = {"_spxwifi_scan", "_spxwifi_get_ap", "_spxwifi_connect", "_spxwifi_disconnect"}
    require(required <= names, "Wi-Fi public surface is incomplete")
    forbidden = {
        "_spxn_status", "_spxn_connect", "_spxn_listen", "_spxn_send", "_spxn_recv",
        "_spxf_open", "_spxmount_mount", "_spxinfo_read", "_spxinfo_version",
        "_spxengine_call", "_spxtime_sntp",
    }
    require(not forbidden & names, "standalone Wi-Fi pulled unrelated services")
    for name in ("_wifi_check_ap", "_wifi_check_credentials"):
        symbol(current, name)
        symbol(baseline, name)
    code = (section_size(current, "__CODE_head", "__CODE_END_head") -
            section_size(baseline, "__CODE_head", "__CODE_END_head"))
    bss = (section_size(current, "__BSS_head", "__BSS_END_tail") -
           section_size(baseline, "__BSS_head", "__BSS_END_tail"))
    require(code > 0, "Wi-Fi linked CODE delta is not positive")
    require(bss == 0, "Wi-Fi added driver-owned resident BSS")
    print(f"Wi-Fi incremental linked CODE/BSS: {code}/{bss} bytes "
          "(includes calls/runtime; excludes equal caller buffers and ROM bridge)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
