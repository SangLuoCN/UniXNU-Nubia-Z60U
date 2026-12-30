"""Execute the production asset verifier with fault-injected vnode operations."""
from pathlib import Path
import subprocess,tempfile
HERE=Path(__file__).resolve().parent

def main():
    text=(HERE/'NX721JMetalMount26.inc').read_text()
    code=text[text.index('static int\nnx26_metal_check_file'):text.index('static void\nzorn26_metal_overlay_prepare')]
    stub=r'''
#include <assert.h>
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/types.h>
#include <fcntl.h>
typedef void* vnode_t; typedef void* proc_t; typedef void* vfs_context_t;
#define NULLVP ((void*)0)
#define UIO_READ 0
#define UIO_SYSSPACE 0
#define IO_NOAUTH 0
struct vnode_attr { size_t va_data_size; };
#define VATTR_INIT(v) memset(v,0,sizeof(*(v)))
#define VATTR_WANTED(v,k) ((void)0)
#define VATTR_IS_SUPPORTED(v,k) supported
static int supported, open_error, attr_error, read_error, short_read, close_error, closes;
static size_t length; static unsigned char contents[3000];
static int vnode_open(const char*p,int f,int m,int x,vnode_t*out,void*c) {
 (void)p;(void)m;(void)x;(void)c;assert(f&(O_NOFOLLOW));
 if(open_error)return open_error;*out=contents;return 0;
}
static int vnode_getattr(void*v,struct vnode_attr*a,void*c){(void)v;(void)c;a->va_data_size=length;return attr_error;}
static void* vfs_context_ucred(void*c){return c;}
static int vn_rdwr(int op,void*v,char*b,int n,off_t off,int space,int flags,void*cred,int*resid,void*p){
 (void)v;(void)space;(void)flags;(void)cred;(void)p;assert(op==UIO_READ && off>=0 && (size_t)off+n<=length);
 memcpy(b,contents+off,(size_t)n);*resid=short_read;return read_error;
}
static int vnode_close(void*v,int mode,void*c){(void)v;(void)c;assert(mode==FREAD);++closes;return close_error;}
'''
    tests=r'''
int main(void){
 unsigned char expected[3000];for(unsigned i=0;i<sizeof(expected);i++)expected[i]=(unsigned char)(i*7);
 memcpy(contents,expected,sizeof(expected));length=sizeof(expected);supported=1;
 assert(!nx26_metal_check_file(0,0,"x",expected,sizeof(expected)) && closes==1);
 contents[2048]^=1;assert(nx26_metal_check_file(0,0,"x",expected,sizeof(expected))==EIO);contents[2048]^=1;
 length--;assert(nx26_metal_check_file(0,0,"x",expected,sizeof(expected))==EIO);length++;
 supported=0;assert(nx26_metal_check_file(0,0,"x",expected,sizeof(expected))==EIO);supported=1;
 short_read=1;assert(nx26_metal_check_file(0,0,"x",expected,sizeof(expected))==EIO);short_read=0;
 read_error=EACCES;assert(nx26_metal_check_file(0,0,"x",expected,sizeof(expected))==EACCES);read_error=0;
 attr_error=ENOENT;assert(nx26_metal_check_file(0,0,"x",expected,sizeof(expected))==ENOENT);attr_error=0;
 close_error=EIO;assert(nx26_metal_check_file(0,0,"x",expected,sizeof(expected))==EIO);close_error=0;
 int before=closes;open_error=ELOOP;assert(nx26_metal_check_file(0,0,"x",expected,sizeof(expected))==ELOOP && closes==before);
 assert(nx26_metal_check_file(0,0,"x",expected,0)==EINVAL);
 puts("PASS actual asset verifier: 3 chunks, corrupt bytes, wrong size, unsupported attrs, short/error read, open/close failures");
}
'''
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp);(p/'test.c').write_text(stub+code+tests)
        subprocess.run(['xcrun','clang','-Wall','-Wextra','-Werror','-fsanitize=address,undefined',str(p/'test.c'),'-o',str(p/'test')],check=True)
        subprocess.run([str(p/'test')],check=True)
if __name__=='__main__':main()
