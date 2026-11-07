SECTION data_user
; Everything from run_state to run_state_end is cleared at entry.
run_state:
entry_ptr:        defw 0
marker_entry:     defw 0
header_size:      defw 0
entry_raw:        defs 3            ; u24 raw size of the current entry
expected_crc:     defw 0
entry_crc:        defw 0
verify_crc:       defw 0
package_crc:      defw 0
packed_source:    defw 0
remaining:        defs 3            ; u24 for verification, low word for I/O
requested:        defw 0
io_ptr:           defw 0
walk_left:        defs 3
; One staged block header, read as a unit: raw u16, packed u16, delta u16.
block_raw:        defw 0
block_packed:     defw 0
block_delta:      defw 0
sram_pos:         defs 3
sram_ram:         defw 0
sram_dir:         defb 0
sram_current:     defb 0
sram_reserved:    defb 0
; One byte per page the ROM hands back. The pages need not be contiguous.
sram_pages:       defs SRAM_PAGES
rom_result_af:    defw 0
rom_result_hl:    defw 0
rom_iff_state:    defb 0
source_fd:        defb 0
dest_fd:          defb 0
source_open:      defb 0
dest_open:        defb 0
replace_touched:  defb 0
replace_skip_commit: defb 0         ; the leftover was committed: no second CHMOD
entry_count:      defb 0
entries_left:     defb 0
entry_index:      defb 0
blocks_left:      defb 0
marker_seen:      defb 0
launcher_seen:    defb 0
name_left:        defb 0
error_code:       defb 0
error_stage:      defb 0
bar_pixels:       defb 0
bar_target:       defb 0
ui_nibble:        defb 0
fetch_pages:      defb 0
fetch_acc:        defb 0
package_version:  defs 3
name_buffer:      defs 16
version_scratch:  defs 7            ; "SPXV" plus the installed version
run_state_end:
