SECTION data_user
entry_ptr:        defw 0
marker_entry:     defw 0
header_size:      defw 0
expected_offset:  defw 0
entry_raw:        defw 0
entry_packed:     defw 0
entry_offset:     defw 0
entry_delta:      defw 0
expected_crc:     defw 0
packed_source:    defw 0
remaining:        defw 0
requested:        defw 0
io_ptr:           defw 0
rom_result_af:    defw 0
rom_result_hl:    defw 0
rom_iff_state:    defb 0
IF INSTALL_PACKAGE_SIZE > COPY_PRIMARY_SIZE
sram_ptr:         defw 0
sram_page_index:  defb 0
sram_current:     defb 0
sram_reserved:    defb 0
; One byte per page the ROM hands back. The pages need not be contiguous.
sram_pages:       defs SRAM_PAGES
ENDIF
source_fd:        defb 0
dest_fd:          defb 0
source_open:      defb 0
dest_open:        defb 0
replace_touched:  defb 0
temp_touched:     defb 0
entry_count:      defb 0
entries_left:     defb 0
entry_index:      defb 0
marker_seen:      defb 0
launcher_seen:    defb 0
name_left:        defb 0
error_code:       defb 0
error_stage:      defb 0
bar_pixels:       defb 0
bar_target:       defb 0
ui_nibble:        defb 0
package_version:  defs 3
name_buffer:      defs 16
; SPXI scratch: one 32-byte table record and one 7-byte SPXV marker.
entry_scratch:    defs 32
; The marker is consumed before local_files_current starts using this buffer.
defc version_scratch = entry_scratch
