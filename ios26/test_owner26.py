"""R8 application-to-session handoff. Run the real board helpers against a private host fixture."""
from pathlib import Path
import json
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent

STUBS = r"""
#define VREG 1
#define VNODE_LOOKUP_NOFOLLOW_ANY 2
#define VNODE_LOOKUP_NOCROSSMOUNT 4
#define MNT_RDONLY 1
#ifndef MNT_IGNORE_OWNERSHIP
#define MNT_IGNORE_OWNERSHIP 2
#endif
#ifndef MNT_ROOTFS
#define MNT_ROOTFS 4
#endif
struct vfs_attr { unsigned char f_uuid[16]; };
#define VFSATTR_INIT(v) memset(v,0,sizeof(*(v)))
#define VFSATTR_WANTED(v,a) ((void)0)
#define VFSATTR_IS_SUPPORTED(v,a) (fault!=20)
static const uint8_t expected_uuid[16]={UUID_BYTES};
static unsigned holds, chowns, observed, syncs;
volatile uint32_t native_ram_block_ready=1,native_data_persist_state=2;
volatile uint64_t native_ram_block_bytes=UINT64_C(4)<<30;
uint8_t native_ram_block_seed_sha256[32]={SEED_BYTES};
static void nx6_emit(unsigned code,int err,uint64_t a,uint64_t b){
    (void)err;(void)a;(void)b;
    if(code==0x144)observed++;
}
static int vfs_flags(mount_t m){
    assert(m==&mounted);
    if(fault==3)return MNT_RDONLY;
    if(fault==4)return MNT_ROOTFS;
    if(fault==5)return MNT_IGNORE_OWNERSHIP;
    return 0;
}
static proc_t vfs_context_proc(vfs_context_t c){assert(c==&pid);return &pid;}
static int vfs_context_ucred(vfs_context_t c){assert(c==&pid);return fault==2?501:0;}
static int kauth_cred_getuid(int c){return c;}
static int vnode_isvroot(vnode_t v){return fault!=6 && !strcmp(v->path,"/private/var");}
static int vfs_getattr(mount_t m,struct vfs_attr *a,vfs_context_t c){
    (void)c;assert(m==&mounted);memcpy(a->f_uuid,expected_uuid,16);
    if(fault==7)a->f_uuid[2]^=1;
    return 0;
}
static int mount_iterref(mount_t m,int n){assert(m==&mounted&&!n);if(fault==8)return 1;++holds;return 0;}
static void mount_iterdrop(mount_t m){assert(m==&mounted && holds==1);--holds;}
static int vnode_lookupat(const char *p,int flags,vnode_t *out,vfs_context_t c,vnode_t root){
    assert(!strcmp(p,"db/.zorn26-staged-apps-23G90") && flags==6 && vnode_isvroot(root));
    if(fault==9)return ENOENT;
    return vnode_lookup("/private/var/db/.zorn26-staged-apps-23G90",flags,out,c);
}
static int vn_chown_internal(vfs_context_t c,vnode_t v,unsigned u,unsigned g) {
    assert(holds==1 && !u && !g && c==&pid && vnode_isvroot(v) && v->st.st_mode==0040755);
    assert(!strcmp(v->path,"/private/var") && owner==501 && group==20 && !chowns++);
    if(fault==30)return EPERM;
    if(fault!=33)owner=group=0;
    return 0;
}
static int VFS_SYNC(mount_t m,int wait,vfs_context_t c){
    assert(m==&mounted && c==&pid && wait==MNT_WAIT && !handles && holds==1);
    syncs++;
    return fault==32?EIO:0;
}
unsigned native_ufs_store_gpt_check(void){return fault==10;}
uint64_t zorn26_platform_trial_remaining_us(void){return fault==11?1:250000000;}
#include "NX721JVarOwner26.inc"
int main(int argc,char **argv) {
    assert(argc==3);
    umask(0);fixture(argv[1]);fault=atoi(argv[2]);
    const char *paths[]={CHILD_PATHS};
    for(unsigned i=0;i<sizeof(paths)/sizeof(paths[0]);i++)
        assert(!mkdir(real_path(paths[i]),0755) || errno==EEXIST);
    int fd=open(real_path("/private/var/db/.zorn26-staged-apps-23G90"),O_CREAT|O_EXCL|O_WRONLY,0644);
    assert(fd>=0 && close(fd)==0);
    owner=501;group=20;
    assert(zorn26_prepare_session_directories(&pid)==EINVAL && zorn26_session_dir_index==1);
    zornSessionDirectoriesAttempted=0;
    if(fault==1)pid=2;
    if(fault==12)owner=502;
    if(fault==13)group=0;
    if(fault==14)unsupported=1;
    if(fault==15)armed=0;
    if(fault==16)store_mode=1;
    if(fault==17)native_data_persist_state=5;
    if(fault==18)native_ram_block_bytes=0;
    if(fault==19)native_ram_block_seed_sha256[0]^=1;
    if(fault==21)cross_mount=1;
    if(fault==22)strcpy(mounted.f_fstypename,"apfs");
    if(fault==23)strcpy(mounted.f_mntonname,"/other");
    if(fault==24)assert(!chmod(real_path("/private/var"),0777));
    if(fault==25)native_ram_block_ready=0;
    if(fault==31)fail_sync=1;
    if(fault==40)owner=group=0;
    int ret=nx8_prepare_var_owner(&pid);
    if(!fault || fault==40) {
        assert(!ret && !owner && !group);
        assert(!nx8_prepare_var_owner(&pid) && chowns==(!fault) && observed==(!fault) && syncs==(!fault));
        assert(!zorn26_prepare_session_directories(&pid) && zorn26_session_dir_index==13 && !created);
    } else {
        assert(ret && chowns==(fault>=30 && fault<=33));
        if(fault==30 || fault==33)assert(nx8_prepare_var_owner(&pid)!=0 && chowns==1);
    }
    assert(!holds && !created);retained();
}
"""


def run(root, lab, result):
    patches=root/'patches/storage/ios26-unixnu-ramblock'
    sample=json.loads((lab/'checks/replay.json').read_text())
    assert sample['matching_directories']==13 and sample['data_root']==dict(type=1,uid=501,gid=20,mode='0o40755')
    src=(patches/'check-session-directories.c.in').read_text().split('int main(')[0]
    src=src.replace('struct vnode_attr {unsigned va_uid,va_gid,va_mode;};',
                    'static unsigned fault;\nstruct vnode_attr {unsigned va_uid,va_gid,va_mode,va_fileid;};')
    src=src.replace('vfs_context_current(void){return NULL;}','vfs_context_current(void){return &pid;}')
    src=src.replace('a->va_uid=owner;a->va_gid=group;', '''int root=!strcmp(v->path,"/private/var");
        a->va_uid=root?owner:0;a->va_gid=root?group:0;a->va_fileid=root&&fault!=26?2:3;''')
    src=src.replace('VDIR:0;', 'VDIR:1;')
    rows=json.loads((lab.parent.parents[1]/'Z60U-output/NX721J-23G90-R7-log-945f36f8293944c63e1a5f14a3ce5e9e/session-directories.json').read_bytes())['items']
    paths=','.join(json.dumps(r['name']) for r in rows[1:])
    raw=lab.parent.parents[1]/'Z60U-output/NX721J-23G90-R8-readonly/data-before.raw'
    with raw.open('rb') as f:
        f.seek(24);seed=f.read(32)
    import uuid
    uid=uuid.UUID(json.loads((raw.parent/'preflight.json').read_bytes())['uuid'])
    stub=STUBS.replace('CHILD_PATHS',paths).replace('UUID_BYTES',','.join(map(str,uid.bytes))).replace('SEED_BYTES',','.join(map(str,seed)))
    cases=[*range(27),30,31,32,33,40]
    with tempfile.TemporaryDirectory(dir=lab) as tmp:
        d=Path(tmp)
        (d/'test.c').write_text(src+stub)
        subprocess.run(['xcrun','clang','-std=c11','-D_DARWIN_C_SOURCE','-Wall','-Wextra','-Werror',
                        '-fsanitize=address,undefined','-fno-omit-frame-pointer','-iquote',patches,
                        '-iquote',HERE,d/'test.c','-o',d/'model'],check=True)
        for case in cases:
            subprocess.run([d/'model',d,str(case)],check=True,stdout=subprocess.PIPE)
    result.write_text(f'PASS {len(cases)} cases with R7 volume evidence, original K80 checks 1 through 13 and mock vnode attributes.\n'
                      'PASS wrong volume, seed, mount, flags, user, mode, inode, marker, timing and authorization refused.\n'
                      'PASS already correct, no recursive writes, no duplicate change, sync/readback failures reported.\n')


if __name__=='__main__':run(*map(Path,sys.argv[1:]))
