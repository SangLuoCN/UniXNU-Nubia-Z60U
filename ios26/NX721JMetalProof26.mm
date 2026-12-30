// SPDX-License-Identifier: MIT
// Adapted from UniXNU-zorn ZornMetalProbe193.mm. Run in a separate test client.
// A native device, completed commands and pixel agreement are distinct tests.
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <IOSurface/IOSurfaceRef.h>
#import <CoreVideo/CVPixelBuffer.h>
#include <array>
#include <cstdio>
#include <cstring>
#include <cstdlib>
#include <unistd.h>

namespace {
constexpr unsigned side=32, row=side*4;
struct Slot {
    IOSurfaceRef surface=nullptr;
    id<MTLTexture> texture=nil;
    ~Slot(){ if(surface)CFRelease(surface); }
    bool create(id<MTLDevice> device) {
        NSDictionary *properties=@{(__bridge NSString *)kIOSurfaceWidth:@(side),
          (__bridge NSString *)kIOSurfaceHeight:@(side),
          (__bridge NSString *)kIOSurfacePixelFormat:@(kCVPixelFormatType_32RGBA),
          (__bridge NSString *)kIOSurfaceBytesPerElement:@4,
          (__bridge NSString *)kIOSurfaceBytesPerRow:@(row)};
        surface=IOSurfaceCreate((__bridge CFDictionaryRef)properties);
        if(!surface)return false;
        auto d=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA8Unorm
              width:side height:side mipmapped:NO];
        d.usage=MTLTextureUsageRenderTarget;
        d.storageMode=MTLStorageModeShared;
        texture=[device newTextureWithDescriptor:d iosurface:surface plane:0];
        return texture && texture.iosurface && IOSurfaceGetID(texture.iosurface)==IOSurfaceGetID(surface)
            && !texture.iosurfacePlane;
    }
    bool access(bool verify, unsigned iteration) {
        std::array<uint8_t,side*row> gpu{};
        if(verify)[texture getBytes:gpu.data() bytesPerRow:row fromRegion:MTLRegionMake2D(0,0,side,side) mipmapLevel:0];
        const auto options=verify?kIOSurfaceLockReadOnly:IOSurfaceLockOptions(0);
        if(IOSurfaceLock(surface,options,nullptr))return false;
        auto base=static_cast<uint8_t *>(IOSurfaceGetBaseAddress(surface));
        auto pitch=IOSurfaceGetBytesPerRow(surface);
        bool ok=base && pitch>=row && pitch<=IOSurfaceGetAllocSize(surface)/side;
        for(unsigned y=0;ok && y<side;++y){
            auto ptr=base+y*pitch;
            if(!verify){std::memset(ptr,int(0x40+iteration),row);continue;}
            ok=!std::memcmp(ptr,gpu.data()+row*y,row);
            for(unsigned x=0;ok && x<side;x++){
                bool odd=((x/8)^(y/8))&1;
                ok=ptr[x*4]==(odd?255:0) && ptr[x*4+1]==(odd?0:255)
                   && ptr[x*4+2]==(odd?255:0) && ptr[x*4+3]==255;
            }
        }
        return !IOSurfaceUnlock(surface,options,nullptr) && ok;
    }
};
int probe(NSString *path) {
    auto device=MTLCreateSystemDefaultDevice();
    if(!device || !device.registryID)return 2;
    fprintf(stderr,"NXMETAL device=%s registry=%llu\n",device.name.UTF8String,
            (unsigned long long)device.registryID);
    NSError *error=nil;
    auto library=[device newLibraryWithURL:[NSURL fileURLWithPath:path] error:&error];
    if(!library)return 3;
    auto d=[MTLRenderPipelineDescriptor new];
    d.vertexFunction=[library newFunctionWithName:@"zorn193_vertex"];
    d.fragmentFunction=[library newFunctionWithName:@"zorn193_fragment"];
    if(!d.vertexFunction || !d.fragmentFunction)return 4;
    d.colorAttachments[0].pixelFormat=MTLPixelFormatRGBA8Unorm;
    auto pipeline=[device newRenderPipelineStateWithDescriptor:d error:&error];
    if(!pipeline)return 5;
    id<MTLCommandQueue> queues[2]={[device newCommandQueue],[device newCommandQueue]};
    if(!queues[0] || !queues[1])return 6;
    Slot slots[3];
    for(auto &s:slots)if(!s.create(device))return 7;
    for(unsigned i=0;i<12;i++) @autoreleasepool {
        auto &s=slots[i%3];
        if(!s.access(false,i))return 8;
        auto cmd=[queues[i%2] commandBuffer];
        auto pass=[MTLRenderPassDescriptor renderPassDescriptor];
        pass.colorAttachments[0].texture=s.texture;
        pass.colorAttachments[0].loadAction=MTLLoadActionClear;
        pass.colorAttachments[0].clearColor=MTLClearColorMake(1,0,0,1);
        pass.colorAttachments[0].storeAction=MTLStoreActionStore;
        auto enc=[cmd renderCommandEncoderWithDescriptor:pass];
        if(!cmd || !enc)return 9;
        [enc setRenderPipelineState:pipeline];
        [enc drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
        [enc endEncoding];
        dispatch_semaphore_t done=dispatch_semaphore_create(0);
        [cmd addCompletedHandler:^(id<MTLCommandBuffer>){dispatch_semaphore_signal(done);}];
        [cmd commit];
        if(dispatch_semaphore_wait(done,dispatch_time(DISPATCH_TIME_NOW,5*NSEC_PER_SEC)))return 10;
        if(cmd.status!=MTLCommandBufferStatusCompleted || cmd.error)return 11;
        if(!s.access(true,i))return 12;
        printf("NXMETAL pass=%u queue=%u slot=%u matched=1024\n",i,i%2,i%3);
    }
    return 0;
}
}
int main(int argc,const char **argv){
    if(argc!=2)return 1;
    @autoreleasepool {
        int rc=probe([NSString stringWithUTF8String:argv[1]]);
        fprintf(stderr,"NXMETAL result=%d\n",rc);
        return rc;
    }
}
