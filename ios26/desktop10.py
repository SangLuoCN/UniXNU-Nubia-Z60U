"""RAM10 signed desktop component, boot-local locale and scene restart observations."""
import json,subprocess,re,shutil,sys,tempfile,runpy,struct
from pathlib import Path
from firmware26 import sha,require
from capture26 import swap
HERE=Path(__file__).resolve().parent
BASE=HERE.parents[2]
REF=BASE/'references/UniXNU-zorn'
KERNEL=BASE/'.local-build/nx26/kernel'
LIB='libzornposter26.dylib'
UTIL=BASE/'.local-build/nx26/UniXNU/scripts/trust-append-module.py'
ORIGINAL='3056421ae15175f80e71e405009f86abfdf8e246'
EXTRA=('NX721JUiPolicy10.h','NX721JLocale10.h','NX721JUiHooks10.inc','NX721JScene10.inc','NX721JMigration10.inc','NX721JMetalMount10.inc')

def stage_headers(d):
    for name in EXTRA[:4]:shutil.copyfile(HERE/name,d/name)
    # Extend only the exact migration writer, with checked content and ownership.
    s=(HERE/'NX721JMigration26.inc').read_text()
    s=swap(s,'    if (strcmp(path,nx26DmPath) && strcmp(path,nx26MigPath)) {','''    const bool language=!strcmp(path,NX10_PREF_PATH);
    if(language && (length!=NX10New || !nx10Digest(data,length,nx10NewHash)))return EINVAL;
    if (!language && strcmp(path,nx26DmPath) && strcmp(path,nx26MigPath)) {''')
    s=swap(s,'    if(length>4096)return EINVAL;', '    if(!language && length>4096)return EINVAL;')
    s=swap(s,'    error=vnode_getattr(vp,&va,c->vfs);','''    const bool localeFile=!strcmp(path,NX10_PREF_PATH);
    if (localeFile) {
        VATTR_WANTED(&va,va_uid);VATTR_WANTED(&va,va_gid);VATTR_WANTED(&va,va_nlink);
    }
    error=vnode_getattr(vp,&va,c->vfs);
    if (!error && localeFile && (!VATTR_IS_SUPPORTED(&va,va_uid) || va.va_uid!=501 ||
        !VATTR_IS_SUPPORTED(&va,va_gid) || va.va_gid!=501 ||
        !VATTR_IS_SUPPORTED(&va,va_nlink) || va.va_nlink!=1))error=EPERM;''')
    (d/EXTRA[4]).write_text('#include "NX721JUiPolicy10.h"\n'+s+'\n#include "NX721JUiHooks10.inc"\n')
    s=(HERE/'NX721JMetalMount26.inc').read_text()
    # Existing root global preferences contain exactly the three CA defaults.
    # Keep them, do not copy the mobile user's unrelated keys to root.
    i=s.index('const size_t ca_plist_len')
    j=s.index('"/private/var/root/Library/Preferences/.GlobalPreferences.plist"',i)
    s=s[:i]+'''static const char nx10_root_prefs[] =
            "<?xml version=\\"1.0\\" encoding=\\"UTF-8\\"?><plist version=\\"1.0\\"><dict>"
            "<key>CAEnableDeepFramebuffer</key><false/>"
            "<key>CAEnableFramebufferCompression</key><false/>"
            "<key>CAEnableIOSurfaceCompression</key><false/>"
            "<key>AppleLanguages</key><array><string>zh-Hans-CN</string><string>zh-Hans</string><string>en</string></array>"
            "<key>AppleLocale</key><string>zh_CN</string></dict></plist>";
        ''' +s[i:]
    s=swap(s,'(const unsigned char *)ca_plist, ca_plist_len, 0644, 0, 0);\n\t\t(void)zorn26_metal_write_file_owner(p, ctx,\n\t\t    "/private/var/root/Library/Preferences/backboardd.plist",',
           '(const unsigned char *)nx10_root_prefs, sizeof(nx10_root_prefs)-1, 0644, 0, 0);\n\t\t(void)zorn26_metal_write_file_owner(p, ctx,\n\t\t    "/private/var/root/Library/Preferences/backboardd.plist",')
    (d/EXTRA[5]).write_text(s)
    p=d/'NX721JCowSamples26.inc'
    text=swap(p.read_text(),'static void nxCowSample() {','#include "NX721JScene10.inc"\nstatic void nxCowSample() {')
    text=swap(text,'    const auto fb=zorn26_framebuffer_progress();','    const auto fb=zorn26_framebuffer_progress();\n    nx10UiSample(fb.pixelCopies);')
    text=swap(text,'            if(bit) __atomic_fetch_or', '''            else if(!strcmp(name,"RuntimeSnapshot-home.png"))bit=64;
            else if(!strcmp(name,"RuntimeSnapshot-lock.png"))bit=128;
            if(bit) __atomic_fetch_or''')
    p.write_text(text)

def edit(name,text):
    if name=='kern_exec':
        text=swap(text,'#include "NX721JMigration26.inc"','#include "NX721JMigration10.inc"')
        text=swap(text,'#include "NX721JMetalMount26.inc"','#include "NX721JMetalMount10.inc"')
        text=swap(text,'\t\tzorn26_metal_overlay_prepare(p);','\t\tnx10SeedLocale(p);\n\t\tzorn26_metal_overlay_prepare(p);')
        text=swap(text,'if (namelen == 11 && strncmp(name, "PosterBoard", 11) == 0) {','if (nx10UiRole(imgp)) {')
        text=swap(text,'    if (nx6_service) nx6_emit(0x121,error,nx6_service,0);','''    if (nx6_service) {
        nx6_emit(0x121,error,nx6_service,(uint32_t)proc_getpid(p));
        nx10_service_exec(nx6_service,proc_getpid(p),error);
    }''')
        # Match the existing 23G90 backboardd synchronisation policy on the
        # composition clients too, before QuartzCore starts on each exec.
        text=swap(text,'\tif (exec_inject_env(imgp, inject_env, sizeof(inject_env))) {','''    if (nx10UiRole(imgp)) {
        static const char nxUiSync[]="CA_DISABLE_ASYNCHRONOUS=1";
        if (imgp->ip_argspace >= new_ptr_size + sizeof(nxUiSync) &&
            !exec_add_user_string(imgp,CAST_USER_ADDR_T(nxUiSync),UIO_SYSSPACE,TRUE)) {
            imgp->ip_argspace-=new_ptr_size;
            imgp->ip_envc++;
        }
    }
    if (exec_inject_env(imgp, inject_env, sizeof(inject_env))) {''')
        import p0_26
        if p0_26.snapshot():
            a=text.index('    if (nx10UiRole(imgp)) {\n        static const char nxUiSync[]=')
            b=text.index('    if (exec_inject_env(imgp, inject_env, sizeof(inject_env))) {',a)
            text=text[:a]+text[b:]
    elif name=='kern_exit':
        t='    { os_reason_t sbReason=p->p_exit_reason;'
        text=swap(text,t,t+'''
      const char *nxname=proc_best_name(p);
      const unsigned nxkind=!nxname?0:!strcmp(nxname,"SpringBoard")?2:
          !strcmp(nxname,"backboardd")?3:!strcmp(nxname,"PosterBoard")?11:
          !strcmp(nxname,"SBRendererService")?13:!strcmp(nxname,"MercuryPosterExtension")?14:0;
      if(nxkind) {
          extern void nx6_emit(unsigned,int,uint64_t,uint64_t);
          nx6_emit(0x1c3,rv,((uint64_t)nxkind<<32)|(uint32_t)proc_getpid(p),
              sbReason==OS_REASON_NULL?0:((uint64_t)sbReason->osr_namespace<<32)|(uint32_t)sbReason->osr_code);
      }''')
    elif name=='sys_generic':
        t='\tzorn26_sb_capture_stderr(proc_uniqueid(p),fd,buf,nbyte,*retval,zornNativeError,flags);'
        text=swap(text,t,t+'''
    if(fd==2 && nbyte==16 && !zornNativeError && *retval==16) {
        const char *n=proc_best_name(p);
        unsigned role=!n?0:!strcmp(n,"SpringBoard")?1:!strcmp(n,"PosterBoard")?2:
            !strcmp(n,"MercuryPosterExtension")?3:0;
        uint32_t words[4];
        if(role && !copyin(buf,words,sizeof(words)) && words[0]==0x3031584e &&
           words[1]==0x55495042 && (words[2]>>16)==role && (words[2]&65535)<=9) {
            extern void nx6_emit(unsigned,int,uint64_t,uint64_t);
            nx6_emit(0x1c4,0,((uint64_t)words[2]<<32)|(uint32_t)proc_getpid(p),words[3]);
        }
    }''')
    import p0_26
    if name=='sys_generic' and p0_26.full_display():
        anchor='    if(fd==2 && nbyte==16 && !zornNativeError && *retval==16) {'
        text=swap(text,anchor,'''    if(fd==2 && nbyte==16 && !zornNativeError && *retval==16 &&
       !strcmp(proc_best_name(p),"SpringBoard")) {
        uint32_t words[4];
        if(!copyin(buf,words,sizeof(words)) && words[0]==0x3832584e && words[1]==0x55495042 &&
           (words[2]>>8)<=255 && (words[2]&255)<=15) {
            extern void nx6_emit(unsigned,int,uint64_t,uint64_t);
            nx6_emit(0x225,0,((uint64_t)words[2]<<32)|(uint32_t)proc_getpid(p),words[3]);
        }
    }
'''+anchor)
    return text

def metal_probe28(folder,tool):
    air=folder/'probe.air';lib=folder/'probe.metallib'
    subprocess.run(['xcrun','--sdk','iphoneos','metal','-target','air64-apple-ios26.0','-c',HERE/'NX721JMetalProbe28.metal','-o',air],check=True)
    subprocess.run(['xcrun','--sdk','iphoneos','metallib',air,'-o',lib],check=True)
    raw=lib.read_bytes()
    (folder/'NX721JMetalLibrary28.h').write_text('static const unsigned char nx28Library[]={'+','.join(str(v) for v in raw)+'};\n')
    obj=folder/'probe.o'
    subprocess.run([*tool,'-O2','-fblocks','-fobjc-arc','-Wall','-Wextra','-Werror','-Wno-unused-parameter',
        '-iquote',folder,'-c',HERE/'NX721JMetalProbe28.m','-o',obj],check=True)
    return obj,dict(inputs={n:sha(HERE/n) for n in ('NX721JMetalProbe28.m','NX721JMetalProbe28.metal')},
        reference=sha(REF/'native/ios26/userland/ZornMetalProbe193.mm'),library_sha256=sha(lib),
        cases=10,delay_seconds=150,normal_metal_api=True,on_screen=False,device_validated=False)

def identity(path):
    subprocess.run(['codesign','--verify','--strict',path],check=True)
    s=subprocess.check_output(['codesign','-d','--verbose=4',path],stderr=subprocess.STDOUT,text=True)
    require('Identifier=org.unixnu.zorn.posterinit' in s and 'Page size=4096' in s,'Poster component signature')
    h,=re.findall(r'^CDHash=([0-9a-f]{40})$',s,re.M)
    return h

def desktop_source():
    import p0_26
    return HERE/('NX721JStock27.m' if p0_26.poster_deferred() else 'NX721JStock26.m' if p0_26.poster_cache() else 'NX721JStock21.m' if p0_26.present() else 'NX721JDesktop10.m')

def bundle(report,dest,receipts):
    require(receipts['poster_init']==ORIGINAL,'Unexpected poster baseline')
    p=report/'desktop10'
    p.mkdir()
    lib=p/LIB
    k80=REF/'native/ios26/ZornPosterInit26.c'
    app=desktop_source()
    tool=['xcrun','--sdk','iphoneos','clang','-target','arm64e-apple-ios26.0']
    import p0_26
    probe=None
    with tempfile.TemporaryDirectory(dir=p) as tmp:
        tmp=Path(tmp)
        for inp,name,flags in [(k80,'k80.o',[]),(app,'ui.o',['-fobjc-arc','-Werror'])]:
            subprocess.run([*tool,'-O2','-fblocks','-Wall','-Wextra','-Wno-unused-parameter',*flags,'-c',inp,'-o',tmp/name],check=True)
        extra=[]
        if p0_26.full_display():
            obj,probe=metal_probe28(tmp,tool);extra=[obj,'-framework','Metal','-framework','IOSurface','-framework','IOKit']
        subprocess.run([*tool,'-dynamiclib' ,'-install_name','/System/Library/Extensions/NativeAdrenoMetal.bundle/'+LIB,
            tmp/'k80.o',tmp/'ui.o',*extra,'-lobjc','-framework','CoreFoundation','-framework','Foundation','-framework','UIKit',
            '-framework','CoreGraphics','-framework','QuartzCore','-o',lib],check=True)
    subprocess.run(['codesign','--force','--sign','-','--timestamp=none','--pagesize','4096',
                    '--identifier','org.unixnu.zorn.posterinit',lib],check=True)
    cd=identity(lib)
    require(cd!=ORIGINAL,'Unchanged UI plugin')
    orig=KERNEL/'poster-init/ZornPosterInitData.S'
    asm=p/orig.name
    asm.write_text(swap(orig.read_text(),str(KERNEL/'poster-init'/LIB),str(lib)))
    # Keep a fixed qualified slot per profile. RAM28 adds exactly three 16KiB
    # pages for the ordinary-API probe, checked by entry26. The padding
    # follows the end symbol and is never included in the signed library.
    reserved=0
    if app.name in ('NX721JStock21.m','NX721JStock26.m','NX721JStock27.m'):
        slot=130352 if p0_26.full_display() else 81200 if lib.stat().st_size<=81200 else 97584
        reserved=slot-lib.stat().st_size
        require(0<=reserved<16384 and asm.read_text().strip().endswith('_zorn_poster_dylib_end:'),
                'Stock UI component exceeds the RAM20 slot')
        if reserved:
            with asm.open('a') as out:out.write(f'\n    .space {reserved},0\n')
    obj=dest/'poster-init/ZornPosterInitData.o'
    subprocess.run([*tool,'-mkernel','-c','-x','assembler-with-cpp',asm,'-o',obj],check=True)
    require(lib.read_bytes() in obj.read_bytes(),'UI bundle object mismatch')
    r=dict(original_cdhash=ORIGINAL,cdhash=cd,bytes=lib.stat().st_size,sha256=sha(lib),object_sha256=sha(obj),
           reference_sha256=sha(k80),source_sha256=sha(app),builder=sha(Path(__file__)),signed=True,
           mobile_preference_verified_before_write=True,language='zh-Hans-CN',locale='zh_CN',device_tested=False)
    if probe:r['ordinary_metal_probe']=probe
    r['stock_poster_views']=app.name in ('NX721JStock21.m','NX721JStock26.m','NX721JStock27.m')
    r['verified_bad_cache_eviction']=app.name in ('NX721JStock26.m','NX721JStock27.m')
    if r['verified_bad_cache_eviction']:r['cache_guard_sha256']=sha(HERE/'NX721JPosterCache26.h')
    r['reserved_after_payload']=reserved
    r['cache_deferred_seconds']=60 if app.name=='NX721JStock27.m' else 0
    (report/'desktop10.json').write_text(json.dumps(r,indent=2)+'\n')
    (dest/'poster-init/trust.json').write_text(json.dumps(dict(cdhash=cd,bytes=r['bytes'],dylib=str(lib),object=str(obj))))
    receipts['poster_init']=cd

def check(report,old):
    r=json.loads((report/'desktop10.json').read_text())
    lib=report/'desktop10'/LIB
    require(old['poster_init']==r['original_cdhash']==ORIGINAL and r['cdhash']==identity(lib)
            and r['sha256']==sha(lib) and r['bytes']==lib.stat().st_size and r['builder']==sha(Path(__file__))
            and r['source_sha256']==sha(desktop_source())
            and r['reference_sha256']==sha(REF/'native/ios26/ZornPosterInit26.c'),'Desktop source/signature drift')
    if desktop_source().name in ('NX721JStock26.m','NX721JStock27.m'):
        require(r['verified_bad_cache_eviction'] and r['cache_guard_sha256']==sha(HERE/'NX721JPosterCache26.h'),'Cache guard drift')
    import p0_26
    if p0_26.full_display():
        require(r['ordinary_metal_probe']['inputs']=={n:sha(HERE/n) for n in ('NX721JMetalProbe28.m','NX721JMetalProbe28.metal')},
            'Ordinary Metal probe source drift')
    kernel=(report/'linked/kernel.macho').read_bytes()
    require(kernel.count(lib.read_bytes())==1 and (KERNEL/'poster-init'/LIB).read_bytes() not in kernel,
            'Stale or duplicate UI plugin')
    import p0_26
    require(b'zh_CN' in kernel and ('NX721J '+p0_26.PROFILE.get()+' CDC').encode() in kernel and (b'CA_DISABLE_ASYNCHRONOUS=1' in kernel)==(not p0_26.snapshot()),
            'Missing locale, UI or CDC integration')
    return dict(old,poster_init=r['cdhash'])

def cache(report,components,target):
    import package26
    source=report/'tc/original-static-23g90.bundle'
    require(sha(source)==package26.STATIC and len(components)==5 and len(set(components.values()))==5,
            'Unexpected signed base or component set')
    subprocess.run([sys.executable,'-B',UTIL,source,target,*components.values()],check=True)
    k=runpy.run_path(str(REF/'scripts/package-zorn-ios26-boot.py'))
    package26.check_cache(k,report,target,components)
    return target.read_bytes()
