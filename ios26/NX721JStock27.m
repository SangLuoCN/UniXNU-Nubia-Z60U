// SPDX-License-Identifier: BSD-2-Clause-Patent
// Original K80 poster initialization plus hash-qualified invalid snapshot eviction.
// Original system wallpaper content and formats remain selected by PosterBoard.
#include "NX721JPosterCache26.h"
#import <UIKit/UIKit.h>
#import <QuartzCore/QuartzCore.h>
#include <unistd.h>
#include <stdlib.h>

enum { Home=1, Posters=2, Mercury=3 };
static unsigned role;
static void report(unsigned event, unsigned value) {
    // Fixed numeric messages only. No image data, language strings or user text.
    const uint32_t message[4]={0x3031584e,0x55495042,role<<16|event,value};
    (void)write(2,message,sizeof(message));
}

// After an international-settings relaunch, let UIKit rebuild from its new
// scene. Do not reapply the initial locale or send a synthetic Home key.
static void refreshScene(unsigned cause) {
    if(role!=Home || ![NSThread isMainThread])return;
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
static void nx26InvalidateSnapshots(void) {
    static const char *paths[]={
        "/private/var/mobile/Library/Application Support/PRBPosterExtensionDataStore/61/Extensions/com.apple.MercuryPoster/configurations/E791E4D6-4E83-45AB-BBF5-75648D116758/versions/0/RuntimeSnapshot-home.atx",
        "/private/var/mobile/Library/Application Support/PRBPosterExtensionDataStore/61/Extensions/com.apple.MercuryPoster/configurations/E791E4D6-4E83-45AB-BBF5-75648D116758/versions/0/RuntimeSnapshot-lock.atx",
        "/private/var/mobile/Library/Application Support/PRBPosterExtensionDataStore/61/Extensions/com.apple.MercuryPoster/configurations/E791E4D6-4E83-45AB-BBF5-75648D116758/versions/0/RuntimeSnapshot-home.atx.-new",
        "/private/var/mobile/Library/Application Support/PRBPosterExtensionDataStore/61/Extensions/com.apple.MercuryPoster/configurations/E791E4D6-4E83-45AB-BBF5-75648D116758/versions/0/RuntimeSnapshot-lock.atx.-new"
    };
    unsigned removed=0,failed=0;
    for(unsigned i=0;i<4;i++){
        int rc=nx26ForgetBadSnapshot(paths[i]);
        if(rc==1)removed|=1u<<i;
        if(rc<0)failed|=1u<<i;
    }
    report(9,0x26000000u|(failed<<4)|removed);
}
__attribute__((constructor)) static void nxDesktopStart(void){
    const char *name=getprogname();if(!name)return;
    if(!strcmp(name,"SpringBoard"))role=Home;
    else if(!strcmp(name,"PosterBoard"))role=Posters;
    else if(!strcmp(name,"MercuryPosterExtension"))role=Mercury;
    else return;
    report(1,1);
    if(role==Posters){
        report(9,0x27010000u);
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW,60*NSEC_PER_SEC),dispatch_get_global_queue(QOS_CLASS_UTILITY,0),^{
            report(9,0x27020000u);
            nx26InvalidateSnapshots();
        });
    }
    dispatch_async(dispatch_get_main_queue(),^{@autoreleasepool{observeDesktop();}});
}
