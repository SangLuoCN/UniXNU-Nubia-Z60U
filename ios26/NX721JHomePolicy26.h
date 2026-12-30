// SPDX-License-Identifier: BSD-2-Clause-Patent
#pragma once
namespace NXHome {
struct Policy { unsigned delay, count, interval; };
inline bool valid(const Policy &p) {
    return p.delay >= 10 && p.delay <= 600 && p.count <= 3 &&
        p.interval >= 5 && p.interval <= 120;
}
struct Pulse { int down, up; };
template <class Sender, class Sleep> Pulse pulse(Sender send, Sleep sleep) {
    int down=send(true);
    sleep(100);
    return {down,send(false)};
}
}
