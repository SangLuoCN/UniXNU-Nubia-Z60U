#include "NX721JGoodix26.h"
#include "NX721JTouchLayout26.h"
#include "NX721JVideo26.h"
#include "ZornFt3683Trace313.h"
#include <cassert>
#include <cstdio>
#include <cstring>
using namespace NXGoodix;

static void put16(uint8_t *p, unsigned value) {
    p[0] = value;
    p[1] = value >> 8;
}
static void seal(uint8_t *p, unsigned n) {
    unsigned sum = 0;
    for (unsigned i = 0; i < n - 2; ++i)
        sum += p[i];
    put16(p + n - 2, sum);
}
struct Bus {
    uint8_t version[28]{}, info[132]{}, event[90]{};
    bool failAck = false;
    unsigned acks = 0;
    Bus() {
        memcpy(version + 10, "9916R", 5);
        seal(version, sizeof(version));
        put16(info, sizeof(info));
        info[32] = 2;
        info[37] = 1;
        uint8_t *m = info + 43;
        put16(m + 44, 0x2050);
        m[46] = 1;
        put16(m + 48, 8);
        put16(m + 50, 8);
        seal(info, sizeof(info));
    }
    void report(unsigned count) {
        memset(event, 0, sizeof(event));
        event[0] = 0x80;
        event[2] = count;
        seal(event, 8);
        for (unsigned i = 0; i < count; i++) {
            auto *p = event + 8 + i * 8;
            p[0] = i << 4;
            put16(p + 2, i * 111);
            put16(p + 4, i * 225);
            put16(p + 6, 64);
        }
        if (count) seal(event + 8, 8 * count + 2);
    }
    bool transfer(const uint8_t *tx, uint8_t *rx, size_t n) {
        uint32_t addr = (uint32_t(tx[1]) << 24) | (tx[2] << 16) | (tx[3] << 8) | tx[4];
        if (tx[0] == 0xf0) {
            assert(addr == 0x12050 && !rx && n == 6 && tx[5] == 0);
            if (failAck) return false;
            acks++;
            return true;
        }
        assert(tx[0] == 0xf1 && tx[5] == 255 && tx[6] == 255 && tx[7] == 255 && n >= 8);
        const uint8_t *src = nullptr;
        n -= 8;
        if (addr == 0x10014 && n == 28) src = version;
        if (addr == 0x10070 && (n == 2 || n == sizeof(info))) src = info;
        if (addr == 0x12050 && n == 26) src = event;
        if (addr == 0x12050 + 26 && n <= 64) src = event + 26;
        assert(src);
        memcpy(rx + 8, src, n);
        return true;
    }
};
int main() {
    // The example sensor bounds are test vectors, not device defaults.
    Panel p{1115, 2479, false, false, false};
    ZornFt3683Trace313::Trace trace{};
    uint32_t sample[12]{};
    assert(!trace.snapshot(sample));
    Bus bus;
    Reader r{};
    ZornContacts::Frame frame{};
    assert(r.probe(bus) && r.address == 0x12050);
    for (unsigned i = 0; i <= 10; i++) {
        bus.report(i);
        assert(r.poll(bus, p, frame) == Result::Frame && frame.count == i);
        if (i) assert(frame.points[i - 1].id == i - 1);
    }
    assert(bus.acks == 11);
    trace.poll(true, &frame, true);
    assert(trace.snapshot(sample) && sample[5] == 10 && sample[7] == 0);
    trace.poll(false, nullptr, false);
    assert(trace.snapshot(sample) && sample[5] == 10 && sample[7] == 0);
    assert(decode(bus.event, 89, p, frame) == Result::Invalid && frame.count == 10);
    bus.report(0);
    assert(r.poll(bus, p, frame) == Result::Frame && !frame.count);
    trace.poll(true, &frame, true);
    assert(trace.snapshot(sample) && sample[7] == 10);
    bus.report(1);
    put16(bus.event + 10, 1115);
    put16(bus.event + 12, 2479);
    seal(bus.event + 8, 10);
    assert(r.poll(bus, p, frame) == Result::Frame && frame.count == 1);
    assert(frame.points[0].x == 32767 && frame.points[0].y == 32767);
    bus.report(2);
    bus.event[16] = 0;
    seal(bus.event + 8, 18);
    assert(r.poll(bus, p, frame) == Result::Invalid && frame.count == 1);
    bus.report(2);
    bus.event[12] ^= 1;
    assert(r.poll(bus, p, frame) == Result::Invalid);
    bus.report(2);
    bus.event[6] ^= 1;
    assert(r.poll(bus, p, frame) == Result::Invalid);
    bus.report(2);
    bus.event[8] = 3;
    seal(bus.event + 8, 18);
    assert(r.poll(bus, p, frame) == Result::Frame && frame.count == 1 && frame.points[0].id == 1);
    assert(r.lastInfo.reported == 2 && r.lastInfo.skippedStylus == 1 && r.lastInfo.types == 9);
    bus.report(1);
    put16(bus.event + 10, 1116);
    seal(bus.event + 8, 10);
    assert(r.poll(bus, p, frame) == Result::Invalid);
    bus.report(0);
    bus.failAck = true;
    const unsigned beforeAck=bus.acks;
    assert(r.poll(bus, p, frame) == Result::Transport && frame.count == 1 && bus.acks == beforeAck);
    assert(!r.lastInfo.reported && !r.lastInfo.types);
    bus.failAck=false;
    // NX769J/Linux use the contact nibble, not "any nonzero means bad frame".
    for(unsigned type=0;type<16;++type){
        bus.report(1);bus.event[8]=uint8_t(type);seal(bus.event+8,10);
        unsigned ack=bus.acks;
        assert(r.poll(bus,p,frame)==Result::Frame && bus.acks==ack+1);
        assert(frame.count==((type==1 || type==3)?0:1));
        assert(r.lastInfo.types==(1u<<type));
        trace.poll(true,&frame,true);
    }
    bus.report(3);bus.event[8]=1;bus.event[16]=0x12;bus.event[24]=0x23;seal(bus.event+8,26);
    assert(r.poll(bus,p,frame)==Result::Frame && frame.count==1 && frame.points[0].id==1);
    assert(r.lastInfo.reported==3 && r.lastInfo.skippedStylus==2);
    // A stylus-only frame is a genuine empty finger frame: release old fingers.
    bus.report(1);bus.event[8]=3;seal(bus.event+8,10);
    assert(r.poll(bus,p,frame)==Result::Frame && frame.count==0);
    trace.poll(true,&frame,true);
    // Duplicate IDs remain invalid, including a stylus followed by a finger.
    bus.report(2);bus.event[8]=1;bus.event[16]=2;seal(bus.event+8,18);
    assert(r.poll(bus,p,frame)==Result::Invalid && frame.count==0);
    bus.info[32] = 255;
    seal(bus.info, sizeof(bus.info));
    assert(!r.probe(bus) && !r.address);
    Bus wrong;
    wrong.version[10] = '8';
    seal(wrong.version, sizeof(wrong.version));
    assert(!r.probe(wrong));
    for (size_t n = 0; n < sizeof(bus.info); n++) {
        uint32_t addr = 0;
        assert(!eventAddress(bus.info, n, addr));
    }
    struct Video {
        unsigned long v_baseAddr, v_width, v_height, v_depth, v_rowBytes, v_length;
    };
    Video v{0xe3940000, 1116, 2480, 32, 4464, 0};
    assert(nx721jInheritedVideo(v));
    v.v_length = 1;
    assert(!nx721jInheritedVideo(v));
    v.v_length = 0;
    v.v_width = 1440;
    assert(!nx721jInheritedVideo(v));
    using NXTouchLayout26::Geometry;
    constexpr Geometry geometry{1206,2622,1116,2480};
    uint16_t last=0;
    for(unsigned x=0;x<=32767;++x){
        ZornContacts::Frame f{};f.count=1;f.points[0]={uint16_t(x),12345,1,0};
        assert(NXTouchLayout26::heightFill(f,geometry));
        assert(f.points[0].x>=last && f.points[0].y==12345);last=f.points[0].x;
        const double canvas=double(f.points[0].x)*1206/32767;
        const double panel=canvas*2480/2622+(1116.-1206.*2480/2622)/2;
        double error=panel-double(x)*1116/32767;if(error<0)error=-error;
        assert(error<0.04);
        ZornContacts::Frame mirror{};mirror.count=1;mirror.points[0]={uint16_t(32767-x),0,1,0};
        assert(NXTouchLayout26::heightFill(mirror,geometry));
        assert(unsigned(f.points[0].x)+mirror.points[0].x==32767);
    }
    ZornContacts::Frame invalid{};invalid.count=1;invalid.points[0]={40000,0,1,0};
    assert(!NXTouchLayout26::heightFill(invalid,geometry) && invalid.points[0].x==40000);
    assert(!NXTouchLayout26::heightFill(invalid,Geometry{1206,0,1116,2480}));
    puts("PASS Berlin-D SPI, 0..10 contacts, split frame, release, corrupt frame, failed ACK, panel "
         "bounds; NX769J contact types/stylus release; 32768 crop inverse samples");
}
