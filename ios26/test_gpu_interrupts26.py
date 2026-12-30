"""Run actual XNU interrupt-parent lookup/mapping against the projected tree."""
from pathlib import Path
import copy
import json
import runpy
import struct
import subprocess
import tempfile
import gpu_topology26 as g

BASE=Path(__file__).resolve().parents[3]


def nodes(raw):
    api=runpy.run_path(str(BASE/'references/UniXNU-zorn/scripts/build-zorn-ios26-adt.py'))
    tree,end=api['parse_adt'](raw);assert end==len(raw)
    result={}
    def visit(n,path='/'):
        result[path]=dict(n[0])
        for child in n[1]:visit(child,path.rstrip('/')+'/'+dict(child[0])['name'].rstrip(b'\0').decode())
    visit(tree)
    return result


def rejects(tree):
    try:g.validate_interrupts(tree)
    except ValueError:return
    raise AssertionError('Malformed native interrupt graph accepted')


def main():
    raw,_=g.project(BASE,BASE/'.local-build/nx26/gpu-live-20261230/live.dtb',
                    (BASE/'.local-build/nx26/bound-root/kernel.macho.adt').read_bytes())
    tree=nodes(raw);routes=g.validate_interrupts(tree)
    ipcc='/nx721j-gpu-providers/p41';aoss='/nx721j-gpu-providers/p3e'
    assert routes[aoss]==[{'provider':ipcc,'cells':[0,0,1]}]
    for path in ('/arm-io/gpu-smmu',ipcc,'/soc/rsc'):
        assert all(r['provider']=='/arm-io/gic' for r in routes[path])
    bad=copy.deepcopy(tree);del bad[ipcc]['AAPL,phandle'];rejects(bad)
    bad=copy.deepcopy(tree);del bad['/arm-io/gpu-smmu']['interrupt-parent'];rejects(bad)
    bad=copy.deepcopy(tree);bad[aoss]['interrupt-parent']=struct.pack('<I',0xdead);rejects(bad)
    bad=copy.deepcopy(tree);bad[aoss]['interrupts']=bytes(8);rejects(bad)
    bad=copy.deepcopy(tree);bad[ipcc]['AAPL,phandle']=struct.pack('<I',1);rejects(bad)
    bad=copy.deepcopy(tree);bad[ipcc]['#address-cells']=struct.pack('<I',1);rejects(bad)
    bad=copy.deepcopy(tree);del bad[ipcc]['interrupt-controller'];rejects(bad)
    oldfile=BASE/'.local-build/nx26/r10-migration1/gpu-prepare1/build4/progress/gpu-sources/gpu-topology.adt'
    old=nodes(oldfile.read_bytes());rejects(old)
    source=(BASE/'.local-build/nx26/kernel/xnu-src/iokit/Kernel/IODeviceTreeSupport.cpp').read_text()
    assert 'gIODTPHandleKey\n\t        = OSSymbol::withCStringNoCopy("AAPL,phandle")' in source
    functions=source[source.index('static void\nAddPHandle('):source.index('IOReturn\nIODTGetInterruptOptions(')]
    prefix=r'''
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <map>
#include <string>
#include <vector>
#define LIBKERN_RETURNS_NOT_RETAINED
#define LIBKERN_RETURNS_RETAINED
#define OSDynamicCast(type,value) dynamic_cast<type *>(value)
using UInt32=uint32_t;
using IOItemCount=unsigned;
struct OSObject {virtual ~OSObject()=default;void release(){}};
struct OSData:OSObject {
    std::vector<uint8_t> bytes;
    explicit OSData(std::vector<uint8_t> b):bytes(b){}
    unsigned getLength(){return bytes.size();}
    void *getBytesNoCopy(){return bytes.data();}
    static OSData *withBytesNoCopy(void *p,unsigned n){auto *b=static_cast<uint8_t *>(p);return new OSData({b,b+n});}
};
struct OSSymbol:OSObject {
    std::string text;
    static const OSSymbol *withCString(const char *s){auto *p=new OSSymbol;p->text=s;return p;}
};
struct OSArray {
    std::vector<OSObject *> list;
    void setObject(OSObject *p){list.push_back(p);}
    OSObject *getObject(unsigned i){return i<list.size()?list[i]:nullptr;}
};
struct IORegistryEntry:OSObject {
    std::map<std::string,OSData *> props;
    IORegistryEntry *parent=nullptr;
    OSObject *getProperty(const char *key){auto i=props.find(key);return i==props.end()?nullptr:i->second;}
    OSObject *copyProperty(const char *key){return getProperty(key);}
    IORegistryEntry *getParentEntry(int){return parent;}
};
using SymbolKey=const char;
static SymbolKey *gIODTInterruptCellKey="#interrupt-cells";
static SymbolKey *gIODTPHandleKey="AAPL,phandle";
static SymbolKey *gIODTAddressCellKey="#address-cells";
static SymbolKey *gIODTInterruptParentKey="interrupt-parent";
static int gIODTPlane=0;
static OSArray handleValues,handleNodes;
static OSArray *gIODTPHandles=&handleValues,*gIODTPHandleMap=&handleNodes;
static void kprintf(const char *,...){assert(false && "unexpected XNU interrupt fallback");}
'''.replace('const OSSymbol * name','const char * name')
    # OSSymbol keys are interned strings in XNU. The harness models keys as
    # C strings, while executing the original lookup and mapping control flow.
    functions=functions.replace('const OSSymbol * name','const char * name')
    setup='int main(){\nstd::map<std::string,IORegistryEntry *> nodes;\n'
    for path in tree:setup+='nodes['+json.dumps(path)+']=new IORegistryEntry;\n'
    for path,props in tree.items():
        var='nodes['+json.dumps(path)+']'
        if path!='/':setup+=var+'->parent=nodes['+json.dumps(g.parent(path))+'];\n'
        for key in ('#interrupt-cells','AAPL,phandle','#address-cells','interrupt-controller','interrupt-parent','interrupts','reg'):
            if key in props:
                setup+=var+'->props['+json.dumps(key)+']=new OSData({'+','.join(map(str,props[key]))+'});\n'
        setup+='AddPHandle('+var+');\n'
    setup+='assert(FindPHandle(0x10041)==nodes['+json.dumps(ipcc)+']);\n'
    for path,entries in routes.items():
        var='nodes['+json.dumps(path)+']'
        for index,route in enumerate(entries):
            cells=route['cells'];handle=struct.unpack('<I',tree[route['provider']]['AAPL,phandle'])[0]
            setup+='''{OSData *spec=nullptr;const OSSymbol *controller=nullptr;
UInt32 input[]={'''+','.join(map(str,cells))+'''};
assert(IODTFindInterruptParent('''+var+','+str(index)+')==nodes['+json.dumps(route['provider'])+''']);
assert(IODTMapOneInterrupt('''+var+',input,'+str(index)+''',&spec,&controller)==sizeof(input)/4);
assert(spec && spec->getLength()==sizeof(input) && !memcmp(spec->getBytesNoCopy(),input,sizeof(input)));
assert(controller && controller->text=='''+json.dumps('IOInterruptController%08X'%handle)+''');
delete spec;delete controller;}
'''
    setup+='''// Reproduce the old graph's unresolved controller without dereferencing null.
auto *oldAlias=nodes['''+json.dumps(ipcc)+''']->props["AAPL,phandle"];
handleValues.list.clear();handleNodes.list.clear();
nodes['''+json.dumps(ipcc)+''']->props.erase("AAPL,phandle");
for(auto &entry:nodes)AddPHandle(entry.second);
assert(nodes['''+json.dumps(ipcc)+''']->getProperty("#interrupt-cells"));
assert(IODTFindInterruptParent(nodes['''+json.dumps(aoss)+'''],0)==nullptr);
delete oldAlias;
for(auto &entry:nodes){for(auto &property:entry.second->props)delete property.second;delete entry.second;}
}
'''
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp);(p/'interrupts.cpp').write_text(prefix+functions+setup)
        subprocess.run(['xcrun','clang++','-std=c++17','-Wall','-Wextra','-Werror',
                        '-Wno-unused-variable','-Wno-unused-parameter','-fsanitize=address,undefined',
                        str(p/'interrupts.cpp'),'-o',str(p/'interrupts')],check=True)
        subprocess.run([p/'interrupts'],check=True)
    print('PASS actual XNU AddPHandle/FindPHandle/MapOneInterrupt:',sum(map(len,routes.values())),
          'specifiers; old null-parent reproduction and malformed graph refusals')


if __name__=='__main__':main()
