# Spectranext comms backend and its proof TAP.
#
#   make            build/proof.tap
#   make run        emulator diagnostic only: build it and launch FuseX.
#                   The binding ROM proof still runs on hardware
#                   (docs/driver.md).
#
# Classic 48K, z88dk newlib, SDCC with the IY frame pointer, same as the
# trees this backend is meant to plug into (docs/driver.md).

BUILD    := build
TAP      := $(BUILD)/proof.tap

ifeq ($(OS),Windows_NT)
PYTHON   ?= python
NULL     := NUL
else
PYTHON   ?= python3
NULL     := /dev/null
endif

CC       := zcc
TARGET   := +zx
CLIB     := sdcc_iy
ORG      := 32768
COLLECTOR ?= $(shell $(PYTHON) ../tools/dev.py ip)
PROOF_LISTEN_PORT ?= 2000
# Freeze auto-discovery now: the four octet expansions below must not run
# dev.py independently and accidentally observe different/empty values.
COLLECTOR := $(COLLECTOR)
COLLECTOR_PARTS := $(subst ., ,$(COLLECTOR))
COLLECTOR_A := $(word 1,$(COLLECTOR_PARTS))
COLLECTOR_B := $(word 2,$(COLLECTOR_PARTS))
COLLECTOR_C := $(word 3,$(COLLECTOR_PARTS))
COLLECTOR_D := $(word 4,$(COLLECTOR_PARTS))

CFLAGS    = -vn $(TARGET) -clib=$(CLIB) -compiler=sdcc -SO3 --opt-code-size \
            --max-allocs-per-node200000 -pragma-define:CRT_ORG_CODE=$(ORG) \
            -DSPXN_COLLECTOR_A=$(COLLECTOR_A) \
            -DSPXN_COLLECTOR_B=$(COLLECTOR_B) \
            -DSPXN_COLLECTOR_C=$(COLLECTOR_C) \
            -DSPXN_COLLECTOR_D=$(COLLECTOR_D) \
            -DSPXN_LISTEN_PORT=$(PROOF_LISTEN_PORT) -m -I.

SRCS     := spxn.c spxn_error.c spxf.c proof/main.c
ASMS     := spxn_rom.asm console.asm proof/rom_diag.asm

HOSTCC   := gcc
HOSTFLAGS := -std=c99 -Wall -Wextra -Wno-unused-parameter -DSPXN_HOST -g
TEST     := $(BUILD)/test_spxn.exe
TEST_FS  := $(BUILD)/test_spxf.exe

.PHONY: all run test test-tools check-collector clean

all: test $(TAP)

test: $(TEST) $(TEST_FS) test-tools
	@./$(TEST)
	@./$(TEST_FS)

test-tools:
	@$(PYTHON) -m unittest discover -s ../tools/tests

check-collector:
	@$(PYTHON) -c "import ipaddress; ipaddress.IPv4Address('$(COLLECTOR)')" \
		>$(NULL) 2>&1 || \
		{ echo "COLLECTOR must be a valid IPv4 address (got '$(COLLECTOR)')"; exit 2; }

$(TEST): spxn.c spxn_error.c tests/test_spxn.c tests/fake_rom.c spxn.h spxn_rom.h tests/fake_rom.h | $(BUILD)
	$(HOSTCC) $(HOSTFLAGS) spxn.c spxn_error.c tests/test_spxn.c tests/fake_rom.c -o $@

$(TAP): check-collector $(SRCS) $(ASMS) spxn.h spxf.h proof/rom_diag.h | $(BUILD)
	$(CC) $(CFLAGS) $(SRCS) $(ASMS) -o $(BUILD)/proof -create-app
	@$(PYTHON) -c "from pathlib import Path; p=Path('$(TAP)'); print(p, p.stat().st_size, 'bytes')"

$(TEST_FS): spxf.c spxn_error.c tests/test_spxf.c tests/fake_rom.c spxf.h spxn_rom.h tests/fake_rom.h | $(BUILD)
	$(HOSTCC) $(HOSTFLAGS) spxf.c spxn_error.c tests/test_spxf.c tests/fake_rom.c -o $@

$(BUILD):
	$(PYTHON) -c "from pathlib import Path; Path('$(BUILD)').mkdir(parents=True, exist_ok=True)"

run: $(TAP)
	$(PYTHON) ../tools/dev.py fusex --tap $(TAP)

clean:
	$(PYTHON) -c "import shutil; shutil.rmtree('$(BUILD)', ignore_errors=True)"
