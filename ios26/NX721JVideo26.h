// Firmware-owned portrait buffer. Only validate metadata; do not map or program DSI.
#pragma once
template <typename Video> static inline bool nx721jInheritedVideo(const Video &v) {
    return v.v_baseAddr && v.v_width == 1116 && v.v_height == 2480 && v.v_depth == 32 &&
           v.v_rowBytes == 4464 && (!v.v_length || v.v_length >= 4464UL * 2480UL);
}
