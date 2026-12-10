# Example programs for the Spectranext driver.
#
#   make -C examples          build every TAP into examples/build/
#   make -C examples clean    remove examples/build/
#
# Each example is one C file that includes only public driver headers and
# links the native archive, exactly as your own program would.
# `make -C driver check` builds them too, so they stay in step with the API.

SPXN_DIR ?= ../driver
LIBDIR   ?= $(SPXN_DIR)/build/lib
BUILD    := build
EXAMPLES := detect status https_get counter clock vault

ifeq ($(OS),Windows_NT)
PYTHON   ?= python
else
PYTHON   ?= python3
endif

vpath %.c $(EXAMPLES)

.PHONY: all clean FORCE
all: $(EXAMPLES:%=$(BUILD)/%.tap)

# The driver rebuilds its archive only when a member changed.
$(LIBDIR)/spectranext.lib: FORCE
	$(MAKE) -C $(SPXN_DIR) library LIBDIR="$(abspath $(LIBDIR))"

$(BUILD):
	@$(PYTHON) -c "from pathlib import Path; Path(r'$@').mkdir(parents=True, exist_ok=True)"

$(BUILD)/%.tap: %.c $(wildcard $(SPXN_DIR)/spx*.h) $(LIBDIR)/spectranext.lib | $(BUILD)
	zcc +zx -vn -clib=sdcc_iy -I$(SPXN_DIR) $< -L$(LIBDIR) -lspectranext -o $(BUILD)/$* -create-app

clean:
	@$(PYTHON) -c "import shutil; shutil.rmtree(r'$(BUILD)', ignore_errors=True)"

FORCE:
