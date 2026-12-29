// NX721J R8. Included just after XNU's vn_chown_internal. No new syscall,
// raw block writer, UID mapping or permission override. PID 1's credentials
// and the ordinary MAC/VFS authorization path are used for the single inode.
extern void nx6_emit(unsigned, int, uint64_t, uint64_t);
extern unsigned native_ufs_store_mode(void);
extern unsigned native_ufs_store_gpt_check(void);
extern bool zorn26_platform_recovery_ready(void);
extern uint64_t zorn26_platform_trial_remaining_us(void);
extern volatile uint32_t native_ram_block_ready, native_data_persist_state;
extern volatile uint64_t native_ram_block_bytes;
extern uint8_t native_ram_block_seed_sha256[32];

static int
nx8_data_identity(mount_t mp, vfs_context_t ctx)
{
    static const uint8_t id[16] = {
        0x86,0x2d,0x80,0x79,0xd6,0xdb,0x31,0x25,0xbe,0xdc,0x44,0x8c,0xc4,0x9a,0x14,0x0a
    };
    static const uint8_t seed[32] = {
        0xdd,0xa7,0x4a,0xda,0x6c,0xe4,0xd0,0xe9,0x43,0x71,0x08,0x1f,0x5c,0xa7,0xcc,0x5e,
        0xda,0x76,0x1b,0xd3,0x11,0x8d,0x65,0x5d,0x72,0x99,0x32,0x65,0x9a,0x48,0xf3,0x04
    };
    if (!mp || (vfs_flags(mp) & (MNT_RDONLY | MNT_IGNORE_OWNERSHIP | MNT_ROOTFS)) ||
        strcmp(vfs_statfs(mp)->f_fstypename,"hfs") ||
        strcmp(vfs_statfs(mp)->f_mntonname,"/private/var") ||
        native_ufs_store_mode()!=2 ||
        !__atomic_load_n(&native_ram_block_ready,__ATOMIC_ACQUIRE) ||
        native_ram_block_bytes != (UINT64_C(4)<<30) || native_data_persist_state!=2 ||
        memcmp(native_ram_block_seed_sha256,seed,sizeof(seed))) return EXDEV;
    struct vfs_attr vol;
    VFSATTR_INIT(&vol);
    VFSATTR_WANTED(&vol,f_uuid);
    int err=vfs_getattr(mp,&vol,ctx);
    if (err) return err;
    if (!VFSATTR_IS_SUPPORTED(&vol,f_uuid) || memcmp(vol.f_uuid,id,sizeof(id))) return EXDEV;
    if (native_ufs_store_gpt_check()) return EIO;
    return 0;
}

static int
nx8_root_attrs(vnode_t vp, mount_t mp, vfs_context_t ctx, unsigned code, bool *correct)
{
    if (vnode_mount(vp)!=mp || !vnode_isvroot(vp) || vnode_vtype(vp)!=VDIR) return EXDEV;
    struct vnode_attr va;
    VATTR_INIT(&va);
    VATTR_WANTED(&va,va_uid); VATTR_WANTED(&va,va_gid);
    VATTR_WANTED(&va,va_mode); VATTR_WANTED(&va,va_fileid);
    int err=vnode_getattr(vp,&va,ctx);
    if (err) return err;
    if (!VATTR_IS_SUPPORTED(&va,va_uid) || !VATTR_IS_SUPPORTED(&va,va_gid) ||
        !VATTR_IS_SUPPORTED(&va,va_mode) || !VATTR_IS_SUPPORTED(&va,va_fileid)) return ENOTSUP;
    *correct=va.va_uid==0 && va.va_gid==0;
    if (va.va_fileid!=2 || (va.va_mode & 07777)!=0755 ||
        (!*correct && (va.va_uid!=501 || va.va_gid!=20))) err=EINVAL;
    if (code==0x144 && !*correct) err=EIO;
    nx6_emit(code,err,((uint64_t)va.va_uid<<32)|va.va_gid,va.va_mode);
    return err;
}

int nx8_prepare_var_owner(proc_t);
int
nx8_prepare_var_owner(proc_t p)
{
    static unsigned attempted;
    const int flags=VNODE_LOOKUP_NOFOLLOW|VNODE_LOOKUP_NOFOLLOW_ANY;
    vfs_context_t ctx=vfs_context_current();
    if (!ctx || proc_pid(p)!=1 || vfs_context_proc(ctx)!=p ||
        kauth_cred_getuid(vfs_context_ucred(ctx))!=0 || !zorn26_platform_recovery_ready()) return EPERM;
    vnode_t vp=NULLVP, marker=NULLVP;
    mount_t mp=NULL;
    bool retained=false, correct=false;
    unsigned step=1;
    int error=vnode_lookup("/private/var",flags,&vp,ctx);
    if (error) goto done;
    mp=vnode_mount(vp);
    if (!mp || !vnode_isvroot(vp) || mount_iterref(mp,0)) {error=EBUSY;goto done;}
    retained=true;
    step=2;
    error=nx8_data_identity(mp,ctx);
    if (error) goto done;
    step=3;
    error=vnode_lookupat("db/.zorn26-staged-apps-23G90",flags|VNODE_LOOKUP_NOCROSSMOUNT,&marker,ctx,vp);
    if (error) goto done;
    if (vnode_vtype(marker)!=VREG || vnode_mount(marker)!=mp) {error=EXDEV;goto done;}
    vnode_put(marker);marker=NULLVP;
    step=4;
    error=nx8_root_attrs(vp,mp,ctx,0x141,&correct);
    if (error || correct) goto done;
    step=5;
    if (!zorn26_platform_recovery_ready() || zorn26_platform_trial_remaining_us()<5000000 ||
        __atomic_exchange_n(&attempted,1u,__ATOMIC_ACQ_REL)) {error=EBUSY;goto done;}
    error=vn_chown_internal(ctx,vp,0,0);
    nx6_emit(0x142,error,0,0);
    if (error) goto done;
    step=6;
    error=VNOP_FSYNC(vp,MNT_WAIT,ctx);
    vnode_put(vp);vp=NULLVP;
    if (!error) {step=7;error=VFS_SYNC(mp,MNT_WAIT,ctx);}
    nx6_emit(0x143,error,step,0);
    if (error) goto done;
    step=8;
    error=vnode_lookup("/private/var",flags,&vp,ctx);
    if (error) goto done;
    if (vnode_mount(vp)!=mp) {error=EXDEV;goto done;}
    error=nx8_data_identity(mp,ctx);
    if (error) goto done;
    step=9;
    error=nx8_root_attrs(vp,mp,ctx,0x144,&correct);
done:
    if (marker) vnode_put(marker);
    if (vp) vnode_put(vp);
    if (retained) mount_iterdrop(mp);
    nx6_emit(0x145,error,step,0);
    return error;
}
