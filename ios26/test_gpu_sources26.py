"""Execute generated C++ tables, then compare their bytes to the real ADT."""
from pathlib import Path
import json,runpy,subprocess,tempfile
import gpu_sources26 as g
BASE=Path(__file__).resolve().parents[3]

def main():
    with tempfile.TemporaryDirectory() as temp:
        out=Path(temp)/'sources';report=g.generate(BASE,out)
        api=runpy.run_path(str(BASE/'references/UniXNU-zorn/scripts/build-zorn-ios26-adt.py'))
        nodes=g.flatten(api,(out/'gpu-topology.adt').read_bytes())
        code=r'''
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include "NX721JIccSource26.inc"
#include "NX721JSmmuFwspecSource26.inc"
#include "NX721JNativeClockInputMetadata26.inc"
static void data(const char *scope,const char *path,const char *key,const uint8_t *value,size_t n){
 printf("%s %s %s %zu ",scope,path,key,n);for(size_t i=0;i<n;i++)printf("%02x",value[i]);puts("");
}
int main(){
 for(const auto &node:ZornGen7IccSource26::nodes){
  printf("C %s %zu\n",node.path,node.children);
  for(size_t i=0;i<node.count;i++){const auto&p=node.properties[i];data("P",node.path,p.key,p.bytes,p.count);}
 }
 for(const auto&node:ZornGen7SmmuFwspecSource26::nodes)
  for(size_t i=0;i<node.count;i++){const auto&p=node.properties[i];data("P",node.path,p.key,p.bytes,p.count);}
 for(const auto&node:ZornGen7NativeClockInput26::nodes){
  for(size_t i=0;i<node.count;i++){const auto&p=node.properties[i];data("P",node.path,p.key,p.bytes,p.count);}
  for(size_t i=0;i<node.absent_count;i++)printf("A %s %s\n",node.path,node.absent[i]);
 }
}
'''
        (out/'test.cpp').write_text(code)
        subprocess.run(['xcrun','clang++','-std=c++17','-Wall','-Wextra','-Werror','-fsanitize=address,undefined',str(out/'test.cpp'),'-o',str(out/'test')],check=True)
        output=subprocess.check_output([out/'test'],text=True);checked=0
        for line in output.splitlines():
            parts=line.split();kind=parts[0];path='/'+parts[1].lstrip('/')
            if path not in nodes and '@' in path:path='/'.join(p.split('@')[0] for p in path.split('/'))
            if kind=='P':
                key=parts[2];n=int(parts[3]);value=bytes.fromhex(parts[4]) if len(parts)>4 else b''
                assert len(value)==n and nodes[path][key]==value,(path,key)
                checked+=1
            elif kind=='A':assert parts[2] not in nodes[path],(path,parts[2])
            else:
                count=sum(p!='/' and g.topology.parent(p)==path for p in nodes)
                assert count==int(parts[2]),path
        assert checked>200 and report['linux_gcc_handle']==0x2e and report['linux_hlos_bcm_handle']==0x27
        print('PASS actual C++ ICC/SMMU/clock tables:',checked,'properties, absence assertions and child counts match measured ADT')
if __name__=='__main__':main()
