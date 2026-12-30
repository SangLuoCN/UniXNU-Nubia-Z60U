#include <sys/stat.h>
#include <fcntl.h>
#include <unistd.h>
#include <cassert>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
static bool validOwner=true,changed=false,changedPath=false;
static int reads=0;
static int test_fstat(int fd,struct stat *s) {
 int rc=fstat(fd,s);
 if(!rc){s->st_uid=validOwner?501:0;s->st_gid=501;if(changed && ++reads>1)s->st_mtimespec.tv_nsec^=1;}
 return rc;
}
static int test_lstat(const char *p,struct stat *s) {
 int rc=lstat(p,s);
 if(!rc){s->st_uid=501;s->st_gid=501;if(changedPath)++s->st_ino;}
 return rc;
}
#define fstat test_fstat
#define lstat test_lstat
#include "NX721JPosterCache26.h"
#undef fstat
#undef lstat
namespace fs=std::filesystem;
int main(int argc,char **argv){
 assert(argc==4);
 const fs::path base=argv[1],white=argv[2],black=argv[3];
 auto copy=[&](const fs::path &p){const auto d=base/"cache";fs::remove(d);fs::copy_file(p,d);return d;};
 auto cache=copy(white);
 validOwner=false;assert(nx26ForgetBadSnapshot(cache.c_str())==0 && fs::exists(cache));
 validOwner=true;changed=true;reads=0;
 assert(nx26ForgetBadSnapshot(cache.c_str())==-3 && fs::exists(cache));changed=false;
 changedPath=true;assert(nx26ForgetBadSnapshot(cache.c_str())==-3 && fs::exists(cache));changedPath=false;
 fs::create_hard_link(cache,base/"other");
 assert(nx26ForgetBadSnapshot(cache.c_str())==0 && fs::exists(cache));fs::remove(base/"other");
 fs::remove(cache);fs::create_symlink(white,cache);
 assert(nx26ForgetBadSnapshot(cache.c_str())==-1 && fs::exists(white));
 cache=copy(white);assert(nx26ForgetBadSnapshot(cache.c_str())==1 && !fs::exists(cache));
 cache=copy(black);assert(nx26ForgetBadSnapshot(cache.c_str())==1 && !fs::exists(cache));
 cache=copy(white);
 {std::fstream f(cache,std::ios::binary|std::ios::in|std::ios::out);char c='X';f.write(&c,1);}
 assert(nx26ForgetBadSnapshot(cache.c_str())==0 && fs::exists(cache));
 {std::ofstream f(cache,std::ios::binary|std::ios::trunc);f<<"another image";}
 assert(nx26ForgetBadSnapshot(cache.c_str())==0 && fs::exists(cache));
 fs::remove(cache);assert(nx26ForgetBadSnapshot(cache.c_str())==0);
 puts("PASS actual hash-guarded cache eviction: white/black, changed metadata/path, different owner, symlink, hardlink, normal image, wrong size and absent file");
}
