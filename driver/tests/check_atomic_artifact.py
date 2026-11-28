#!/usr/bin/env python3
"""Check that the atomic helper is the only public SPXF symbol linked."""

import argparse
from pathlib import Path
import re


MAX_CODE_DELTA = 806  # readback, guarded unshadow and prefix-aware XFS path bound


def symbol(text, name):
    match = re.search(
        r"^%s\s*=\s*\$([0-9A-Fa-f]+)" % re.escape(name), text, re.M
    )
    if not match:
        raise SystemExit("[ERR] atomic symbol %s missing" % name)
    return int(match.group(1), 16)


def public_spxf_symbols(text):
    return set(re.findall(
        r"^(_spxf_[A-Za-z0-9_]+)\s*=\s*\$[0-9A-Fa-f]+\s*;.*\bpublic\b",
        text,
        re.M,
    ))


def section_size(text, first, last):
    start = symbol(text, first)
    end = symbol(text, last)
    if end < start:
        raise SystemExit("[ERR] %s section bounds reversed" % first)
    return end - start


def require(condition, message):
    if not condition:
        raise SystemExit("[ERR] " + message)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--atomic-map", required=True)
    parser.add_argument("--baseline-map", required=True)
    args = parser.parse_args()

    atomic = Path(args.atomic_map).read_text(encoding="utf-8", errors="replace")
    baseline = Path(args.baseline_map).read_text(
        encoding="utf-8", errors="replace"
    )

    require("_spxf_replace_atomic" in public_spxf_symbols(atomic),
            "_spxf_replace_atomic missing")
    require(public_spxf_symbols(atomic) == {"_spxf_replace_atomic"},
            "unrelated public _spxf_* symbol linked")
    require(not public_spxf_symbols(baseline),
            "baseline unexpectedly links a public _spxf_* symbol")

    atomic_code = section_size(atomic, "__CODE_head", "__CODE_END_head")
    baseline_code = section_size(baseline, "__CODE_head", "__CODE_END_head")
    atomic_bss = section_size(atomic, "__BSS_head", "__BSS_END_tail")
    baseline_bss = section_size(baseline, "__BSS_head", "__BSS_END_tail")
    code_delta = atomic_code - baseline_code
    bss_delta = atomic_bss - baseline_bss

    print("incremental helper CODE/BSS = atomic minus baseline: %d/%d bytes" %
          (code_delta, bss_delta))
    require(code_delta >= 0, "incremental helper CODE is negative")
    require(bss_delta >= 0, "incremental helper BSS is negative")
    require(bss_delta == 0, "incremental helper BSS is nonzero")
    require(code_delta <= MAX_CODE_DELTA,
            "incremental helper CODE exceeds accepted backend baseline")
    for helper in ("___sdcc_enter_ix", "____sdcc_4_push_hlix"):
        require(helper not in atomic or helper in baseline,
                "atomic helper pulled compiler runtime symbol " + helper)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
