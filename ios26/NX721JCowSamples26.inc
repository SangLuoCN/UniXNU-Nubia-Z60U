// SPDX-License-Identifier: BSD-2-Clause-Patent
// K80 23G90 lifecycle, framebuffer and fixed migration catalog observations.
#include "ZornSBLifecycle26.h"
#include "ZornFramebufferProgress26.h"
#include <sys/kauth.h>
#include <sys/proc.h>
#include "ZornMigrationCatalog26.h"
extern "C" uint64_t zorn26_backboard_framebuffer_unsupported(void);
static ZornMigrationCatalog26::Observations nxCowCatalog;
static kauth_listener_t nxCowListener;
extern "C" void nxDesktopCounters(uint64_t *);
extern "C" void nxDrawCounters(uint64_t *);
extern "C" volatile int32_t zorn_metal_mount_status;
static unsigned nxWallMask;
static int nxCowFileOp(kauth_cred_t,void *,kauth_action_t action,
                        uintptr_t,uintptr_t arg1,uintptr_t,uintptr_t) {
    const char *path=reinterpret_cast<const char *>(arg1);
    if(path && (action==KAUTH_FILEOP_OPEN || action==KAUTH_FILEOP_EXEC)) {
        const char *name=strrchr(path,'/');
        if (name) {
            ++name;
            unsigned bit=0;
            if (!strcmp(name,"RuntimeSnapshot-home.atx")) bit=1;
            else if (!strcmp(name,"RuntimeSnapshot-lock.atx")) bit=2;
            else if (!strcmp(name,"MercuryPosterExtension")) bit=4;
            else if (!strcmp(name,"CollectionsPoster")) bit=8;
            else if (!strcmp(name,"libzornposter26.dylib")) bit=16;
            else if (!strcmp(name,"RuntimeSnapshot-home.atx.-new")) bit=32;
            if(bit) __atomic_fetch_or(&nxWallMask,bit,__ATOMIC_RELAXED);
        }
    }
    if(action==KAUTH_FILEOP_EXEC) ZornMigrationCatalog26::recordExec(nxCowCatalog,path);
    if(action==KAUTH_FILEOP_OPEN) ZornMigrationCatalog26::recordOpen(nxCowCatalog,path,[](){
        char name[33]={};proc_selfname(name,sizeof(name));
        return !strcmp(name,"datamigrator") || !strcmp(name,"com.apple.datamigrator") ||
               !strcmp(name,"com.apple.migrationpluginwrapper") || !strcmp(name,"migrationpluginwrapper");
    });
    return KAUTH_RESULT_DEFER;
}
static void nxCowMonitor() {
    nxCowListener=kauth_listen_scope(KAUTH_SCOPE_FILEOP,nxCowFileOp,nullptr);
    nx6_emit(0x191,nxCowListener?0:1,0,0);
}
static void nxCowSample() {
    uint64_t io[5],frames[6];
    nxDesktopCounters(io);
    nxDrawCounters(frames);
    nx6_emit(0x19d,0,io[0],io[1]);
    nx6_emit(0x19e,0,io[3],io[4]);
    nx6_emit(0x19f,0,(frames[0]<<32)|frames[1],(frames[2]<<32)|frames[3]);
    nx6_emit(0x1a0,__atomic_load_n(&zorn_metal_mount_status,__ATOMIC_RELAXED),
             io[2],__atomic_load_n(&nxWallMask,__ATOMIC_RELAXED));
    nx6_emit(0x1a1,0,frames[4],frames[5]);
    const auto fb=zorn26_framebuffer_progress();
    nx6_emit(0x192,0,(uint64_t(fb.backboardOpens)<<32)|fb.backboardStarts,fb.backboardSwapEnds);
    nx6_emit(0x193,int(fb.firstSwapEndRaw),fb.firstFrameStages,
             (uint64_t(fb.firstSwapEndReturned)<<63)|zorn26_backboard_framebuffer_unsupported());
    for(unsigned i=0;i<2;++i) {
        ZornSBLifecycle26 life{};
        if(i)zorn26_pb_snapshot(&life);else zorn26_sb_snapshot(&life);
        uint64_t states=(uint64_t(life.activationState)<<16)|(life.spawnState<<8)|life.exitState;
        nx6_emit(0x194+i*2,life.spawnResult,(uint64_t(life.attempts)<<32)|uint32_t(life.pid),
                 (uint64_t(uint32_t(life.activationResult))<<32)|states);
        if(life.exitState==2)nx6_emit(0x195+i*2,life.exitStatus,life.exitNamespace,life.exitCode);
    }
    nx6_emit(0x198,0,__atomic_load_n(&nxCowCatalog.nativeManifests,__ATOMIC_ACQUIRE),
                     __atomic_load_n(&nxCowCatalog.nativeExecutables,__ATOMIC_ACQUIRE));
    nx6_emit(0x199,0,__atomic_load_n(&nxCowCatalog.manifests,__ATOMIC_ACQUIRE),
                     __atomic_load_n(&nxCowCatalog.executables,__ATOMIC_ACQUIRE));
    nx6_emit(0x19a,0,__atomic_load_n(&nxCowCatalog.services,__ATOMIC_ACQUIRE),0);
}
