#include <stdio.h>
#include "spxn.h"

int main(void)
{
    if (spxn_detect() == 1) {
        puts("Spectranext detected");
        return 0;
    }
    puts("Spectranext cartridge required");
    return 1;
}
