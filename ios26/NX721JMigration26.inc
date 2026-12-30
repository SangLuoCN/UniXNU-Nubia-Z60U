/* SPDX-License-Identifier: BSD-2-Clause-Patent */
#include "NX721JMigrationPolicy26.h"
#ifdef NX26_BUDDY_PROFILE
#include "NX721JBuddyPolicy26.h"
#endif
struct Nx26MigrationContext { proc_t proc; vfs_context_t vfs; };

static int nx26_migration_read(void *opaque,const char *path,void *data,size_t capacity,size_t *length)
{
    struct Nx26MigrationContext *c=opaque;vnode_t vp=NULLVP;
    int error=vnode_lookup(path,VNODE_LOOKUP_NOFOLLOW_ANY,&vp,c->vfs);
    if(error)return error;
    struct vnode_attr va;VATTR_INIT(&va);VATTR_WANTED(&va,va_data_size);
#ifdef NX26_BUDDY_PROFILE
    const bool buddy = !strcmp(path, nx26BuddyPath);
    if (buddy) {
        VATTR_WANTED(&va,va_uid); VATTR_WANTED(&va,va_gid);
        VATTR_WANTED(&va,va_mode); VATTR_WANTED(&va,va_nlink);
    }
#endif
    error=vnode_getattr(vp,&va,c->vfs);
#ifdef NX26_BUDDY_PROFILE
    if (!error && buddy && (!VATTR_IS_SUPPORTED(&va,va_uid) || va.va_uid != 501 ||
        !VATTR_IS_SUPPORTED(&va,va_gid) || va.va_gid != 501 ||
        !VATTR_IS_SUPPORTED(&va,va_mode) || (va.va_mode & 07777) != 0600 ||
        !VATTR_IS_SUPPORTED(&va,va_nlink) || va.va_nlink != 1)) error=EPERM;
#endif
    if(!error && (vnode_vtype(vp)!=VREG ||
        !zorn26_writable_data_mount(vnode_mount(vp)) ||
        !VATTR_IS_SUPPORTED(&va,va_data_size) || va.va_data_size<0 ||
        (uint64_t)va.va_data_size>capacity))error=EINVAL;
    if(!error) {
        int residual=0;*length=(size_t)va.va_data_size;
        error=vn_rdwr(UIO_READ,vp,data,(int)*length,0,UIO_SYSSPACE,IO_NOAUTH,
                      vfs_context_ucred(c->vfs),&residual,c->proc);
        if(!error && residual)error=EIO;
    }
    vnode_put(vp);return error;
}

/* Only the selected preferences on the admitted Data volume are writable.
 * Publish by rename after a complete write, owner update, fsync and close.
 * Release all vnodes before syncing the filesystem, as in the K80 staging code. */
static int nx26_migration_replace(void *opaque,const char *path,const void *data,size_t length)
{
    struct Nx26MigrationContext *c=opaque;
    if (strcmp(path,nx26DmPath) && strcmp(path,nx26MigPath)) {
#ifdef NX26_BUDDY_PROFILE
        if (strcmp(path,nx26BuddyPath) || data != nx26BuddyAfter ||
            length != sizeof(nx26BuddyAfter)) return EINVAL;
#else
        return EINVAL;
#endif
    }
    if(length>4096)return EINVAL;
    char temporary[256];int n=snprintf(temporary,sizeof(temporary),"%s.nx26-resume",path);
    if(n<=0 || n>=(int)sizeof(temporary))return ENAMETOOLONG;
    vnode_t directory=NULLVP;
    int error=vnode_lookup("/private/var/mobile/Library/Preferences",VNODE_LOOKUP_NOFOLLOW_ANY,&directory,c->vfs);
    if(error)return error;
    mount_t mount=vnode_mount(directory);
    if(vnode_vtype(directory)!=VDIR || !zorn26_writable_data_mount(mount)) {
        vnode_put(directory);return EINVAL;
    }
    if(mount_iterref(mount,0)){vnode_put(directory);return EBUSY;}
    vnode_put(directory);
    vnode_t vp=NULLVP;
    error=vnode_open(temporary,O_CREAT|O_EXCL|O_NOFOLLOW|FWRITE,0600,0,&vp,c->vfs);
    if(!error) {
        if(vnode_vtype(vp)!=VREG || vnode_mount(vp)!=mount)error=EINVAL;
        if(!error) {
            int residual=0;
            error=vn_rdwr(UIO_WRITE,vp,(caddr_t)(uintptr_t)data,(int)length,0,
                          UIO_SYSSPACE,IO_NOAUTH,vfs_context_ucred(c->vfs),&residual,c->proc);
            if(!error && residual)error=EIO;
        }
        if(!error) {
            struct vnode_attr va;VATTR_INIT(&va);
            VATTR_SET(&va,va_uid,501);VATTR_SET(&va,va_gid,501);VATTR_SET(&va,va_mode,0600);
            error=vnode_setattr(vp,&va,c->vfs);
        }
        if(!error)error=VNOP_FSYNC(vp,MNT_WAIT,c->vfs);
        int close_error=vnode_close(vp,FWRITE,c->vfs);
        if(!error)error=close_error;
    }
    vm_map_t map=get_task_map(current_task());mach_vm_address_t scratch=0;
    if(!error && mach_vm_allocate_kernel(map,&scratch,PAGE_SIZE,VM_MAP_KERNEL_FLAGS_ANYWHERE())!=KERN_SUCCESS)error=ENOMEM;
    if(!error)error=copyout(temporary,(user_addr_t)scratch,strlen(temporary)+1);
    if(!error)error=copyout(path,(user_addr_t)scratch+512,strlen(path)+1);
    if(!error) {
        struct rename_args request={.from=(user_addr_t)scratch,.to=(user_addr_t)scratch+512};
        int32_t result=0;error=rename(c->proc,&request,&result);
    }
    if(scratch)mach_vm_deallocate_kernel(map,scratch,PAGE_SIZE);
    if(!error)error=VFS_SYNC(mount,MNT_WAIT,c->vfs);
    mount_iterdrop(mount);
    return error;
}
static uint64_t nx26_migration_installed(void *opaque)
{
    struct Nx26MigrationContext *c=opaque;
    return zorn26_scan_installed_apps(c->vfs);
}
static int nx26_resume_migration(proc_t p)
{
    if(proc_pid(p)!=1 || native_ufs_store_mode()!=2)return EAGAIN;
    struct Nx26MigrationContext c={p,vfs_context_current()};
    if(kauth_cred_getuid(vfs_context_ucred(c.vfs))!=0)return EPERM;
    struct Nx26MigrationOps ops={&c,nx26_migration_read,nx26_migration_replace,nx26_migration_installed};
    int error=nx26_migration_apply(&ops);
    nx6_emit(0x170,error,0,0);
#ifdef NX26_BUDDY_PROFILE
    if (!error) {
        int changed = 0;
        int status = nx26_buddy_apply(&ops, &changed);
        printf("NX721J BUDDY " NX26_BUDDY_MODE " status=%d changed=%d\n",status,changed);
        nx6_emit(0x171,status,changed,0);
        /* Optional UI preference errors must not prevent launchd from starting. */
    }
#endif
    return error;
}
