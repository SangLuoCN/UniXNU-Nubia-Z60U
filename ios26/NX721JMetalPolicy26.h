// SPDX-License-Identifier: BSD-2-Clause-Patent
#pragma once
// 0: bind directly over an existing bundle; 1: add the bundle in a RAM-backed
// union view of Extensions. All errors except a genuinely absent node fail.
static inline int nx26_metal_mount_route(int lookup_error, int no_entry) {
    return lookup_error==0 ? 0 : lookup_error==no_entry ? 1 : -1;
}
static inline int nx26_metal_needs_turnip(unsigned long bytes) { return bytes!=0; }
