// SPDX-License-Identifier: BSD-2-Clause-Patent
#pragma once
#include <stdint.h>
#include "ZornTouchTypes.h"

namespace NXTouchLayout26 {
struct Geometry { uint32_t width, height, panelWidth, panelHeight; };
inline bool valid(const Geometry &g) {
    return g.width && g.height && g.panelWidth && g.panelHeight &&
        g.width <= 16384 && g.height <= 16384 && g.panelWidth <= 16384 && g.panelHeight <= 16384;
}
// Invert height-fill/centred-crop in normalized HID space. Both coordinates
// share the height-derived display scale; vertical position is unchanged.
inline bool heightFill(ZornContacts::Frame &frame, const Geometry &g) {
    if (!valid(g) || frame.count > 10) return false;
    ZornContacts::Frame result = frame;
    const int64_t numerator = int64_t(g.panelWidth) * g.height;
    const int64_t denominator = int64_t(g.width) * g.panelHeight;
    for (unsigned i = 0; i < frame.count; ++i) {
        const auto &p = frame.points[i];
        if (p.x > 32767 || p.y > 32767) return false;
        int64_t x = int64_t(32767) * denominator + (int64_t(2) * p.x - 32767) * numerator;
        x = x <= 0 ? 0 : (x + denominator) / (2 * denominator);
        result.points[i].x = uint16_t(x > 32767 ? 32767 : x);
    }
    frame = result;
    return true;
}
}
