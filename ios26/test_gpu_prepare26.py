from pathlib import Path
import copy,hashlib,json,runpy,subprocess,tempfile
import gpu_prepare26 as g
import trial26,package26
BASE=Path(__file__).resolve().parents[3]

def reject(fn,*args):
    try:fn(*args)
    except (ValueError,KeyError):return
    raise AssertionError('Invalid preparation profile accepted')

def main():
    plain=package26.boot_args(True);args=package26.boot_args(True,True)
    assert args==plain+' nx721j-gpu-prepare=1 zorn26_owned_clocks=1'
    assert trial26.normal_boot_args(args,True,True)==trial26.normal_boot_args(plain,True)
    assert trial26.normal_boot_args(args,True)!=trial26.normal_boot_args(plain,True)
    ref=BASE/'references/UniXNU-zorn';lab=BASE/'.local-build/nx26'
    geometry=json.loads((lab/'bound-root/device-geometry.json').read_text());original=(lab/'bound-root/kernel.macho.adt').read_bytes()
    props=trial26.verified_properties(ref,lab,original,network_identity=True,ui_identity=True)
    raw=g.make_tree(ref,geometry,props);digest=lambda b:hashlib.sha256(b).hexdigest()
    g.validate_tree(ref,raw,original,digest(raw),props)
    reject(trial26.validate_tree,ref,raw,original,digest(raw),props)
    api=runpy.run_path(str(ref/'scripts/build-zorn-ios26-adt.py'))
    def encode(n):return api['encode_node'](n[0],[encode(c) for c in n[1]])
    for path,key in [('/gcc','phandle'),('/arm-io/gpucc','reg'),('/arm-io/ufshc','reg'),('/chosen','zorn26,root-window')]:
        tree,_=api['parse_adt'](raw);fields=api['find_node'](tree,path)[0]
        index,=[i for i,(k,v) in enumerate(fields) if k==key];fields[index]=(key,b'\0'*len(fields[index][1]))
        bad=encode(tree);reject(g.validate_tree,ref,bad,original,digest(bad),props)
    # Execute the same configuration admission function as the kernel creator.
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp);(p/'test.cpp').write_text('''#include "NX721JGpuAdmission26.h"
#include <cassert>
int main(){for(unsigned n=0;n<4;n++)for(unsigned c=0;c<3;c++)for(unsigned root=0;root<3;root++)
assert(nx721jGpuPreparationSelected(n,root,c)==(n==1 && root==1 && c==1));}
'''.replace('#include <cassert>','#include <cassert>\n#include <initializer_list>'))
        subprocess.run(['xcrun','clang++','-std=c++17','-Wall','-Wextra','-Werror','-fsanitize=address,undefined','-I',str(Path(__file__).parent),str(p/'test.cpp'),'-o',str(p/'test')],check=True)
        subprocess.run([p/'test'],check=True)
    print('PASS explicit GPU preparation selectors, original mode rejection, fresh entropy and tampered GPU/storage metadata refusal')
if __name__=='__main__':main()
