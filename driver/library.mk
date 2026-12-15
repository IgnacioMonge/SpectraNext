# z80asm selects whole archive members. The original root files are still
# direct-source entry points; use their individual members in the libraries.
LIBDIR ?= $(BUILD)/lib
SPX_DEFINES ?=
XFS_DEFINES ?=
native_roots := $(filter-out spxf_mount_profile.asm,$(wildcard spx*.c spx*.asm))
ifneq ($(filter SPXF_MOUNT_PROFILE_1_6 SPXF_MOUNT_PROFILE_1_6=%,$(SPX_DEFINES)),)
native_roots += spxf_mount_profile.asm
endif
native_members := $(foreach src,$(native_roots),$(or $(wildcard lib/$(basename $(src))/*$(suffix $(src))),$(src)))
xfs_members := $(wildcard lib/xfs_compat/*.asm)
lib_defs = $(addprefix -D,$(1)) $(addprefix -Ca-D,$(1))
native_flags = $(CFLAGS) $(call lib_defs,$(SPX_DEFINES))
ifneq ($(filter SPXN_Z80_IO SPXN_Z80_IO=%,$(SPX_DEFINES)),)
native_flags += -Cs--no-reg-params
endif
xfs_flags = $(CFLAGS) $(call lib_defs,$(SPX_DEFINES) $(XFS_DEFINES))
lib_object = $(LIBDIR)/obj/$(subst /,_,$(basename $(1))).o
native_objects := $(foreach src,$(native_members),$(call lib_object,$(src)))
xfs_objects := $(foreach src,$(xfs_members),$(call lib_object,$(src)))
library_builder := ../tools/build_library_output.py

.PHONY: library xfs-library library-check
library: $(LIBDIR)/spectranext.lib
xfs-library: $(LIBDIR)/spectranext_xfs.lib

$(LIBDIR)/obj:
	@$(PYTHON) -c "from pathlib import Path; Path(r'$@').mkdir(parents=True, exist_ok=True)"

# Preserve incremental builds across invocations, including profile changes.
# Each compiler output directory belongs to one build configuration at a time.
$(LIBDIR)/native.flags $(LIBDIR)/xfs.flags: FORCE | $(LIBDIR)/obj
	@$(PYTHON) $(library_builder) "$@" "$(CC) $($(basename $(notdir $@))_flags)"

$(LIBDIR)/native.members $(LIBDIR)/xfs.members: FORCE | $(LIBDIR)/obj
	@$(PYTHON) $(library_builder) "$@" $($(basename $(notdir $@))_members)

define library_member
$(call lib_object,$(1)): $(1) $(wildcard $(dir $(1))*.inc $(dir $(1))*.h) $(wildcard spx*.h) $(LIBDIR)/$(2).flags | $(LIBDIR)/obj
	$$(PYTHON) $$(library_builder) "$$@" $$(CC) $$($(2)_flags) -c "$$<"
endef
$(foreach src,$(native_members),$(eval $(call library_member,$(src),native)))
$(foreach src,$(xfs_members),$(eval $(call library_member,$(src),xfs)))

# Short object names keep the Windows command line bounded even when LIBDIR
# is deeply nested. Recreate the archive from exactly the current members.
$(LIBDIR)/spectranext.lib: $(native_objects) $(LIBDIR)/native.members library.mk $(library_builder) $(LIBDIR)/native.flags
	$(PYTHON) $(library_builder) "$@" $(notdir $(native_objects))

$(LIBDIR)/spectranext_xfs.lib: $(xfs_objects) $(LIBDIR)/xfs.members library.mk $(library_builder) $(LIBDIR)/xfs.flags
	$(PYTHON) $(library_builder) "$@" $(notdir $(xfs_objects))

check_default := $(LIBDIR)
ifneq ($(strip $(SPX_DEFINES)),)
check_default := $(LIBDIR)-check-default
.PHONY: library-check-default
library-check-default:
	$(MAKE) library LIBDIR="$(check_default)" SPX_DEFINES=
library-check: library-check-default
else
library-check: library
endif

check_profile := $(LIBDIR)-check
library-check:
	$(MAKE) library xfs-library LIBDIR="$(check_profile)" SPX_DEFINES="SPXN_ROM_HELD SPXN_Z80_IO SPXMATCH_CHANNEL1 SPXF_MOUNT_PROFILE_1_6 SPXF_ENABLE_STAT" XFS_DEFINES="$(patsubst -D%,%,$(XFS_ADAPTER_DEFS)) SPXN_XFS_KEEP_HANDLES"
	$(MAKE) "$(check_profile)/passed"

$(check_profile)/passed: tests/check_library.py $(check_default)/spectranext.lib $(check_profile)/spectranext.lib $(check_profile)/spectranext_xfs.lib
	$(PYTHON) tests/check_library.py "$(check_default)" "$(check_profile)"
	@$(PYTHON) -c "from pathlib import Path; Path(r'$@').touch()"

# Existing proof and host targets compile the aggregate source. Changes in
# included members must invalidate those artifacts too.
engine_profile_inputs := lib/spxinfo/spxinfo_members.h lib/spxinfo/spxinfo_engine_command.c lib/spxinfo/spxinfo_version_present.c lib/spxinfo/spxinfo_reviewed_2x.c
driver_inputs = $(1) $(foreach s,$(filter %.asm %.c,$(1)),$(wildcard lib/$(basename $(notdir $(s)))/*)) $(if $(filter spxengine.c,$(1)),$(engine_profile_inputs))
