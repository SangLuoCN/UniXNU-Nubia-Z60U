// RAM10. The language delta is used once by PID 1 on the volatile COW volume.
static unsigned char nx10Preferences[NX10New];
static void nx10SeedLocale(proc_t p) {
    int enabled=0;
    if (proc_pid(p)!=1 || native_ufs_store_mode()!=2 ||
        !PE_parse_boot_argn("nx721j-cow-data",&enabled,sizeof(enabled)) || enabled!=1)return;
    struct Nx26MigrationContext c={p,vfs_context_current()};
    if (kauth_cred_getuid(vfs_context_ucred(c.vfs))!=0)return;
    size_t size=0;
    int status=nx26_migration_read(&c,NX10_PREF_PATH,nx10Preferences,sizeof(nx10Preferences),&size);
    unsigned step=1;
    if(!status && size==NX10New && nx10Digest(nx10Preferences,size,nx10NewHash))step=5;
    else if(!status) {
        step=2;
        if(!nx10Merge(nx10Preferences,size,sizeof(nx10Preferences)))status=EINVAL;
        if(!status) {
            step=3;
            status=nx26_migration_replace(&c,NX10_PREF_PATH,nx10Preferences,NX10New);
        }
        if(!status) {
            step=4;
            size=0;
            status=nx26_migration_read(&c,NX10_PREF_PATH,nx10Preferences,sizeof(nx10Preferences),&size);
            if(!status && (size!=NX10New || !nx10Digest(nx10Preferences,size,nx10NewHash)))status=EIO;
        }
    }
    bzero(nx10Preferences,sizeof(nx10Preferences));
    nx6_emit(0x1c0,status,step,size);
}

// Use the existing checked K80 display component on these three OS clients
// only, after final-path readback; never apply a generic basename rule.
static unsigned nx10UiRole(struct image_params *imgp) {
    if (!imgp || !imgp->ip_strings || zorn_metal_mount_status!=0) return 0;
    const char *path=imgp->ip_strings+strlen(EXECUTABLE_KEY);
    if (!strcmp(path,"/System/Library/CoreServices/SpringBoard.app/SpringBoard"))return 1;
    if (!strcmp(path,"/Applications/PosterBoard.app/PosterBoard"))return 2;
    if (!strcmp(path,"/System/Library/ExtensionKit/Extensions/MercuryPosterExtension.appex/MercuryPosterExtension"))return 3;
    return 0;
}
extern void nx10_service_exec(unsigned,int,int);
