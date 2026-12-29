// R9 diagnostic terminal. Preserve K80's PSCI route and watchdog programming.
// The terminal may have stopped the normal watchdog worker. Do not pet it here.
#pragma once
#include <stdint.h>
#define NX9_HOLD 8u
static inline uint64_t nx9_hold_ticks(unsigned reason,uint64_t hz,
                                     uint64_t entry,uint64_t now,uint64_t deadline)
{
    if (hz<1000000 || hz>1000000000 || now<entry || (deadline && now>=deadline)) return 0;
    uint64_t limit=hz*(reason==1 ? 20u : NX9_HOLD);
    if (now-entry>=limit) return 0;
    uint64_t ticks=limit-(now-entry);
    if (deadline && deadline-now<ticks) ticks=deadline-now;
    return ticks;
}

static inline const char *nx9_title(unsigned reason,unsigned bits)
{
    if (reason==1) return "NX R9: TIME LIMIT; RESET";
    if (reason!=2) return "NX R9: HALT; RESET <=8S";
    if ((bits&12u)==12u) return "NX R9: PANIC; RESET <=8S; AMFI MIXED";
    if (bits&8u) return "NX R9: PANIC; RESET <=8S; AMFI NOT FOUND";
    if (bits&4u) return "NX R9: PANIC; RESET <=8S; AMFI FOUND";
    if (bits&2u) return "NX R9: PANIC; RESET <=8S; AMFI LIST";
    if (bits&1u) return "NX R9: PANIC; RESET <=8S; AMFI REGISTER";
    return "NX R9: PANIC; RESET <=8S; AMFI N/A";
}
