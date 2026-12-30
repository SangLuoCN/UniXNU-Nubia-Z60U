// SPDX-License-Identifier: BSD-2-Clause-Patent
// RAM10-only CPU desktop support for the built-in 23G90 display clients.
#import <UIKit/UIKit.h>
#import <QuartzCore/QuartzCore.h>
#import <objc/runtime.h>
#import <objc/message.h>
#import <mach-o/dyld.h>
#include <unistd.h>
#include <stdlib.h>

enum { Home=1, Posters=2, Mercury=3 };
static unsigned role;
static void report(unsigned event, unsigned value) {
    // Fixed numeric messages only. No image data, language strings or user text.
    const uint32_t message[4]={0x3031584e,0x55495042,role<<16|event,value};
    (void)write(2,message,sizeof(message));
}

// K90's 23G90 snapshot formats. Only substitute existing, ABI-compatible
// class methods; never touch a superclass's implementation.
static id pngDefault(id self,SEL cmd) {
    return ((id(*)(id,SEL))objc_msgSend)(self,sel_registerName("png"));
}
static id pngSized(id self,SEL cmd,NSInteger size,BOOL tiled) {return pngDefault(self,cmd);}
static bool objectResult(Method m,unsigned count){
    char type[8]={0};
    if(!m || method_getNumberOfArguments(m)!=count)return false;
    method_getReturnType(m,type,sizeof(type));
    return type[0]=='@';
}
static unsigned pngReady;
static void installPNG(const struct mach_header *unused,intptr_t slide) {
    if(!role || __atomic_load_n(&pngReady,__ATOMIC_ACQUIRE))return;
    Class c=objc_lookUpClass("PUIImageOnDiskFormat");
    if(!c)return;
    Method png=class_getClassMethod(c,sel_registerName("png"));
    Method a=class_getClassMethod(c,sel_registerName("defaultATX"));
    Method b=class_getClassMethod(c,sel_registerName("atxWithBlockSize:twiddling:"));
    if(!objectResult(png,2)||!objectResult(a,2)||!objectResult(b,4))return;
    char size[8]={0},flag[8]={0};
    method_getArgumentType(b,2,size,sizeof(size));method_getArgumentType(b,3,flag,sizeof(flag));
    if(!strchr("qQ",size[0])||!size[0]||!flag[0]||!strchr("Bc",flag[0]))return;
    if(__atomic_exchange_n(&pngReady,1u,__ATOMIC_ACQ_REL))return;
    Class meta=object_getClass(c);
    class_replaceMethod(meta,method_getName(a),(IMP)pngDefault,method_getTypeEncoding(a));
    class_replaceMethod(meta,method_getName(b),(IMP)pngSized,method_getTypeEncoding(b));
    report(2,1);
}

static UIImage *desktopImage(void) {
    static UIImage *image;
    if(image)return image;
    // One opaque RGB image, decoded from PNG without a CI/Metal renderer.
    const size_t w=402,h=874;
    CGColorSpaceRef rgb=CGColorSpaceCreateDeviceRGB();
    if(!rgb)return nil;
    CGContextRef c=CGBitmapContextCreate(NULL,w,h,8,w*4,rgb,(CGBitmapInfo)kCGImageAlphaNoneSkipLast);
    CGFloat colors[]={0.050,0.115,0.270,1, 0.085,0.363,0.61,1, 0.26,0.13,0.43,1};
    CGGradientRef grad=CGGradientCreateWithColorComponents(rgb,colors,NULL,3);
    CGColorSpaceRelease(rgb);
    if(!grad||!c){if(grad)CGGradientRelease(grad);if(c)CGContextRelease(c);return nil;}
    CGContextDrawLinearGradient(c,grad,CGPointMake(0,h),CGPointMake(w,0),0);
    CGGradientRelease(grad);
    CGImageRef cg=CGBitmapContextCreateImage(c);
    CGContextRelease(c);
    if(!cg)return nil;
    NSData *png=UIImagePNGRepresentation([UIImage imageWithCGImage:cg]);
    CGImageRelease(cg);
    if(png.length)image=[UIImage imageWithData:png scale:1];
    report(3,image?1:0);
    return image;
}

static char backingKey;
static void addBackground(UIView *view,BOOL metal) {
    if(![NSThread isMainThread] || !view.window || !view.superview)return;
    CGRect bounds=view.bounds;
    if(bounds.size.width<180 || bounds.size.height<300)return;
    UIImageView *bg=objc_getAssociatedObject(view,&backingKey);
    if(!bg) {
        UIImage *image=desktopImage();
        if(!image)return;
        bg=[[UIImageView alloc] initWithImage:image];
        bg.userInteractionEnabled=NO;
        bg.isAccessibilityElement=NO;
        bg.accessibilityElementsHidden=YES;
        bg.contentMode=UIViewContentModeScaleAspectFill;
        bg.clipsToBounds=YES;bg.opaque=YES;
        bg.autoresizingMask=UIViewAutoresizingFlexibleWidth|UIViewAutoresizingFlexibleHeight;
        objc_setAssociatedObject(view,&backingKey,bg,OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    }
    if(!CGRectEqualToRect(bg.frame,bounds))bg.frame=bounds;
    if(!bg.superview){
        // Never install a window or global overlay. The home image stays
        // behind icons. The extension image belongs only to its metal view.
        [view insertSubview:bg atIndex:0];
        report(4,metal?2:1);
    }
}

typedef void (*ViewMethod)(id,SEL);
static ViewMethod homeLayout,metalLayout;
static void layoutHome(UIView *view,SEL cmd) {
    homeLayout(view,cmd);addBackground(view,NO);
}
static void layoutMetal(UIView *view,SEL cmd) {
    metalLayout(view,cmd);addBackground(view,YES);
}
static bool bindView(Class c,ViewMethod *saved,IMP replacement){
    if(!c||![c isSubclassOfClass:UIView.class])return false;
    SEL sel=@selector(layoutSubviews);
    Method m=class_getInstanceMethod(c,sel);
    if(!m || method_getNumberOfArguments(m)!=2 || method_getTypeEncoding(m)[0]!='v')return false;
    *saved=(ViewMethod)method_getImplementation(m);
    class_replaceMethod(c,sel,replacement,method_getTypeEncoding(m));
    return true;
}
static void bindViews(void) {
    if(role==Home && !homeLayout) {
        if(bindView(NSClassFromString(@"SBHomeScreenView"),&homeLayout,(IMP)layoutHome)) report(5,1);
    }
    if(role==Mercury && !metalLayout) {
        Class c=NSClassFromString(@"MercuryPosterExtension.WallpaperMetalView");
        if(!c)c=objc_lookUpClass("_TtC22MercuryPosterExtension18WallpaperMetalView");
        if(bindView(c,&metalLayout,(IMP)layoutMetal)) report(5,2);
    }
}
// After an international-settings relaunch, let UIKit rebuild from its new
// scene. Do not reapply the initial locale or send a synthetic Home key.
static void refreshScene(unsigned cause) {
    if(role!=Home || ![NSThread isMainThread])return;
    bindViews();
    unsigned visible=0;
    for(UIScene *scene in UIApplication.sharedApplication.connectedScenes) {
        if(![scene isKindOfClass:UIWindowScene.class])continue;
        for(UIWindow *win in ((UIWindowScene *)scene).windows) {
            if(win.hidden || win.alpha<=0 || !win.rootViewController.isViewLoaded)continue;
            UIView *root=win.rootViewController.view;
            [root setNeedsLayout];[root setNeedsDisplay];
            ++visible;
        }
    }
    [CATransaction flush];
    report(6,(cause<<16)|MIN(visible,65535u));
}
static BOOL refreshPending;
static void requestRefresh(unsigned cause){
    if(refreshPending)return;
    refreshPending=YES;
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW,250*NSEC_PER_MSEC),dispatch_get_main_queue(),^{
        refreshScene(cause);refreshPending=NO;
    });
}
static void observeDesktop(void){
    bindViews();
    if(role!=Home)return;
    NSNotificationCenter *nc=NSNotificationCenter.defaultCenter;
    NSArray *names=@[UIApplicationDidFinishLaunchingNotification,UISceneDidActivateNotification,
                     NSCurrentLocaleDidChangeNotification,UIApplicationDidBecomeActiveNotification];
    for(unsigned i=0;i<names.count;i++){
        [nc addObserverForName:names[i] object:nil queue:NSOperationQueue.mainQueue usingBlock:^(NSNotification *notification){
            report(7,i+1);requestRefresh(i+1);
        }];
    }
    NSString *primary=NSLocale.preferredLanguages.firstObject;
    unsigned mask=([primary hasPrefix:@"zh-Hans"]?1u:0u)|
                  ([NSLocale.currentLocale.countryCode isEqualToString:@"CN"]?2u:0u);
    report(8,mask);
}
__attribute__((constructor)) static void nxDesktopStart(void){
    const char *name=getprogname();if(!name)return;
    if(!strcmp(name,"SpringBoard"))role=Home;
    else if(!strcmp(name,"PosterBoard"))role=Posters;
    else if(!strcmp(name,"MercuryPosterExtension"))role=Mercury;
    else return;
    report(1,1);
    _dyld_register_func_for_add_image(installPNG);
    dispatch_async(dispatch_get_main_queue(),^{@autoreleasepool{observeDesktop();}});
    for (unsigned i=0;i<4;i++) {
        unsigned delay=((unsigned[]){1,4,12,25})[i];
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW,delay*NSEC_PER_SEC),dispatch_get_main_queue(),^{
            @autoreleasepool {
                bindViews();
                if(role==Home)requestRefresh(16+delay);
                if(i==3)report(9,(__atomic_load_n(&pngReady,__ATOMIC_ACQUIRE)?1u:0u)|
                                    (homeLayout?2u:0u)|(metalLayout?4u:0u));
            }
        });
    }
}
