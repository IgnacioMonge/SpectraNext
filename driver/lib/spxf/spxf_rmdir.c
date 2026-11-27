#include "spxf_members.h"

int16_t spxf_rmdir(const char *path) SPXN_FASTCALL
{
    return spxf_private_path_ixcall(path, ROM_RMDIR);
}
