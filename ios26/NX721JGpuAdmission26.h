// SPDX-License-Identifier: BSD-2-Clause-Patent
#pragma once
// Allow userspace logging to start before the opt-in preparation attempt.
constexpr unsigned NX721JGpuPreparationDelayMs26 = 120000;
// Configuration admission only. Never represents clocks, PAS, DMA or GPU ready.
// The signed native root is required. Its built-in selector is not evidence
// of a second storage owner; the caller must also verify the staged live owner.
inline bool nx721jGpuPreparationSelected(unsigned requested, unsigned nativeRoot,
                                         unsigned ownedClocks) {
    return requested==1 && nativeRoot==1 && ownedClocks==1;
}
