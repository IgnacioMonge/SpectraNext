# Spectranext comms backend and its proof TAP.
#
#   make            deterministic host and target gates
#   make examples   build the example TAPs in ../examples/build/
#   make proof      gates plus build/proof.tap
#   make mount-proof gates plus the live mount proof TAP
#   make info-proof gates plus the controller-info proof TAP
#   make wifi-proof standalone Wi-Fi gates plus a read-only scan TAP
#   make wifi-join-proof opt-in join/disconnect TAP with build/wifi_proof_config.h
#   make tls-proof  gates plus the live HTTPS/TLS proof TAP
#   make engine-proof gates plus the controller JSONPath proof TAP
#   make vfs-proof  gates plus the RMDIR proof TAP
#   make seek-proof gates plus the LSEEK contract proof TAP
#   make rename-proof gates plus the firmware-sensitive RENAME proof TAP
#   make commit-proof gates plus the two-run XFS directory commit proof TAP
#   make persistence-proof standalone gates plus the three-boot XFS Q15 TAP
#   make mount-persistence-proof  two-boot MOUNTS readback TAP
#   make backend-proof engine-async-proof engine-async-latency-proof mount-slot-proof open-long-proof   FuseX regression TAPs
#   make installer-persistence-proof  build the two-resource hardware proof
#   make run        emulator diagnostic only: build it and launch FuseX.
#                   The binding ROM proof still runs on hardware
#                   (docs/driver.md).
#
# Classic 48K, z88dk newlib, sdcc_iy ABI (IX frame pointer, IY reserved),
# same as the trees this backend plugs into (docs/driver.md).

BUILD    := build
TAP      := $(BUILD)/proof.tap
ACCEPT_TAP := $(BUILD)/accept-proof.tap
ACCEPT_DATA_TAP := $(BUILD)/accept-data-proof.tap
MOUNT_TAP := $(BUILD)/mount-proof.tap
INFO_TAP := $(BUILD)/info-proof.tap
WIFI_TAP := $(BUILD)/wifi-proof.tap
WIFI_JOIN_TAP := $(BUILD)/wifi-join-proof.tap
RAW_TAP := $(BUILD)/raw-proof.tap
TLS_TAP := $(BUILD)/tls-proof.tap
ENGINE_TAP := $(BUILD)/engine-proof.tap
VFS_TAP := $(BUILD)/vfs-proof.tap
SEEK_TAP := $(BUILD)/seek-proof.tap
RENAME_TAP := $(BUILD)/rename-proof.tap
ATOMIC_REPLACE_TAP := $(BUILD)/atomic-replace-proof.tap
COMMIT_TAP := $(BUILD)/commit-proof.tap
PERSISTENCE_TAP := $(BUILD)/persistence-proof.tap
MOUNT_PERSISTENCE_TAP := $(BUILD)/mount-persistence-proof.tap
XFS_ADAPTER_TAP := $(BUILD)/xfs-adapter-proof.tap
ADAPTER_CHECK := $(BUILD)/adapter_check
Z80_CHECK_BASE := $(BUILD)/z80-surface-check
Z80_CHECK := $(Z80_CHECK_BASE)_CODE.bin
Z80_TIME_CHECK_BASE := $(BUILD)/z80-time-check
Z80_TIME_CHECK := $(Z80_TIME_CHECK_BASE)_CODE.bin
Z80_WIFI_CHECK_BASE := $(BUILD)/z80-wifi-check
Z80_WIFI_CHECK := $(Z80_WIFI_CHECK_BASE)_CODE.bin
Z80_ATOMIC_CHECK_BASE := $(BUILD)/z80-atomic-check
Z80_ATOMIC_CHECK := $(Z80_ATOMIC_CHECK_BASE)_CODE.bin
Z80_ATOMIC_BASELINE_BASE := $(BUILD)/z80-atomic-baseline
Z80_ATOMIC_BASELINE := $(Z80_ATOMIC_BASELINE_BASE)_CODE.bin
INSTALLER_PERSISTENCE_INDEX := $(BUILD)/installer-persistence-proof/update/index.txt

ifeq ($(OS),Windows_NT)
PYTHON   ?= python
else
PYTHON   ?= python3
endif

CC       := zcc
TARGET   := +zx
CLIB     := sdcc_iy
ORG      := 32768
COLLECTOR ?= $(shell $(PYTHON) ../tools/dev.py ip)
PROOF_LISTEN_PORT ?= 2000
PROOF_NET_HEADER := $(BUILD)/proof_net.h
PROOF_HTTP_IP ?= 127.0.0.1
PROOF_HTTP_HEADER := $(BUILD)/proof_http.h

# Network proof targets generate this header lazily. That validates and freezes
# one collector value without making offline `make check` discover an address.

CFLAGS    = -vn $(TARGET) -clib=$(CLIB) -compiler=sdcc -SO3 --opt-code-size \
            --max-allocs-per-node200000 -pragma-define:CRT_ORG_CODE=$(ORG) \
            -m -I.
PROOF_NET_CFLAGS = -I$(BUILD)
PROOF_CFLAGS = $(CFLAGS) $(PROOF_NET_CFLAGS)
XFS_ADAPTER_DEFS = -DSPXN_XFS_STATE_BASE=0x5B30 \
                   -DSPXN_XFS_DIR_SCRATCH=0x662B \
                   -DSPXN_XFS_SCRATCH_PRESERVE_SIZE=0
XFS_ADAPTER_CFLAGS = $(addprefix -Ca,$(XFS_ADAPTER_DEFS))
# Every optional size gate on: the smallest supported adapter surface.
XFS_ADAPTER_MIN_DEFS = -DSPXN_XFS_NO_REPLACE -DSPXN_XFS_NO_DIR \
                       -DSPXN_XFS_NO_CREATE -DSPXN_XFS_NO_UPDATE \
                       -DSPXN_XFS_NO_COMMIT
ACCEPT_CFLAGS = $(PROOF_CFLAGS) -DSPXN_ACCEPT_PROOF
ACCEPT_DATA_CFLAGS = $(CFLAGS) $(PROOF_NET_CFLAGS) -DSPXN_ACCEPT_DATA_PROOF

SRCS     := spxn.c spxresolve.c spxn_stream.c spxf.c proof/main.c
ASMS     := spxn_rom.asm console.asm proof/rom_diag.asm
ACCEPT_SRCS := spxn.c spxresolve.c spxf.c accept_proof/accept_logic.c accept_proof/main.c
ACCEPT_ASMS := spxn_rom.asm proof/rom_diag.asm accept_proof/accept_probe.asm
ACCEPT_DATA_SRCS := spxn.c spxresolve.c spxf.c accept_data_proof/main.c
ACCEPT_DATA_ASMS := spxn_rom.asm accept_data_proof/border.asm

HOSTCC   := gcc
HOSTFLAGS := -std=c99 -Wall -Wextra -Wno-unused-parameter -DSPXN_HOST -g
TEST     := $(BUILD)/test_spxn.exe
TEST_FS  := $(BUILD)/test_spxf.exe
TEST_FS_LONG := $(BUILD)/test_spxf_long.exe
TEST_MOUNT := $(BUILD)/test_spxmount.exe
TEST_INFO := $(BUILD)/test_spxinfo.exe
TEST_INFO_STRING := $(BUILD)/test_spxinfo_string.exe
TEST_MATCH := $(BUILD)/test_spxmatch.exe
TEST_INFO_PROOF := $(BUILD)/test_info_proof.exe
TEST_WIFI := $(BUILD)/test_spxwifi.exe
TEST_WIFI_PROOF := $(BUILD)/test_wifi_proof.exe
TEST_WIFI_JOIN := $(BUILD)/test_wifi_join_proof.exe
TEST_PERSISTENCE := $(BUILD)/test_persistence_proof.exe
TEST_TLS := $(BUILD)/test_spxtls.exe
TEST_ENGINE := $(BUILD)/test_spxengine.exe
TEST_LOAD := $(BUILD)/test_spxload.exe
TEST_MATCH_CH1 := $(BUILD)/test_spxmatch_ch1.exe
TEST_UDP := $(BUILD)/test_spxudp.exe
TEST_TIME := $(BUILD)/test_spxtime.exe
TEST_TIME_UDP := $(BUILD)/test_spxtime_udp.exe
TEST_STREAM := $(BUILD)/test_spxn_stream.exe
TEST_STATUS_SPLIT := $(BUILD)/test_spxn_status_split.exe
TEST_OMIT := $(BUILD)/test_spxn_omit.exe
TEST_ACCEPT := $(BUILD)/test_accept_proof.exe
TEST_ACCEPT_DATA := $(BUILD)/test_accept_data_proof.exe
TEST_RAW := $(BUILD)/test_raw_proof.exe

.PHONY: all check proof mount-proof info-proof wifi-proof wifi-join-proof wifi-check tls-proof engine-proof vfs-proof seek-proof rename-proof atomic-replace-proof commit-proof installer-persistence-proof xfs-adapter-proof adapter-check z80-check installer-check accept-proof accept-check accept-data-proof accept-data-check run test test-tools check-collector FORCE clean

all: check

include library.mk

check: test adapter-check z80-check installer-check rom-dispatch-check engine-async-check mount-slot-check cursor-space-check

.PHONY: vault-check
check: vault-check
vault-check:
	$(PYTHON) tests/test_spxvault_rom.py

# The public examples link the native archive as an application would.
.PHONY: examples
check: examples
examples:
	$(MAKE) -C ../examples LIBDIR="$(abspath $(LIBDIR))"

.PHONY: beta2-check beta2-proof
check: beta2-check
beta2-check: $(BUILD)/test_icmp_native.exe $(BUILD)/test_spxinput.exe $(BUILD)/test_spxcfg.exe $(BUILD)/test_beta2_proof.exe
	@./$(BUILD)/test_beta2_proof.exe
	@./$(BUILD)/test_icmp_native.exe
	@./$(BUILD)/test_spxinput.exe
	@./$(BUILD)/test_spxcfg.exe
	@$(PYTHON) tests/test_spxcfg_rom.py

beta2-check: $(BUILD)/z80-cfg-direct_CODE.bin $(BUILD)/z80-icmp-direct_CODE.bin
CFG_DIRECT := spxcfg.c spxcfg_rom.asm spxinfo.c spxn_rom.asm tests/spxcfg_link.c
ICMP_DIRECT := spxicmp.c spxinfo.c spxn_rom.asm tests/icmp_native_link.c
$(BUILD)/z80-cfg-direct_CODE.bin: $(call driver_inputs,$(CFG_DIRECT) spxcfg.h spxinfo.h spxn_rom.h) | $(BUILD)
	$(CC) $(CFLAGS) $(CFG_DIRECT) -o $(BUILD)/z80-cfg-direct

$(BUILD)/z80-icmp-direct_CODE.bin: $(call driver_inputs,$(ICMP_DIRECT) spxicmp.h spxicmp_packet.h spxinfo.h spxn_rom.h) | $(BUILD)
	$(CC) $(CFLAGS) $(ICMP_DIRECT) -o $(BUILD)/z80-icmp-direct

$(BUILD)/test_spxcfg.exe: $(call driver_inputs,spxcfg.c tests/test_spxcfg.c spxcfg.h spxinfo.h spxn_rom.h lib/spxinfo/spxinfo_reviewed_2x.c lib/spxinfo/spxinfo_members.h) | $(BUILD)
	$(HOSTCC) $(HOSTFLAGS) -DSPXN_ROM_HELD tests/test_spxcfg.c lib/spxinfo/spxinfo_reviewed_2x.c -o $@

$(BUILD)/test_icmp_native.exe: $(call driver_inputs,spxicmp.c tests/test_icmp_native.c spxicmp.h spxicmp_packet.h spxinfo.h spxn_rom.h spxudp.h) | $(BUILD)
	$(HOSTCC) $(HOSTFLAGS) tests/test_icmp_native.c -o $@

INPUT_PROFILE := lib/spxinfo/spxinfo_has_beta2.c lib/spxinfo/spxinfo_engine_command.c lib/spxinfo/spxinfo_reviewed_2x.c
$(BUILD)/test_spxinput.exe: $(call driver_inputs,spxinput.c tests/test_spxinput.c tests/fake_rom.c spxinput.h spxinfo.h $(INPUT_PROFILE) lib/spxinfo/spxinfo_members.h) | $(BUILD)
	$(HOSTCC) $(HOSTFLAGS) spxinput.c $(INPUT_PROFILE) tests/test_spxinput.c tests/fake_rom.c -o $@

$(BUILD)/test_beta2_proof.exe: tests/test_beta2_proof.c beta2_proof/main.c icmp_proof/target.h spxinput.h spxicmp.h spxinfo.h spxn_rom.h spxn.h | $(BUILD)
	$(HOSTCC) $(HOSTFLAGS) -I. $< -o $@

beta2-proof: beta2-check $(BUILD)/beta2-proof.tap
$(BUILD)/beta2-proof.tap: Makefile beta2_proof/main.c icmp_proof/target.h console.asm spxinput.h spxicmp.h spxinfo.h spxn_rom.h spxn.h $(LIBDIR)/spectranext.lib
	$(CC) $(CFLAGS) -pragma-define:CRT_ENABLE_EIDI=0x03 beta2_proof/main.c console.asm -l$(LIBDIR)/spectranext.lib -o $(BUILD)/beta2-proof -create-app

.PHONY: cursor-space-check
.PHONY: cursor-space-proof
cursor-space-proof: $(BUILD)/cursor-space-proof.tap

$(BUILD)/cursor-space-proof.tap: cursor_space_proof/main.c console.asm spxf.h spxinfo.h spxmount.h spxengine.h spxengine_async.h $(LIBDIR)/spectranext.lib
	$(CC) $(CFLAGS) -pragma-define:CRT_ENABLE_EIDI=0x03 cursor_space_proof/main.c console.asm -l$(LIBDIR)/spectranext.lib -o $(BUILD)/cursor-space-proof -create-app

.PHONY: open-long-proof
open-long-proof: $(BUILD)/open-long-proof.tap

$(BUILD)/open-long-proof.tap: open_long_proof/main.c console.asm spxf.h spxinfo.h spxmount.h spxn_rom.h $(PROOF_HTTP_HEADER) $(LIBDIR)/spectranext.lib
	$(CC) $(PROOF_CFLAGS) -pragma-define:CRT_ENABLE_EIDI=0x03 open_long_proof/main.c console.asm -l$(LIBDIR)/spectranext.lib -o $(BUILD)/open-long-proof -create-app

cursor-space-check: $(BUILD)/test_spxf_cursor_space.exe
	@./$<
	@$(PYTHON) tests/test_spxf_space_rom.py

$(BUILD)/test_spxf_cursor_space.exe: $(call driver_inputs,spxf.c spxf_space.c tests/test_spxf_cursor_space.c tests/fake_rom.c spxf.h spxn.h spxn_rom.h tests/fake_rom.h) | $(BUILD)
	$(HOSTCC) $(HOSTFLAGS) $(filter %.c,$(filter-out lib/%,$^)) -o $@

proof: check $(TAP)

mount-proof: check $(MOUNT_TAP)

info-proof: check $(INFO_TAP)

wifi-proof: wifi-check $(WIFI_TAP)

wifi-join-proof: wifi-check $(WIFI_JOIN_TAP)

wifi-check: $(TEST_WIFI) $(TEST_WIFI_PROOF) $(TEST_WIFI_JOIN) $(Z80_WIFI_CHECK)
	@./$(TEST_WIFI)
	@./$(TEST_WIFI_PROOF)
	@./$(TEST_WIFI_JOIN)

.PHONY: persistence-proof persistence-check mount-persistence-proof
persistence-proof: persistence-check $(PERSISTENCE_TAP)

mount-persistence-proof: $(MOUNT_PERSISTENCE_TAP)

persistence-check: $(TEST_PERSISTENCE)
	@./$(TEST_PERSISTENCE)

.PHONY: backend-proof
backend-proof: $(BUILD)/backend-proof.tap

ifneq ($(LIBDIR),$(BUILD)/lib-proof)
$(BUILD)/lib-proof/spectranext_xfs.lib: $(xfs_members) $(wildcard lib/xfs_compat/*.inc) Makefile library.mk
	$(MAKE) xfs-library LIBDIR=$(BUILD)/lib-proof SPX_DEFINES= XFS_DEFINES="$(patsubst -D%,%,$(XFS_ADAPTER_DEFS))"
endif

$(BUILD)/backend-proof.tap: backend_proof/main.c console.asm spxf.h spxload.h spxengine.h spxn.h spxn_rom.h $(LIBDIR)/spectranext.lib $(BUILD)/lib-proof/spectranext_xfs.lib
	$(CC) $(CFLAGS) backend_proof/main.c console.asm -l$(BUILD)/lib-proof/spectranext_xfs.lib -l$(LIBDIR)/spectranext.lib -o $(BUILD)/backend-proof -create-app

.PHONY: engine-async-proof engine-async-latency-proof engine-async-check mount-slot-proof mount-slot-check
engine-async-proof: $(BUILD)/engine-async-proof.tap
engine-async-latency-proof: $(BUILD)/engine-async-latency-proof.tap
mount-slot-proof: $(BUILD)/mount-slot-proof.tap

ENGINE_ASYNC_SRCS := spxengine.c spxengine_async.c
ENGINE_ASYNC_HEADERS := spxengine.h spxengine_internal.h spxengine_async.h spxn.h spxn_rom.h
MOUNT_PROFILE_DEFINE := -DSPXF_MOUNT_PROFILE_1_6

ENGINE_PROOF_CORE := $(ENGINE_ASYNC_SRCS) spxengine_async_rom.asm spxf.c engine_async_proof/main.c spxn_rom.asm console.asm
$(BUILD)/engine-async-proof.tap: $(call driver_inputs,$(ENGINE_PROOF_CORE) $(ENGINE_ASYNC_HEADERS) spxf.h) | $(BUILD)
	$(CC) $(CFLAGS) -pragma-define:CRT_ENABLE_EIDI=0x03 $(filter %.c %.asm,$(filter-out lib/%,$^)) -o $(BUILD)/engine-async-proof -create-app

$(PROOF_HTTP_HEADER): FORCE tests/fusex_http_fixture.py | $(BUILD)
	@$(PYTHON) tests/fusex_http_fixture.py --bind "$(PROOF_HTTP_IP)" --write-header "$@"

$(BUILD)/engine-async-latency-proof.tap: $(call driver_inputs,$(ENGINE_PROOF_CORE) spxmount.c spxmount_rom.asm $(ENGINE_ASYNC_HEADERS) spxf.h spxmount.h spxmount_rom.h) $(PROOF_HTTP_HEADER) | $(BUILD)
	$(CC) $(PROOF_CFLAGS) -DSPXENGINE_ASYNC_LATENCY -pragma-define:CRT_ENABLE_EIDI=0x03 $(filter %.c %.asm,$(filter-out lib/%,$^)) -o $(BUILD)/engine-async-latency-proof -create-app

$(BUILD)/mount-slot-proof.tap: $(call driver_inputs,spxf.c spxf_replace.asm spxf_mount_profile.asm spxmount.c mount_slot_proof/main.c spxn_rom.asm spxmount_rom.asm console.asm spxf.h spxmount.h spxn.h spxn_rom.h) $(PROOF_HTTP_HEADER) | $(BUILD)
	$(CC) $(PROOF_CFLAGS) $(MOUNT_PROFILE_DEFINE) -Ca$(MOUNT_PROFILE_DEFINE) \
		-Dspxn_rom_ixcall=spxf_count_ixcall -Dspxn_rom_hlcall=spxf_count_hlcall $(filter %.c %.asm,$(filter-out lib/%,$^)) -o $(BUILD)/mount-slot-proof -create-app

engine-async-check: $(BUILD)/test_spxengine_async.exe
	@./$<
	@$(PYTHON) tests/test_engine_async_rom.py

$(BUILD)/test_spxengine_async.exe: $(call driver_inputs,$(ENGINE_ASYNC_SRCS) tests/test_spxengine_async.c tests/fake_rom.c $(ENGINE_ASYNC_HEADERS) tests/fake_rom.h) | $(BUILD)
	$(HOSTCC) $(HOSTFLAGS) $(filter %.c,$(filter-out lib/%,$^)) -o $@

mount-slot-check: $(BUILD)/test_mount_slots_default.exe $(BUILD)/test_mount_slots_profile.exe
	@./$(BUILD)/test_mount_slots_default.exe
	@./$(BUILD)/test_mount_slots_profile.exe
	@$(PYTHON) tests/test_mount_profile.py
	@$(PYTHON) tests/test_mount_profile_mutations.py

$(BUILD)/test_mount_slots_default.exe $(BUILD)/test_mount_slots_profile.exe: $(call driver_inputs,spxf.c tests/test_spxf_mount_slots.c spxf.h spxn.h spxn_rom.h) | $(BUILD)
	$(HOSTCC) $(HOSTFLAGS) $(if $(findstring _profile,$@),$(MOUNT_PROFILE_DEFINE)) $(filter %.c,$(filter-out lib/%,$^)) -o $@

.PHONY: raw-proof raw-check
raw-proof: raw-check $(RAW_TAP)

raw-check: $(TEST_RAW)
	@./$(TEST_RAW)

.PHONY: icmp-proof icmp-check
ICMP_SDK ?= $(if $(SPECTRANEXT_SDK_PATH),$(SPECTRANEXT_SDK_PATH),$(BUILD)/icmp-sdk)
ICMP_HEADERS := $(addprefix $(ICMP_SDK)/include/,sys/socket.h sockpoll.h spectranet.h spectranext.h spectranext_strings.h match_layout.h)
ICMP_LIBS := $(addprefix $(ICMP_SDK)/clibs/,libsocket.lib libspectranet.lib)
icmp-proof: icmp-check $(BUILD)/icmp-proof.tap

icmp-check: $(BUILD)/test_icmp_packet.exe $(BUILD)/test_icmp_proof.exe
	@./$(BUILD)/test_icmp_packet.exe
	@./$(BUILD)/test_icmp_proof.exe

$(BUILD)/test_icmp_packet.exe: tests/test_icmp_packet.c icmp_proof/icmp_packet.h spxicmp_packet.h | $(BUILD)
	$(HOSTCC) $(HOSTFLAGS) -I. tests/test_icmp_packet.c -o $@

$(BUILD)/test_icmp_proof.exe: tests/test_icmp_proof.c icmp_proof/main.c icmp_proof/target.h icmp_proof/icmp_packet.h spxicmp_packet.h $(ICMP_HEADERS) | $(BUILD)
	$(HOSTCC) $(HOSTFLAGS) -I$(ICMP_SDK)/include tests/test_icmp_proof.c -o $@

# The official SDK archives expose the classic sccz80 left-to-right callee ABI.
$(BUILD)/icmp-proof.tap: Makefile icmp_proof/main.c icmp_proof/target.h icmp_proof/icmp_packet.h spxicmp_packet.h icmp_proof/probe.asm console.asm $(ICMP_HEADERS) $(ICMP_LIBS) | $(BUILD)
	$(CC) $(TARGET) -vn -compiler=sccz80 -O2 -pragma-define:CRT_ORG_CODE=$(ORG) -m -I$(ICMP_SDK)/include icmp_proof/main.c icmp_proof/probe.asm console.asm $(addprefix -l,$(ICMP_LIBS)) -lndos -o $(BUILD)/icmp-proof -create-app

$(TEST_RAW): tests/test_raw_proof.c raw_proof/main.c spxn_rom.h | $(BUILD)
	$(HOSTCC) $(HOSTFLAGS) -I. tests/test_raw_proof.c -o $@

$(RAW_TAP): $(call driver_inputs,raw_proof/main.c spxn_rom.asm console.asm spxn_rom.h) | $(BUILD)
	$(CC) $(CFLAGS) raw_proof/main.c spxn_rom.asm console.asm -o $(BUILD)/raw-proof -create-app

tls-proof: check $(TLS_TAP)

engine-proof: check $(ENGINE_TAP)

vfs-proof: check $(VFS_TAP)

seek-proof: check $(SEEK_TAP)

rename-proof: check $(RENAME_TAP)

atomic-replace-proof: check $(ATOMIC_REPLACE_TAP)

commit-proof: check $(COMMIT_TAP)

xfs-adapter-proof: check $(XFS_ADAPTER_TAP)

adapter-check: $(ADAPTER_CHECK)

rom-dispatch-check:
	@$(PYTHON) tests/test_rom_dispatch.py

.PHONY: spxn-io-check
spxn-io-check:
	@$(PYTHON) tests/test_spxn_io.py

z80-check: spxn-io-check library-check $(Z80_CHECK) $(Z80_TIME_CHECK) $(Z80_ATOMIC_CHECK) $(Z80_WIFI_CHECK)

installer-check:
	@cd .. && $(PYTHON) -m unittest tools.tests.test_installer_package tools.tests.test_spectrum_screen tools.tests.test_build_installer
	@$(PYTHON) installer/test_installer_artifact.py
	@$(PYTHON) installer/test_installer_harness.py

installer-persistence-proof: installer-check $(INSTALLER_PERSISTENCE_INDEX)

$(INSTALLER_PERSISTENCE_INDEX): ../tools/build_installer_persistence_proof.py ../tools/build_installer.py ../tools/installer_package.py ../docs/assets/installer-screen-template.scr | $(BUILD)
	@cd .. && $(PYTHON) -m tools.build_installer_persistence_proof

accept-proof: proof $(ACCEPT_TAP) accept-check

accept-check: $(TAP) $(ACCEPT_TAP)
	@$(PYTHON) ../tools/check_accept_artifact.py \
		--accept-map $(BUILD)/accept-proof.map \
		--accept-code $(BUILD)/accept-proof_CODE.bin \
		--normal-map $(BUILD)/proof.map

accept-data-proof: proof $(ACCEPT_DATA_TAP) accept-data-check

accept-data-check: $(TAP) $(ACCEPT_DATA_TAP)
	@$(PYTHON) ../tools/check_accept_data_artifact.py \
		--data-map $(BUILD)/accept-data-proof.map \
		--data-code $(BUILD)/accept-data-proof_CODE.bin \
		--normal-map $(BUILD)/proof.map \
		--normal-code $(BUILD)/proof_CODE.bin

test: test-tools $(TEST) $(TEST_FS) $(TEST_FS_LONG) $(TEST_MOUNT) $(TEST_INFO) $(TEST_INFO_STRING) $(TEST_MATCH) $(TEST_INFO_PROOF) $(TEST_WIFI) $(TEST_WIFI_PROOF) $(TEST_WIFI_JOIN) $(TEST_PERSISTENCE) $(TEST_TLS) $(TEST_ENGINE) $(TEST_LOAD) $(TEST_MATCH_CH1) $(TEST_UDP) $(TEST_TIME) $(TEST_TIME_UDP) $(TEST_STREAM) $(TEST_ACCEPT) $(TEST_ACCEPT_DATA) $(TEST_STATUS_SPLIT) $(TEST_OMIT)
	@./$(TEST)
	@./$(TEST_FS)
	@./$(TEST_FS_LONG)
	@./$(TEST_MOUNT)
	@./$(TEST_INFO)
	@./$(TEST_INFO_STRING)
	@./$(TEST_MATCH)
	@./$(TEST_INFO_PROOF)
	@./$(TEST_WIFI)
	@./$(TEST_WIFI_PROOF)
	@./$(TEST_WIFI_JOIN)
	@./$(TEST_PERSISTENCE)
	@./$(TEST_TLS)
	@./$(TEST_ENGINE)
	@./$(TEST_LOAD)
	@./$(TEST_MATCH_CH1)
	@./$(TEST_UDP)
	@./$(TEST_TIME)
	@./$(TEST_TIME_UDP)
	@./$(TEST_STREAM)
	@./$(TEST_ACCEPT)
	@./$(TEST_ACCEPT_DATA)
	@./$(TEST_STATUS_SPLIT)
	@./$(TEST_OMIT)

test-tools:
	@cd .. && $(PYTHON) -m unittest discover -s tools/tests
	@$(PYTHON) tests/test_spxf_replace_harness.py

check-collector: $(PROOF_NET_HEADER)

FORCE:

$(PROOF_NET_HEADER): FORCE | $(BUILD)
	@$(PYTHON) -c "import ipaddress; from pathlib import Path; a=ipaddress.IPv4Address('$(COLLECTOR)').packed; port=int('$(PROOF_LISTEN_PORT)'); assert 1 <= port <= 65535; p=Path('$@'); text='#define SPXN_COLLECTOR_A %u\n#define SPXN_COLLECTOR_B %u\n#define SPXN_COLLECTOR_C %u\n#define SPXN_COLLECTOR_D %u\n#define SPXN_LISTEN_PORT %u\n' % (a[0], a[1], a[2], a[3], port); old=p.read_text(encoding='ascii') if p.exists() else None; p.write_text(text, encoding='ascii') if old != text else None" >/dev/null 2>&1 || { echo "COLLECTOR must be IPv4 and PROOF_LISTEN_PORT must be 1..65535"; exit 2; }

$(TEST): $(call driver_inputs,spxn.c spxn_status.c spxresolve.c tests/test_spxn.c tests/fake_rom.c spxn.h spxn_internal.h spxn_rom.h tests/fake_rom.h) | $(BUILD)
	$(HOSTCC) $(HOSTFLAGS) spxn.c spxresolve.c tests/test_spxn.c tests/fake_rom.c -o $@

# The same rules with spxn_status() compiled on its own, as an SPXN_OMIT_STATUS
# consumer links it.
$(TEST_STATUS_SPLIT): $(call driver_inputs,spxn.c spxn_status.c spxresolve.c tests/test_spxn.c tests/fake_rom.c spxn.h spxn_internal.h spxn_rom.h tests/fake_rom.h) | $(BUILD)
	$(HOSTCC) $(HOSTFLAGS) -DSPXN_OMIT_STATUS spxn.c spxn_status.c spxresolve.c tests/test_spxn.c tests/fake_rom.c -o $@

$(TEST_OMIT): $(call driver_inputs,spxn.c spxn_status.c spxresolve.c tests/test_spxn_omit.c tests/fake_rom.c spxn.h spxn_internal.h spxn_rom.h tests/fake_rom.h) | $(BUILD)
	$(HOSTCC) $(HOSTFLAGS) -DSPXN_OMIT_STATUS -DSPXN_OMIT_ACCEPT spxn.c spxresolve.c tests/test_spxn_omit.c tests/fake_rom.c -o $@

$(TAP): $(call driver_inputs,$(SRCS) spxn_status.c $(ASMS) spxn.h spxn_rom.h spxn_stream.h spxf.h proof/rom_diag.h $(PROOF_NET_HEADER)) | $(BUILD)
	$(CC) $(PROOF_CFLAGS) $(SRCS) $(ASMS) -o $(BUILD)/proof -create-app
	@$(PYTHON) -c "from pathlib import Path; t=Path('$(BUILD)/proof.map').read_text(encoding='utf-8', errors='replace'); assert '_spxn_rom_dump' in t and '_spxn_rom_probe' in t, 'proof ROM diagnostics missing'; assert '_spxf_stat' not in t, 'unbounded ROM STAT leaked into default target surface'"
	@$(PYTHON) -c "from pathlib import Path; p=Path('$(TAP)'); print(p, p.stat().st_size, 'bytes')"

$(MOUNT_TAP): $(call driver_inputs,spxn.c spxn_status.c spxf.c spxmount.c mount_proof/main.c spxn_rom.asm spxmount_rom.asm spxn.h spxf.h spxmount.h spxmount_rom.h spxn_rom.h tests/check_mount_artifact.py) | $(BUILD)
	$(CC) $(CFLAGS) spxn.c spxf.c spxmount.c mount_proof/main.c spxn_rom.asm spxmount_rom.asm -o $(BUILD)/mount-proof -create-app
	@$(PYTHON) tests/check_mount_artifact.py --map $(BUILD)/mount-proof.map --bin $(BUILD)/mount-proof_CODE.bin
	@$(PYTHON) -c "from pathlib import Path; p=Path('$(MOUNT_TAP)'); print(p, p.stat().st_size, 'bytes')"

$(INFO_TAP): $(call driver_inputs,spxinfo.c info_proof/main.c spxn_rom.asm console.asm spxinfo.h spxn.h spxn_rom.h) | $(BUILD)
	$(CC) $(CFLAGS) spxinfo.c info_proof/main.c spxn_rom.asm console.asm -o $(BUILD)/info-proof -create-app
	@$(PYTHON) -c "from pathlib import Path; t=Path('$(BUILD)/info-proof.map').read_text(encoding='utf-8', errors='replace'); assert '_spxinfo_read' in t and '_spxn_connect' not in t, 'info proof composition is not standalone'"
	@$(PYTHON) -c "from pathlib import Path; p=Path('$(INFO_TAP)'); print(p, p.stat().st_size, 'bytes')"

$(WIFI_TAP): $(call driver_inputs,spxwifi.c wifi_proof/main.c spxn_rom.asm console.asm spxwifi.h spxn.h spxn_rom.h) | $(BUILD)
	$(CC) $(CFLAGS) spxwifi.c wifi_proof/main.c spxn_rom.asm console.asm -o $(BUILD)/wifi-proof -create-app
	@$(PYTHON) -c "from pathlib import Path; t=Path('$(BUILD)/wifi-proof.map').read_text(); assert '_spxwifi_scan' in t and '_spxwifi_get_ap' in t and '_con_putc' in t, 'Wi-Fi scan proof incomplete'; p=Path('$(WIFI_TAP)'); print(p, p.stat().st_size, 'bytes')"

$(PERSISTENCE_TAP): $(call driver_inputs,spxf.c spxf_replace.asm persistence_proof/main.c spxn_rom.asm console.asm spxf.h spxn.h spxn_rom.h) | $(BUILD)
	$(CC) $(CFLAGS) spxf.c spxf_replace.asm persistence_proof/main.c spxn_rom.asm console.asm -o $(BUILD)/persistence-proof -create-app
	@$(PYTHON) -c "from pathlib import Path; t=Path('$(BUILD)/persistence-proof.map').read_text(encoding='utf-8', errors='replace'); assert all(s in t for s in ('_spxf_replace_atomic','_spxf_seek','_spxf_commit','_con_putc')) and '_spxf_stat' not in t and '_spxn_connect' not in t, 'persistence proof composition incomplete'; p=Path('$(PERSISTENCE_TAP)'); print(p, p.stat().st_size, 'bytes')"

$(MOUNT_PERSISTENCE_TAP): $(call driver_inputs,spxf.c spxf_replace.asm mount_persistence_proof/main.c spxn_rom.asm console.asm spxf.h spxn.h spxn_rom.h) | $(BUILD)
	$(CC) $(CFLAGS) spxf.c spxf_replace.asm mount_persistence_proof/main.c spxn_rom.asm console.asm -o $(BUILD)/mount-persistence-proof -create-app

$(WIFI_JOIN_TAP): $(call driver_inputs,spxwifi.c wifi_proof/main.c spxn_rom.asm console.asm spxwifi.h spxn.h spxn_rom.h $(BUILD)/wifi_proof_config.h) | $(BUILD)
	$(CC) $(CFLAGS) -I$(BUILD) -DSPXWIFI_PROOF_JOIN -pragma-define:CRT_ENABLE_EIDI=0x03 spxwifi.c wifi_proof/main.c spxn_rom.asm console.asm -o $(BUILD)/wifi-join-proof -create-app
	@$(PYTHON) -c "from pathlib import Path; t=Path('$(BUILD)/wifi-join-proof.map').read_text(); v=next(x for x in t.splitlines() if x.startswith('__crt_enable_eidi ')); assert int(v.split('=')[1].split(';')[0].strip()[1:],16) & 2, 'Wi-Fi wait budget requires interrupts enabled'; p=Path('$(WIFI_JOIN_TAP)'); print(p, p.stat().st_size, 'bytes (contains local credentials; do not publish)')"

$(TLS_TAP): $(call driver_inputs,spxn.c spxn_status.c spxresolve.c spxn_stream.c spxtls.c tls_proof/main.c spxn_rom.asm console.asm spxn.h spxn_internal.h spxn_stream.h spxtls.h spxn_rom.h) | $(BUILD)
	$(CC) $(CFLAGS) spxn.c spxresolve.c spxn_stream.c spxtls.c tls_proof/main.c spxn_rom.asm console.asm -o $(BUILD)/tls-proof -create-app
	@$(PYTHON) -c "from pathlib import Path; t=Path('$(BUILD)/tls-proof.map').read_text(encoding='utf-8', errors='replace'); assert '_spxtls_connect' in t and '_spxn_internal_connect_offload' in t and '_spxn_resolve' in t, 'TLS proof composition is incomplete'"
	@$(PYTHON) -c "from pathlib import Path; p=Path('$(TLS_TAP)'); print(p, p.stat().st_size, 'bytes')"

$(ENGINE_TAP): $(call driver_inputs,spxengine.c spxf.c engine_proof/main.c spxn_rom.asm spxengine.h spxinfo.h spxengine_internal.h spxf.h spxn.h spxn_rom.h) | $(BUILD)
	$(CC) $(CFLAGS) spxengine.c spxf.c engine_proof/main.c spxn_rom.asm -o $(BUILD)/engine-proof -create-app
	@$(PYTHON) -c "from pathlib import Path; t=Path('$(BUILD)/engine-proof.map').read_text(encoding='utf-8', errors='replace'); assert '_spxengine_call' in t and '_spxn_connect' not in t, 'engine proof composition is not standalone'"
	@$(PYTHON) -c "from pathlib import Path; p=Path('$(ENGINE_TAP)'); print(p, p.stat().st_size, 'bytes')"

$(VFS_TAP): $(call driver_inputs,spxf.c vfs_proof/main.c spxn_rom.asm spxf.h spxn.h spxn_rom.h) | $(BUILD)
	$(CC) $(CFLAGS) spxf.c vfs_proof/main.c spxn_rom.asm -o $(BUILD)/vfs-proof -create-app
	@$(PYTHON) -c "from pathlib import Path; t=Path('$(BUILD)/vfs-proof.map').read_text(encoding='utf-8', errors='replace'); assert '_spxf_rmdir' in t and '_spxn_connect' not in t, 'VFS proof composition is incomplete'"
	@$(PYTHON) -c "from pathlib import Path; p=Path('$(VFS_TAP)'); print(p, p.stat().st_size, 'bytes')"

$(SEEK_TAP): $(call driver_inputs,spxf.c seek_proof/main.c spxn_rom.asm spxf.h spxn.h spxn_rom.h) | $(BUILD)
	$(CC) $(CFLAGS) spxf.c seek_proof/main.c spxn_rom.asm -o $(BUILD)/seek-proof -create-app
	@$(PYTHON) -c "from pathlib import Path; t=Path('$(BUILD)/seek-proof.map').read_text(encoding='utf-8', errors='replace'); assert '_spxf_seek' in t and '_spxn_connect' not in t, 'LSEEK proof composition is incomplete'"
	@$(PYTHON) -c "from pathlib import Path; p=Path('$(SEEK_TAP)'); print(p, p.stat().st_size, 'bytes')"

$(RENAME_TAP): $(call driver_inputs,spxf.c rename_proof/main.c spxn_rom.asm spxf.h spxn.h spxn_rom.h) | $(BUILD)
	$(CC) $(CFLAGS) spxf.c rename_proof/main.c spxn_rom.asm -o $(BUILD)/rename-proof -create-app
	@$(PYTHON) -c "from pathlib import Path; t=Path('$(BUILD)/rename-proof.map').read_text(encoding='utf-8', errors='replace'); assert '_spxf_rename' in t and '_spxf_seek' in t and '_spxf_commit' in t and '_spxn_connect' not in t, 'RENAME proof composition is incomplete'"
	@$(PYTHON) -c "from pathlib import Path; p=Path('$(RENAME_TAP)'); print(p, p.stat().st_size, 'bytes')"

$(ATOMIC_REPLACE_TAP): $(call driver_inputs,spxf.c spxf_replace.asm rename_proof/main.c spxn_rom.asm spxf.h spxn.h spxn_rom.h) | $(BUILD)
	$(CC) $(CFLAGS) -DSPXF_ATOMIC_PROOF -Ca-DSPXF_ATOMIC_PROOF=1 spxf.c spxf_replace.asm rename_proof/main.c spxn_rom.asm -o $(BUILD)/atomic-replace-proof -create-app
	@$(PYTHON) -c "from pathlib import Path; t=Path('$(BUILD)/atomic-replace-proof.map').read_text(encoding='utf-8', errors='replace'); assert '_spxf_replace_atomic' in t and '_spxf_replace_last_stage' in t and '_spxf_rename' in t and '_spxn_connect' not in t, 'atomic replace proof composition is incomplete'"
	@$(PYTHON) -c "from pathlib import Path; p=Path('$(ATOMIC_REPLACE_TAP)'); print(p, p.stat().st_size, 'bytes')"

$(COMMIT_TAP): $(call driver_inputs,spxf.c commit_proof/main.c spxn_rom.asm spxf.h spxn.h spxn_rom.h) | $(BUILD)
	$(CC) $(CFLAGS) spxf.c commit_proof/main.c spxn_rom.asm -o $(BUILD)/commit-proof -create-app
	@$(PYTHON) -c "from pathlib import Path; t=Path('$(BUILD)/commit-proof.map').read_text(encoding='utf-8', errors='replace'); assert '_spxf_commit' in t and '_spxf_mkdir' in t and '_spxn_connect' not in t, 'commit proof composition is incomplete'"
	@$(PYTHON) -c "from pathlib import Path; p=Path('$(COMMIT_TAP)'); print(p, p.stat().st_size, 'bytes')"

$(XFS_ADAPTER_TAP): $(call driver_inputs,spxf.c xfs_adapter_proof/main.c spxn_rom.asm adapters/xfs_compat.asm spxf.h spxn.h spxn_rom.h) | $(BUILD)
	$(CC) $(CFLAGS) $(XFS_ADAPTER_CFLAGS) spxf.c xfs_adapter_proof/main.c spxn_rom.asm adapters/xfs_compat.asm -o $(BUILD)/xfs-adapter-proof -create-app
	@$(PYTHON) -c "from pathlib import Path; t=Path('$(BUILD)/xfs-adapter-proof.map').read_text(encoding='utf-8', errors='replace'); assert '_esx_freplace' in t and '_esx_fcreate_exclusive' not in t and '_spxn_connect' not in t, 'XFS adapter proof composition is incomplete'"
	@$(PYTHON) -c "from pathlib import Path; p=Path('$(XFS_ADAPTER_TAP)'); print(p, p.stat().st_size, 'bytes')"

$(ACCEPT_TAP): $(call driver_inputs,$(ACCEPT_SRCS) spxn_status.c $(ACCEPT_ASMS) spxn.h spxf.h spxn_rom.h proof/rom_diag.h accept_proof/accept_logic.h accept_proof/accept_probe.h $(PROOF_NET_HEADER)) | $(BUILD)
	$(CC) $(ACCEPT_CFLAGS) $(ACCEPT_SRCS) $(ACCEPT_ASMS) -o $(BUILD)/accept-proof -create-app
	@$(PYTHON) -c "from pathlib import Path; p=Path('$(ACCEPT_TAP)'); print(p, p.stat().st_size, 'bytes')"

$(ACCEPT_DATA_TAP): $(call driver_inputs,$(ACCEPT_DATA_SRCS) spxn_status.c $(ACCEPT_DATA_ASMS) spxn.h spxf.h spxn_rom.h accept_data_proof/accept_data_proof.h $(PROOF_NET_HEADER)) | $(BUILD)
	$(CC) $(ACCEPT_DATA_CFLAGS) $(ACCEPT_DATA_SRCS) $(ACCEPT_DATA_ASMS) -o $(BUILD)/accept-data-proof -create-app
	@$(PYTHON) -c "from pathlib import Path; p=Path('$(ACCEPT_DATA_TAP)'); print(p, p.stat().st_size, 'bytes')"

$(ADAPTER_CHECK): $(call driver_inputs,spxn_rom.asm adapters/xfs_compat.asm tests/check_adapter_artifact.py tests/test_xfs_adapter_harness.py tests/harness_xfs_driver.asm installer/harness_rom.asm installer/installer_harness.py) | $(BUILD)
	$(CC) -vn $(TARGET) -clib=$(CLIB) --no-crt -m $(XFS_ADAPTER_CFLAGS) spxn_rom.asm adapters/xfs_compat.asm -o $(ADAPTER_CHECK)
	@$(PYTHON) tests/check_adapter_artifact.py --map $(BUILD)/adapter_check.map --bin $(ADAPTER_CHECK) --state-base 0x5B30 --dir-scratch 0x662B
	$(CC) -vn $(TARGET) -clib=$(CLIB) --no-crt -m $(XFS_ADAPTER_CFLAGS) $(addprefix -Ca,$(XFS_ADAPTER_MIN_DEFS)) spxn_rom.asm adapters/xfs_compat.asm -o $(ADAPTER_CHECK)_min
	@$(PYTHON) -c "import re; from pathlib import Path; t=Path('$(BUILD)/adapter_check_min.map').read_text(encoding='utf-8', errors='replace'); has=lambda s: re.search('^'+s+r'\s*=', t, re.M); gone=('_esx_freplace','_esx_opendir','_esx_readdir','_esx_fcreate','_esx_fopen_update','_esx_fseek_end','_esx_commit'); kept=('_esx_fopen','_esx_fopen_write_trunc','_esx_fread','_esx_fwrite','_esx_fclose','_esx_funlink','_esx_frename','_esx_mkdir','_spxn_xfs_fseek','_spxn_xfs_init'); assert not [s for s in gone if has(s)] and all(has(s) for s in kept), 'XFS adapter size gates leave the wrong surface'"
	@$(PYTHON) tests/test_xfs_adapter_harness.py
	@$(PYTHON) -c "from pathlib import Path; p=Path('$(ADAPTER_CHECK)'); print(p, p.stat().st_size, 'bytes')"

$(Z80_CHECK): $(call driver_inputs,Makefile spxmatch.c spxmatch.h spxn.c spxn_status.c spxresolve.c spxn_stream.c spxudp.c spxtime.c spxf.c spxf_replace.asm spxmount.c spxinfo.c spxwifi.c spxtls.c spxssh.c spxengine.c spxload.c spxn_rom.asm spxmount_rom.asm tests/z80_surface_check.c tests/check_mount_artifact.py spxn.h spxn_internal.h spxn_stream.h spxudp.h spxtime.h spxf.h spxmount.h spxmount_rom.h spxinfo.h spxwifi.h spxtls.h spxengine.h spxn_rom.h) | $(BUILD)
	$(CC) $(CFLAGS) -Ca-DSPXN_ROM_HELD spxn.c spxmatch.c spxresolve.c spxn_stream.c spxudp.c spxtime.c spxf.c spxf_replace.asm spxmount.c spxinfo.c spxwifi.c spxtls.c spxssh.c spxengine.c spxload.c tests/z80_surface_check.c spxn_rom.asm spxmount_rom.asm -o $(Z80_CHECK_BASE)
	@$(PYTHON) tests/check_mount_artifact.py --map $(Z80_CHECK_BASE).map --bin $(Z80_CHECK)
	@$(PYTHON) -c "from pathlib import Path; t=Path('$(Z80_CHECK_BASE).map').read_text(encoding='utf-8', errors='replace'); assert '_spxn_rom_dump' not in t and '_spxn_rom_probe' not in t, 'proof ROM diagnostics leaked into product surface'; assert '_spxf_rename' in t and '_spxf_replace_atomic' in t, 'RENAME/replace-atomic missing from target surface'"
	@$(PYTHON) -c "from pathlib import Path; p=Path('$(Z80_CHECK)'); print(p, p.stat().st_size, 'bytes')"

$(Z80_WIFI_CHECK): $(call driver_inputs,Makefile spxwifi.c spxwifi.h spxn.h spxn_rom.h spxn_rom.asm tests/z80_wifi_check.c tests/check_wifi_artifact.py) | $(BUILD)
	$(CC) $(CFLAGS) spxwifi.c tests/z80_wifi_check.c spxn_rom.asm -o $(Z80_WIFI_CHECK_BASE)
	$(CC) $(CFLAGS) -DSPXWIFI_BASELINE tests/z80_wifi_check.c spxn_rom.asm -o $(BUILD)/z80-wifi-baseline
	@$(PYTHON) tests/check_wifi_artifact.py --map $(Z80_WIFI_CHECK_BASE).map --baseline-map $(BUILD)/z80-wifi-baseline.map

$(Z80_ATOMIC_CHECK): $(call driver_inputs,Makefile spxf_replace.asm spxf.h spxn.h spxn_rom.h spxn_rom.asm tests/z80_atomic_check.c tests/check_atomic_artifact.py) | $(BUILD)
	$(CC) $(CFLAGS) spxf_replace.asm tests/z80_atomic_check.c spxn_rom.asm -o $(Z80_ATOMIC_CHECK_BASE)
	$(CC) $(CFLAGS) -DSPXF_ATOMIC_BASELINE tests/z80_atomic_check.c spxn_rom.asm -o $(Z80_ATOMIC_BASELINE_BASE)
	@$(PYTHON) tests/check_atomic_artifact.py --atomic-map $(Z80_ATOMIC_CHECK_BASE).map --baseline-map $(Z80_ATOMIC_BASELINE_BASE).map
	@$(PYTHON) -c "from pathlib import Path; p=Path('$(Z80_ATOMIC_CHECK)'); print(p, p.stat().st_size, 'bytes')"

$(Z80_TIME_CHECK): $(call driver_inputs,Makefile spxresolve.c spxudp.c spxtime.c spxn_rom.asm tests/z80_time_check.c spxn.h spxudp.h spxtime.h spxn_rom.h) | $(BUILD)
	$(CC) $(CFLAGS) spxresolve.c spxudp.c spxtime.c tests/z80_time_check.c spxn_rom.asm -o $(Z80_TIME_CHECK_BASE)
	@$(PYTHON) -c "from pathlib import Path; t=Path('$(Z80_TIME_CHECK_BASE).map').read_text(encoding='utf-8', errors='replace'); forbidden=('_spxn_connect','_spxn_listen','_spxn_accept','_spxn_send','_spxn_recv','_spxmount_mount','_spxmount_unmount','_spxinfo_read','_spxtls_connect','_spxengine_call'); assert not any(s in t for s in forbidden), 'unselected TCP/mount/info/TLS/engine code leaked into time-only surface'"
	@$(PYTHON) -c "from pathlib import Path; p=Path('$(Z80_TIME_CHECK)'); print(p, p.stat().st_size, 'bytes')"

$(TEST_FS): $(call driver_inputs,spxf.c tests/test_spxf.c tests/fake_rom.c spxf.h spxn_rom.h tests/fake_rom.h) | $(BUILD)
	$(HOSTCC) $(HOSTFLAGS) -DSPXF_ENABLE_STAT spxf.c tests/test_spxf.c tests/fake_rom.c -o $@

$(TEST_FS_LONG): $(call driver_inputs,spxf.c tests/test_spxf_long.c tests/fake_rom.c spxf.h spxinfo.h spxn_rom.h tests/fake_rom.h) | $(BUILD)
	$(HOSTCC) $(HOSTFLAGS) -DSPXF_ENABLE_LONG_OPEN spxf.c tests/test_spxf_long.c tests/fake_rom.c -o $@

$(TEST_MOUNT): $(call driver_inputs,spxmount.c tests/test_spxmount.c tests/fake_rom.c spxmount.h spxmount_rom.h spxn.h spxn_rom.h tests/fake_rom.h) | $(BUILD)
	$(HOSTCC) $(HOSTFLAGS) spxmount.c tests/test_spxmount.c tests/fake_rom.c -o $@

$(TEST_INFO): $(call driver_inputs,spxinfo.c tests/test_spxinfo.c tests/fake_rom.c spxinfo.h spxn.h spxn_rom.h tests/fake_rom.h) | $(BUILD)
	$(HOSTCC) $(HOSTFLAGS) spxinfo.c tests/test_spxinfo.c tests/fake_rom.c -o $@

$(TEST_INFO_STRING): $(call driver_inputs,Makefile spxinfo.c tests/test_spxinfo.c tests/fake_rom.c spxinfo.h spxn.h spxn_rom.h tests/fake_rom.h) | $(BUILD)
	$(HOSTCC) $(HOSTFLAGS) -DSPXINFO_STRING_ONLY spxinfo.c tests/test_spxinfo.c tests/fake_rom.c -o $@
	@$(PYTHON) -c "import subprocess; symbols={line.split()[-1].lstrip('_') for line in subprocess.check_output(['nm', '-g', '$@'], text=True).splitlines() if line.split()}; assert 'spxinfo_string' in symbols and not symbols.intersection(('spxinfo_read', 'spxinfo_version')), 'string-only build has the wrong info surface'"

# The test includes spxmatch.c to replace its fixed cartridge addresses.
$(TEST_MATCH): $(call driver_inputs,spxn.c spxn_status.c spxresolve.c spxmatch.c tests/test_spxmatch.c tests/fake_rom.c spxmatch.h spxn.h spxn_internal.h spxn_rom.h tests/fake_rom.h) | $(BUILD)
	$(HOSTCC) $(HOSTFLAGS) spxn.c spxresolve.c tests/test_spxmatch.c tests/fake_rom.c -o $@

$(TEST_WIFI): $(call driver_inputs,spxwifi.c tests/test_spxwifi.c tests/fake_rom.c spxwifi.h spxn.h spxn_rom.h tests/fake_rom.h) | $(BUILD)
	$(HOSTCC) $(HOSTFLAGS) spxwifi.c tests/test_spxwifi.c tests/fake_rom.c -o $@

$(TEST_INFO_PROOF): $(call driver_inputs,spxinfo.c info_proof/main.c tests/test_info_proof.c tests/fake_rom.c spxinfo.h spxn.h spxn_rom.h tests/fake_rom.h) | $(BUILD)
	$(HOSTCC) $(HOSTFLAGS) -I. spxinfo.c tests/test_info_proof.c tests/fake_rom.c -o $@

$(TEST_WIFI_PROOF): $(call driver_inputs,spxwifi.c wifi_proof/main.c tests/test_wifi_proof.c tests/fake_rom.c spxwifi.h spxn.h spxn_rom.h tests/fake_rom.h) | $(BUILD)
	$(HOSTCC) $(HOSTFLAGS) -I. spxwifi.c tests/test_wifi_proof.c tests/fake_rom.c -o $@

$(TEST_WIFI_JOIN): $(call driver_inputs,spxwifi.c wifi_proof/main.c tests/test_wifi_proof.c tests/wifi_proof_config.h tests/fake_rom.c spxwifi.h spxn.h spxn_rom.h tests/fake_rom.h) | $(BUILD)
	$(HOSTCC) $(HOSTFLAGS) -I. -Itests -DSPXWIFI_PROOF_JOIN spxwifi.c tests/test_wifi_proof.c tests/fake_rom.c -o $@

$(TEST_PERSISTENCE): persistence_proof/main.c tests/test_persistence_proof.c spxf.h spxn.h spxn_rom.h | $(BUILD)
	$(HOSTCC) $(HOSTFLAGS) -I. tests/test_persistence_proof.c -o $@

$(TEST_TLS): $(call driver_inputs,spxn.c spxn_status.c spxresolve.c spxtls.c spxssh.c tests/test_spxtls.c tests/fake_rom.c spxn.h spxn_internal.h spxtls.h spxssh.h spxn_rom.h tests/fake_rom.h) | $(BUILD)
	$(HOSTCC) $(HOSTFLAGS) spxn.c spxresolve.c spxtls.c spxssh.c tests/test_spxtls.c tests/fake_rom.c -o $@

$(TEST_ENGINE): $(call driver_inputs,spxengine.c tests/test_spxengine.c tests/fake_rom.c spxengine.h spxengine_internal.h spxn.h spxn_rom.h tests/fake_rom.h) | $(BUILD)
	$(HOSTCC) $(HOSTFLAGS) spxengine.c tests/test_spxengine.c tests/fake_rom.c -o $@

$(TEST_LOAD): spxload.c tests/test_spxload.c tests/fake_rom.c spxload.h spxn.h spxn_rom.h tests/fake_rom.h | $(BUILD)
	$(HOSTCC) $(HOSTFLAGS) spxload.c tests/test_spxload.c tests/fake_rom.c -o $@

# The same matchmaking rules on controller mailbox channel 1.
$(TEST_MATCH_CH1): $(call driver_inputs,spxn.c spxn_status.c spxresolve.c spxmatch.c tests/test_spxmatch.c tests/fake_rom.c spxmatch.h spxn.h spxn_internal.h spxn_rom.h tests/fake_rom.h) | $(BUILD)
	$(HOSTCC) $(HOSTFLAGS) -DSPXMATCH_CHANNEL1 spxn.c spxresolve.c tests/test_spxmatch.c tests/fake_rom.c -o $@

$(TEST_UDP): $(call driver_inputs,spxudp.c tests/test_spxudp.c tests/fake_rom.c spxudp.h spxn.h spxn_rom.h tests/fake_rom.h) | $(BUILD)
	$(HOSTCC) $(HOSTFLAGS) spxudp.c tests/test_spxudp.c tests/fake_rom.c -o $@

$(TEST_TIME): $(call driver_inputs,spxtime.c tests/test_spxtime.c spxtime.h spxudp.h spxn.h) | $(BUILD)
	$(HOSTCC) $(HOSTFLAGS) spxtime.c tests/test_spxtime.c -o $@

$(TEST_TIME_UDP): $(call driver_inputs,spxresolve.c spxudp.c spxtime.c tests/test_spxtime_udp.c tests/fake_rom.c spxtime.h spxudp.h spxn.h spxn_rom.h tests/fake_rom.h) | $(BUILD)
	$(HOSTCC) $(HOSTFLAGS) spxresolve.c spxudp.c spxtime.c tests/test_spxtime_udp.c tests/fake_rom.c -o $@

$(TEST_STREAM): spxn_stream.c tests/test_spxn_stream.c spxn_stream.h spxn.h | $(BUILD)
	$(HOSTCC) $(HOSTFLAGS) spxn_stream.c tests/test_spxn_stream.c -o $@

$(TEST_ACCEPT): $(call driver_inputs,spxn.c spxn_status.c accept_proof/accept_logic.c tests/test_accept_proof.c tests/fake_rom.c spxn.h spxn_rom.h accept_proof/accept_logic.h accept_proof/accept_probe.h tests/fake_rom.h) | $(BUILD)
	$(HOSTCC) $(HOSTFLAGS) -I. -DSPXN_ACCEPT_PROOF spxn.c accept_proof/accept_logic.c tests/test_accept_proof.c tests/fake_rom.c -o $@

$(TEST_ACCEPT_DATA): $(call driver_inputs,spxn.c spxn_status.c tests/test_accept_data_proof.c tests/fake_rom.c spxn.h spxn_rom.h accept_data_proof/accept_data_proof.h tests/fake_rom.h) | $(BUILD)
	$(HOSTCC) $(HOSTFLAGS) -I. -DSPXN_ACCEPT_DATA_PROOF spxn.c tests/test_accept_data_proof.c tests/fake_rom.c -o $@

$(BUILD):
	$(PYTHON) -c "from pathlib import Path; Path('$(BUILD)').mkdir(parents=True, exist_ok=True)"

run: proof
	$(PYTHON) ../tools/dev.py fusex --tap $(TAP)

clean:
	$(PYTHON) -c "import shutil; shutil.rmtree('$(BUILD)', ignore_errors=True)"
