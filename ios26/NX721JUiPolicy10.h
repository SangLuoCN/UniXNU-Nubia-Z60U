// SPDX-License-Identifier: BSD-2-Clause-Patent
#include <libkern/crypto/sha2.h>
static int nx10Digest(const unsigned char *buf,size_t len,const unsigned char *expected){
    unsigned char digest[32];SHA256_CTX c;
    SHA256_Init(&c);SHA256_Update(&c,buf,len);SHA256_Final(digest,&c);
    return !memcmp(digest,expected,32);
}
#include "NX721JLocale10.h"
