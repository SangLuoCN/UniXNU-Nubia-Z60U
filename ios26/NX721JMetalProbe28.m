// SPDX-License-Identifier: BSD-2-Clause-Patent
// Ordinary Metal API checks adapted from K80 ZornMetalProbe193.
// Runs once off the main thread. No selected wallpaper, layer or UI is replaced.
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <IOSurface/IOSurfaceRef.h>
#import <IOKit/IOKitLib.h>
#include <unistd.h>
#include <math.h>
#include "NX721JMetalLibrary28.h"
static NSMutableArray *nx28Held;
static void nx28Clear(void){if(nx28Held.count>3)[nx28Held removeObjectsInRange:NSMakeRange(3,nx28Held.count-3)];}
static void nx28Report(unsigned test,unsigned stage,unsigned value) {
    const uint32_t words[4]={0x3832584e,0x55495042,(test<<8)|stage,value};
    (void)write(2,words,sizeof(words));
}
static id<MTLTexture> nx28Texture(id<MTLDevice> device,MTLPixelFormat format,unsigned side,BOOL mip) {
    MTLTextureDescriptor *desc=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:format width:side height:side mipmapped:mip];
    desc.storageMode=MTLStorageModeShared;
    desc.usage=MTLTextureUsageShaderRead|MTLTextureUsageRenderTarget|MTLTextureUsagePixelFormatView;
    return [device newTextureWithDescriptor:desc];
}
static unsigned nx28Byte(double value) {return (unsigned)lrint(fmax(0,fmin(1,value))*255);}
static double nx28Encode(double x) {return x<=0.0031308?x*12.92:1.055*pow(x,1.0/2.4)-0.055;}
static double nx28Decode(double x) {return x<=0.04045?x/12.92:pow((x+0.055)/1.055,2.4);}
static BOOL nx28Case(id<MTLDevice> device,id<MTLLibrary> lib,id<MTLCommandQueue> queue,unsigned test) {
    nx28Report(test,1,0);
    const BOOL bgra=test==1 || test==8,srgb=test==6;
    const MTLPixelFormat format=srgb?MTLPixelFormatRGBA8Unorm_sRGB:bgra?MTLPixelFormatBGRA8Unorm:MTLPixelFormatRGBA8Unorm;
    unsigned mode=(test==2 || test==3 || test==7)?1:test==4?2:test==6?3:0;
    id<MTLTexture> target=nil,input=nil,multi=nil,second=nil;
    IOSurfaceRef surface=NULL;
    if(test==8){
        NSDictionary *properties=@{(__bridge NSString*)kIOSurfaceWidth:@32,(__bridge NSString*)kIOSurfaceHeight:@32,
            (__bridge NSString*)kIOSurfaceBytesPerElement:@4,(__bridge NSString*)kIOSurfaceBytesPerRow:@128,
            (__bridge NSString*)kIOSurfacePixelFormat:@(0x42475241)};
        surface=IOSurfaceCreate((__bridge CFDictionaryRef)properties);
        MTLTextureDescriptor *desc=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:format width:32 height:32 mipmapped:NO];
        desc.usage=MTLTextureUsageRenderTarget;desc.storageMode=MTLStorageModeShared;
        if(surface)target=[device newTextureWithDescriptor:desc iosurface:surface plane:0];
    }else target=nx28Texture(device,format,32,NO);
    if(!target){if(surface)CFRelease(surface);nx28Report(test,15,1);return YES;}
    if(surface){[nx28Held addObject:CFBridgingRelease(surface)];surface=(__bridge IOSurfaceRef)nx28Held.lastObject;}
    [nx28Held addObject:target];
    if(mode==1){
        input=nx28Texture(device,test==7?MTLPixelFormatRGBA8Unorm_sRGB:MTLPixelFormatRGBA8Unorm,32,test==3);
        if(!input){nx28Report(test,15,2);nx28Clear();return YES;}
        [nx28Held addObject:input];
        const unsigned side=test==3?16:32,level=test==3?1:0;
        uint8_t pixels[32*32*4];
        for(unsigned y=0;y<side;y++)for(unsigned x=0;x<side;x++){
            unsigned i=(y*side+x)*4;pixels[i]=nx28Byte(x/(double)(side-1));
            pixels[i+1]=nx28Byte(y/(double)(side-1));pixels[i+2]=64;pixels[i+3]=255;
        }
        [input replaceRegion:MTLRegionMake2D(0,0,side,side) mipmapLevel:level withBytes:pixels bytesPerRow:side*4];
        if(test==3){
            input=[input newTextureViewWithPixelFormat:MTLPixelFormatRGBA8Unorm textureType:MTLTextureType2D levels:NSMakeRange(1,1) slices:NSMakeRange(0,1)];
            if(!input){nx28Report(test,15,3);nx28Clear();return YES;}
            [nx28Held addObject:input];
        }
    }
    if(!input && test!=9){
        input=nx28Texture(device,MTLPixelFormatRGBA8Unorm,1,NO);
        if(!input){nx28Report(test,15,7);nx28Clear();return YES;}
        const uint32_t zero=0;[input replaceRegion:MTLRegionMake2D(0,0,1,1) mipmapLevel:0 withBytes:&zero bytesPerRow:4];
        [nx28Held addObject:input];
    }
    MTLRenderPipelineDescriptor *pd=[MTLRenderPipelineDescriptor new];
    pd.vertexFunction=[lib newFunctionWithName:@"nx28_vertex"];
    pd.fragmentFunction=[lib newFunctionWithName:test==9?@"nx28_pair":@"nx28_fragment"];
    pd.colorAttachments[0].pixelFormat=format;
    if(test==4){
        pd.colorAttachments[0].blendingEnabled=YES;
        pd.colorAttachments[0].sourceRGBBlendFactor=MTLBlendFactorOne;
        pd.colorAttachments[0].destinationRGBBlendFactor=MTLBlendFactorOneMinusSourceAlpha;
        pd.colorAttachments[0].sourceAlphaBlendFactor=MTLBlendFactorOne;
        pd.colorAttachments[0].destinationAlphaBlendFactor=MTLBlendFactorOneMinusSourceAlpha;
    }
    if(test==5){
        if(![device supportsTextureSampleCount:4]){nx28Report(test,14,4);nx28Clear();return YES;}
        pd.rasterSampleCount=4;
        MTLTextureDescriptor *md=[MTLTextureDescriptor new];
        md.textureType=MTLTextureType2DMultisample;md.pixelFormat=format;md.width=32;md.height=32;md.sampleCount=4;
        md.storageMode=MTLStorageModePrivate;md.usage=MTLTextureUsageRenderTarget;multi=[device newTextureWithDescriptor:md];
        if(!multi){nx28Report(test,15,4);nx28Clear();return YES;}
        [nx28Held addObject:multi];
    }
    if(test==9){
        pd.colorAttachments[1].pixelFormat=format;second=nx28Texture(device,format,32,NO);
        if(!second){nx28Report(test,15,5);nx28Clear();return YES;}
        [nx28Held addObject:second];
    }
    NSError *error=nil;id<MTLRenderPipelineState> pipeline=[device newRenderPipelineStateWithDescriptor:pd error:&error];
    if(!pipeline){nx28Report(test,15,0x10000u|((unsigned)error.code&65535));nx28Clear();return YES;}
    [nx28Held addObject:pipeline];nx28Report(test,2,0);
    MTLRenderPassDescriptor *pass=[MTLRenderPassDescriptor renderPassDescriptor];
    pass.colorAttachments[0].texture=multi?:target;pass.colorAttachments[0].resolveTexture=multi?target:nil;
    pass.colorAttachments[0].loadAction=MTLLoadActionClear;
    pass.colorAttachments[0].storeAction=multi?MTLStoreActionMultisampleResolve:MTLStoreActionStore;
    pass.colorAttachments[0].clearColor=MTLClearColorMake(0.125,0.25,0.5,1);
    if(second){pass.colorAttachments[1].texture=second;pass.colorAttachments[1].loadAction=MTLLoadActionClear;pass.colorAttachments[1].storeAction=MTLStoreActionStore;}
    id<MTLCommandBuffer> command=[queue commandBuffer];id<MTLRenderCommandEncoder> encoder=[command renderCommandEncoderWithDescriptor:pass];
    if(!command || !encoder){nx28Report(test,15,6);nx28Clear();return YES;}
    [nx28Held addObject:command];[encoder setRenderPipelineState:pipeline];
    [encoder setFragmentBytes:&mode length:sizeof(mode) atIndex:0];
    if(input)[encoder setFragmentTexture:input atIndex:0];
    [encoder drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];[encoder endEncoding];
    dispatch_semaphore_t completed=dispatch_semaphore_create(0);
    [command addCompletedHandler:^(id<MTLCommandBuffer> done){dispatch_semaphore_signal(completed);}];
    nx28Report(test,3,0);[command commit];
    if(dispatch_semaphore_wait(completed,dispatch_time(DISPATCH_TIME_NOW,5*NSEC_PER_SEC)) ||
       command.status!=MTLCommandBufferStatusCompleted){
        // Unknown in-flight ownership is retained. Stop this suite without
        // freeing its backing, retrying submission or blocking the UI thread.
        nx28Report(test,15,0x20000u|(unsigned)command.status);return NO;
    }
    nx28Report(test,4,0);
    uint8_t pixels[32*32*4];[target getBytes:pixels bytesPerRow:128 fromRegion:MTLRegionMake2D(0,0,32,32) mipmapLevel:0];
    unsigned bad=UINT32_MAX,worst=0,alias=0;
    for(unsigned y=0;y<32;y++)for(unsigned x=0;x<32;x++){
        double expected[4]={x/31.0,y/31.0,0.25,1};
        if(mode==1){unsigned side=test==3?16:32,xx=test==3?x/2:x,yy=test==3?y/2:y;
            expected[0]=nx28Byte(xx/(double)(side-1))/255.0;expected[1]=nx28Byte(yy/(double)(side-1))/255.0;expected[2]=64/255.0;
            if(test==7)for(unsigned c=0;c<3;c++)expected[c]=nx28Decode(expected[c]);
        }
        if(test==4){expected[0]=0.3125;expected[1]=0.25;expected[2]=0.25;}
        if(test==6){expected[0]=nx28Encode(0.25);expected[1]=nx28Encode(0.5);expected[2]=nx28Encode(0.75);}
        if(test==9){expected[0]=0.25;expected[1]=0.5;expected[2]=0.75;}
        for(unsigned c=0;c<4;c++){
            unsigned channel=bgra && c<3?2-c:c,index=(y*32+x)*4+channel,ref=nx28Byte(expected[c]);
            unsigned diff=abs((int)pixels[index]-(int)ref);if(diff>worst)worst=diff;if(diff>2 && bad==UINT32_MAX)bad=(y*32+x)*4+c;
        }
    }
    if(second){uint8_t other[4096];[second getBytes:other bytesPerRow:128 fromRegion:MTLRegionMake2D(0,0,32,32) mipmapLevel:0];
        for(unsigned i=0;i<4096;i++){const unsigned refs[4]={191,128,64,255};unsigned diff=abs((int)other[i]-(int)refs[i&3]);
            if(diff>worst)worst=diff;if(diff>2 && bad==UINT32_MAX)bad=4096+i;}
    }
    if(surface){uint32_t seed=0;const int locked=IOSurfaceLock(surface,kIOSurfaceLockReadOnly,&seed);
        if(locked)alias=UINT32_MAX;else{
            const uint8_t *mapped=IOSurfaceGetBaseAddress(surface);size_t pitch=IOSurfaceGetBytesPerRow(surface),bytes=IOSurfaceGetAllocSize(surface);
            if(!mapped || pitch<128 || bytes<pitch*32)alias=UINT32_MAX;
            else for(unsigned y=0;y<32;y++)for(unsigned x=0;x<128;x++)if(mapped[y*pitch+x]!=pixels[y*128+x])++alias;
            if(IOSurfaceUnlock(surface,kIOSurfaceLockReadOnly,&seed))alias=UINT32_MAX;
        }
    }
    nx28Report(test,5,bad);nx28Report(test,6,(worst<<16)|(alias>65535?65535:alias));
    nx28Clear();return YES;
}
static void nx28Probe(void) {
    @autoreleasepool{
        nx28Report(255,1,0);
        id<MTLDevice> device=MTLCreateSystemDefaultDevice();
        if(!device){nx28Report(255,15,1);return;}
        // K80 ordinary-device qualification compares registry identities.
        // A different device or a missing native service cannot qualify P0.
        io_service_t service=IOServiceGetMatchingService(kIOMainPortDefault,IOServiceMatching("ZornGen7AppIoService26"));
        uint64_t serviceID=0;
        const kern_return_t status=service?IORegistryEntryGetRegistryEntryID(service,&serviceID):KERN_FAILURE;
        if(service)IOObjectRelease(service);
        if(status!=KERN_SUCCESS || !serviceID || device.registryID!=serviceID){
            nx28Report(255,15,3);return;
        }
        nx28Report(255,2,1);
        dispatch_data_t data=dispatch_data_create(nx28Library,sizeof(nx28Library),dispatch_get_global_queue(QOS_CLASS_UTILITY,0),DISPATCH_DATA_DESTRUCTOR_DEFAULT);
        NSError *error=nil;id<MTLLibrary> lib=[device newLibraryWithData:data error:&error];
        id<MTLCommandQueue> queue=[device newCommandQueue];
        if(!lib || !queue){nx28Report(255,15,2);return;}
        nx28Held=[NSMutableArray new];[nx28Held addObjectsFromArray:@[device,lib,queue]];
        for(unsigned test=0;test<10;test++)if(!nx28Case(device,lib,queue,test))return;
        nx28Report(255,7,0);
    }
}
__attribute__((constructor)) static void nx28ScheduleProbe(void) {
    if(strcmp(getprogname()?:"","SpringBoard"))return;
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW,150*NSEC_PER_SEC),dispatch_get_global_queue(QOS_CLASS_UTILITY,0),^{nx28Probe();});
}
