// SPDX-License-Identifier: BSD-2-Clause-Patent
#pragma once
#include <stdint.h>
#include <stdbool.h>
// A host may assert DTR in SetCommState before clearing its receive FIFO.
// Never advance a frame or start a bulk transfer during that transition.
typedef struct {uint64_t since;bool high;} Nx10Dtr;
static inline bool nx10_dtr_ready(Nx10Dtr *d,bool configured,bool dtr,uint64_t now,uint64_t settle) {
    if(!configured || !dtr) { d->high=false;d->since=0;return false; }
    if(!d->high || now<d->since) {d->high=true;d->since=now;return false;}
    return now-d->since>=settle;
}
