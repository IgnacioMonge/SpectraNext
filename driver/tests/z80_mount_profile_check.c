/* Same caller for measuring native storage with/without the optional guard. */
#include "../spxf.h"
int main(void)
{
    return spxf_unlink("/CHECK");
}
