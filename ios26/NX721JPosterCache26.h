// SPDX-License-Identifier: BSD-2-Clause-Patent
#pragma once
#include <CommonCrypto/CommonDigest.h>
#include <sys/stat.h>
#include <fcntl.h>
#include <unistd.h>
#include <string.h>
#include <errno.h>
#include <stdbool.h>


// Return 1 only after unlinking the same verified bad snapshot inode.
// No directory traversal, symlink following, configuration or preference edits.
static int nx26ForgetBadSnapshot(const char *path) {
    static const unsigned char white[32]={0xb6,0x58,0xad,0xaf,0x61,0x60,0x57,0xa1,0x59,0x2e,0x77,0xb2,0x64,0x7c,0xbf,0x86,0x75,0xbc,0x64,0x47,0xc6,0x20,0x1e,0x7e,0xaf,0x4e,0x20,0xa6,0x2c,0xc1,0x6f,0xfc};
    static const unsigned char black[32]={0xac,0x0f,0x95,0x18,0x21,0x5b,0x68,0xd6,0x1b,0xb3,0x03,0xcc,0x0d,0x20,0x59,0xc6,0x33,0xb2,0xf4,0xfe,0x9b,0x62,0xa6,0xad,0xb1,0xbd,0x60,0xc6,0xc3,0x93,0xde,0x8e};
    int fd=open(path,O_RDONLY|O_CLOEXEC|O_NOFOLLOW);
    if(fd<0)return errno==ENOENT?0:-1;
    struct stat before={},after={},linked={};
    int result=0;
    do {
        if(fstat(fd,&before) || !S_ISREG(before.st_mode) || before.st_nlink!=1 ||
           before.st_uid!=501 || before.st_gid!=501 || before.st_size!=3186184)break;
        CC_SHA256_CTX hash;
        if(!CC_SHA256_Init(&hash)){result=-2;break;}
        unsigned char page[16384],digest[32];
        off_t total=0;
        bool failed=false;
        for(;;){
            ssize_t n=read(fd,page,sizeof(page));
            if(n<0 && errno==EINTR)continue;
            if(n<0){failed=true;break;}
            if(!n)break;
            total+=n;
            if(total>before.st_size || !CC_SHA256_Update(&hash,page,(CC_LONG)n)){failed=true;break;}
        }
        if(failed || total!=before.st_size || !CC_SHA256_Final(digest,&hash)){result=-2;break;}
        if(memcmp(digest,white,32) && memcmp(digest,black,32))break;
        if(fstat(fd,&after) || lstat(path,&linked) ||
           before.st_dev!=after.st_dev || before.st_ino!=after.st_ino ||
           before.st_size!=after.st_size || before.st_nlink!=after.st_nlink ||
           before.st_mtimespec.tv_sec!=after.st_mtimespec.tv_sec ||
           before.st_mtimespec.tv_nsec!=after.st_mtimespec.tv_nsec ||
           before.st_ctimespec.tv_sec!=after.st_ctimespec.tv_sec ||
           before.st_ctimespec.tv_nsec!=after.st_ctimespec.tv_nsec ||
           linked.st_dev!=after.st_dev || linked.st_ino!=after.st_ino ||
           !S_ISREG(linked.st_mode)){result=-3;break;}
        result=unlink(path)==0?1:-4;
    } while(false);
    close(fd);
    return result;
}
