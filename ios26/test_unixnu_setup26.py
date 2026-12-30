"""Test fresh-only policy and K80 RAM media on macOS without opening a phone."""
from pathlib import Path
import plistlib
import subprocess
import tempfile
import sys

import package26
import setup_ram26 as s
import unixnu_setup26 as u
import trial26

TEST = r'''
#include <cassert>
#include <cstdio>
#include <cstdlib>
#include <vector>
#include <CommonCrypto/CommonDigest.h>
#include "SeedDisk.h"
#define SHA256_CTX CC_SHA256_CTX
#define SHA256_Init CC_SHA256_Init
#define SHA256_Update CC_SHA256_Update
#define SHA256_Final CC_SHA256_Final
static void *IOMallocZero(size_t n){return calloc(1,n);}
static void IOFree(void *p,size_t){free(p);}
static int mode;
static bool PE_parse_boot_argn(const char *n,void *p,size_t sz){
    if(!strcmp(n,"zorn26_migration_ram_data")&&mode){
        unsigned v=mode==4?2:1;assert(sz==sizeof(v));memcpy(p,&v,sz);return true;
    }
    return (mode==2&&!strcmp(n,"zorn26_data_write")) ||
           (mode==3&&!strcmp(n,"zorn26_retained_data_ro"));
}
#include "ZornIsolatedDataSelection26.inc"
int main(int argc,char **argv){
    assert(argc==2);
    for(mode=0;mode<=4;++mode)assert(zorn26_isolated_data_selected()==(mode==1));
    FILE *f=fopen(argv[1],"rb");assert(f);
    fseek(f,0,SEEK_END);std::vector<uint8_t> b(ftell(f));rewind(f);
    assert(fread(b.data(),1,b.size(),f)==b.size());fclose(f);
    RamSparseDisk disk{};
    assert(!ramPackedLayout(b.data(),b.size()-1,&disk.bytes));
    assert(ramPackedLayout(b.data(),b.size(),&disk.bytes)&&disk.bytes==(4ULL<<30));
    std::vector<uint8_t*> pages(disk.bytes/4096);disk.pages=pages.data();
    ZornMigrationPageAllocator ops{disk};
    assert(ramSparseImport(disk,b.data(),b.size(),ops));
    uint8_t id[32]={};assert(zorn26_isolated_seed_identity(disk,id));
    for(auto byte:id)printf("%02x",byte);
    puts("");
    assert(disk.pages[0]&&disk.pages[0][1024]=='H'&&disk.pages[0][1025]=='X');
    disk.pages[0][1024]^=1;
    uint8_t changed[32]={};assert(zorn26_isolated_seed_identity(disk,changed));
    assert(memcmp(id,changed,32));
    disk.resident=1280ULL<<20;
    assert(!ops.allocate());
    for(auto p:pages)free(p);
}
'''


def main(directory):
    meta=s.seed_info(directory)
    prefs=u.official()
    migration=prefs['com.apple.migration']
    old={'DMUserDataDisposition':{'DMLastMigrationResults':{'buildVersion':'20F66','success':True}}}
    merged=u.merge(old,migration)
    assert merged['DMUserDataDisposition']['DMLastMigrationResults']==old['DMUserDataDisposition']['DMLastMigrationResults']
    assert merged['LastSystemVersion']=='23G90' and merged['DMUserDataDisposition']['buildVersion']=='23G90'
    for bad in [{'LastSystemVersion':'21H461'}, {'DMUserDataDisposition':{'buildVersion':'24A446'}},
                {'DMUserDataDisposition':{'SyntheticDidUpgrade':True}}, {'DMUserDataDisposition':1}]:
        try: u.merge(bad,migration)
        except ValueError: pass
        else: raise AssertionError('conflicting migration record accepted')
    sb=u.merge({'FBLaunchWatchdogExceptions':{'existing':42}},prefs['com.apple.springboard'])
    assert sb['FBLaunchWatchdogExceptions']=={'existing':42,'com.apple.purplebuddy':100.0}
    assert all(x is False for x in prefs['com.apple.purplebuddy.notbackedup'].values())
    assert b'ForceNoBuddy' not in plistlib.dumps(prefs)
    for isolated in (True,False):
        args=package26.boot_args(True,True,True,isolated)
        assert (s.SELECTOR in args.split())==isolated
        assert ('zorn26_data_write=1' in args.split())!=isolated
        assert trial26.normal_boot_args(args,True,True,True,isolated)==trial26.normal_boot_args(package26.ARGS)
    with tempfile.TemporaryDirectory() as t:
        d=Path(t);(d/'test.cpp').write_text(TEST)
        subprocess.run(['xcrun','clang++','-std=c++17','-fsanitize=address,undefined',
                        '-I',u.K80/'native/ios26/storage','-I',u.PATCH,d/'test.cpp','-o',d/'test'],check=True)
        actual=subprocess.check_output([d/'test',directory/s.PACKED],text=True).strip()
        assert actual==meta['sha256'],actual
    print('PASS 23G90 five preference domains, history preservation, conflicting builds rejected, RAM selector exclusivity, sparse import, seed identity, mutation and memory bound')


if __name__=='__main__':main(Path(sys.argv[1]).resolve())
