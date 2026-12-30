"""Exercise the existing exec_env path with the exact surface-sync rule."""
from pathlib import Path
import json
import subprocess
import tempfile
import runpy
import package26
import trial26

BASE=Path(__file__).resolve().parents[3]


def main():
    args=package26.boot_args(True,True,True)
    assert args==package26.boot_args(True,True)+' '+package26.SURFACE_SYNC_ARG
    assert len(args.encode())<1000
    assert trial26.normal_boot_args(args,True,True,True)==trial26.normal_boot_args(package26.ARGS)
    assert trial26.normal_boot_args(args,True,True)!=trial26.normal_boot_args(package26.ARGS)
    sector=bytearray(512);sector[0x180:0x190]=trial26.MODE1
    menu={'boot':dict(timeout=0,default='xnu',connect_all=False,on_return='reset',return_timeout=8),
          'entry':[dict(title=trial26.title('R10'),id='xnu',type='xnu',args=args)]}
    trial26.validate_menu(menu,sector,sector,'R10',True,True,True)
    for candidate,enabled in [(args,False),(args+' OTHER=1',True),
                               (args.replace('backboardd:','SpringBoard:'),True)]:
        menu['entry'][0]['args']=candidate
        try:trial26.validate_menu(menu,sector,sector,'R10',True,True,enabled)
        except ValueError:pass
        else:raise AssertionError('Unexpected compositor menu accepted')
    payload=runpy.run_path(str(BASE/'references/Z60U-26.6.2/scripts/build-nx721j-payload.py'))
    assert payload['validate_arguments'](args.split())==args
    for bad in ('exec_env=SpringBoard:CA_DISABLE_ASYNCHRONOUS=1',
                'exec_env=backboardd:CA_DISABLE_ASYNCHRONOUS=0',
                'exec_env=backboardd:DYLD_INSERT_LIBRARIES=/tmp/x',
                package26.SURFACE_SYNC_ARG+';OTHER=1'):
        try:payload['validate_arguments']([bad])
        except (ValueError,SystemExit):pass
        else:raise AssertionError('Unreviewed environment rule accepted')
    # Execute the real retained exec_env block; only the image-argument buffer
    # writer, boot-argument reader and process-name container are host wrappers.
    source=(BASE/'.local-build/nx26/kernel/xnu-src/bsd/kern/kern_exec.c').read_text()
    first=source.index('\t{\n\t\tstatic char rule[96];',source.index('dada, boot-arg exec_env='))
    last=source.index('\n\t/* one more variable for the programs',first)
    body=source[first:last]
    prefix=r'''
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#undef CAST_USER_ADDR_T
#define CAST_USER_ADDR_T(value) ((uintptr_t)(value))
#define UIO_SYSSPACE 2
#define TRUE 1
struct component {const char *ni_name;const char *cn_nameptr;unsigned cn_namelen;};
struct nameidata {struct component ni_cnd;};
struct image_params {struct nameidata *ip_ndp;size_t ip_argspace;unsigned ip_envc;};
static const char *input_rule;
static int fail_add;
static char received[96];
static int PE_parse_boot_arg_str(const char *key,char *out,size_t cap){
 assert(!strcmp(key,"exec_env"));assert(strlen(input_rule)<cap);strcpy(out,input_rule);return *input_rule!=0;
}
static int exec_add_user_string(struct image_params *img,uintptr_t input,int seg,int is_env){
 assert(seg==UIO_SYSSPACE && is_env==1);
 if(fail_add)return 12;
 const char *value=(const char *)input;size_t n=strlen(value)+1;
 if(n>img->ip_argspace)return 7;
 strcpy(received,value);img->ip_argspace-=n;return 0;
}
static void inject(struct image_params *imgp){size_t new_ptr_size=8;
'''
    test=r'''
}
int main(int argc,char **argv){
 assert(argc==6);input_rule=argv[1];const char *name=argv[2];
 struct nameidata nd={{name,name,(unsigned)strlen(name)}};
 struct image_params image={&nd,(size_t)strtoul(argv[3],0,10),0};
 fail_add=atoi(argv[4]);unsigned expected=(unsigned)atoi(argv[5]);
 inject(&image);assert(image.ip_envc==expected);
 if(expected)assert(!strcmp(received,"CA_DISABLE_ASYNCHRONOUS=1"));
 else assert(!received[0]);
 return 0;
}
'''
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp);unit=p/'env.c';exe=p/'env'
        unit.write_text(prefix+body+test)
        subprocess.run(['xcrun','clang','-std=c17','-Wall','-Wextra','-Werror',
                        '-fsanitize=address,undefined',str(unit),'-o',str(exe)],check=True)
        rule=package26.SURFACE_SYNC_ARG.split('=',1)[1]
        for r,name,space,error,expected in [
            (rule,'backboardd',256,0,1),(rule,'backboardd-copy',256,0,0),
            (rule,'SpringBoard',256,0,0),(rule,'launchd.ios',256,0,0),
            ('','backboardd',256,0,0),(rule,'backboardd',0,0,0),
            (rule,'backboardd',256,1,0)]:
            subprocess.run([exe,r,name,str(space),str(error),str(expected)],check=True)
    print('PASS actual exec_env: exact backboardd only, default off, bounded environment writer, allocation refusal; explicit boot profile')


if __name__=='__main__':main()
