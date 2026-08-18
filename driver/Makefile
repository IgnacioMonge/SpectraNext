# Spectranext comms backend and its proof TAP.
#
#   make            build/proof.tap
#   make run        build it, run it in FuseX, print what the cart's
#                   console said (see tools/fusex_run.ps1)
#
# Classic 48K, z88dk newlib, SDCC with the IY frame pointer, same as the
# trees this backend is meant to plug into (docs/driver.md).

BUILD    := build
TAP      := $(BUILD)/proof.tap

CC       := zcc
TARGET   := +zx
CLIB     := sdcc_iy
ORG      := 32768

CFLAGS   := -vn $(TARGET) -clib=$(CLIB) -compiler=sdcc -SO3 --opt-code-size \
            --max-allocs-per-node200000 -pragma-define:CRT_ORG_CODE=$(ORG) \
            -m -I.

SRCS     := spxn.c spxf.c proof/main.c
ASMS     := spxn_rom.asm console.asm

HOSTCC   := gcc
HOSTFLAGS := -std=c99 -Wall -Wextra -Wno-unused-parameter -DSPXN_HOST -g
TEST     := $(BUILD)/test_spxn.exe
TEST_FS  := $(BUILD)/test_spxf.exe

.PHONY: all run test clean

all: test $(TAP)

test: $(TEST) $(TEST_FS)
	@./$(TEST)
	@./$(TEST_FS)

$(TEST): spxn.c tests/test_spxn.c tests/fake_rom.c spxn.h spxn_rom.h tests/fake_rom.h | $(BUILD)
	$(HOSTCC) $(HOSTFLAGS) spxn.c tests/test_spxn.c tests/fake_rom.c -o $@

$(TAP): $(SRCS) $(ASMS) spxn.h spxf.h | $(BUILD)
	$(CC) $(CFLAGS) $(SRCS) $(ASMS) -o $(BUILD)/proof -create-app
	@ls -l $(TAP)

$(TEST_FS): spxf.c tests/test_spxf.c tests/fake_rom.c spxf.h spxn_rom.h tests/fake_rom.h | $(BUILD)
	$(HOSTCC) $(HOSTFLAGS) spxf.c tests/test_spxf.c tests/fake_rom.c -o $@

$(BUILD):
	mkdir -p $(BUILD)

run: $(TAP)
	powershell -NoProfile -File ../tools/fusex_run.ps1 -Tap $(TAP)

clean:
	rm -rf $(BUILD)
