"""Project measured NX721J GPU resources into a separate, inactive native ADT.

Native handles are deliberately separate from Linux source handles. The old
UFS/GIC tree and all boot selections remain unchanged. No device I/O here.
"""
import argparse
import copy
import hashlib
import json
import runpy
import struct
from pathlib import Path
from firmware26 import require

LIVE_SHA='007cad57c8c373447b5d047686e09ea9251e49e07f3085d3f0459ca7680d369a'
ARM_BASE=0x1000000
HANDLE_BASE=0x10000
GPU='/soc/qcom,kgsl-3d0@3d00000'
GMU='/soc/qcom,gmu@3d69000'
SOURCES={
    '/arm-io/gpu':GPU,
    '/arm-io/gmu':GMU,
    '/arm-io/gpucc':'/soc/clock-controller@3d90000',
    '/arm-io/gpu-smmu':'/soc/kgsl-smmu@3da0000',
    '/arm-io/kgsl-iommu':'/soc/qcom,kgsl-iommu@3da0000',
    '/gcc':'/soc/clock-controller@100000',
    '/soc/clocks':'/soc/clocks',
    '/soc/syscon':'/soc/syscon@3d99168',
    '/soc/qcom,gdsc':'/soc/qcom,gdsc@3d99108',
    '/soc/rsc':'/soc/rsc@17a00000',
    '/command-db':'/reserved-memory/aop_cmd_db_region@81c60000',
    '/gem-noc':'/soc/interconnect@24100000',
    '/mc-virt':'/soc/interconnect@1',
}
CELLS={'clocks':'#clock-cells','assigned-clocks':'#clock-cells',
       'assigned-clock-parents':'#clock-cells','resets':'#reset-cells',
       'power-domains':'#power-domain-cells','iommus':'#iommu-cells',
       'interconnects':'#interconnect-cells','phys':'#phy-cells',
       'mboxes':'#mbox-cells','dmas':'#dma-cells','io-channels':'#io-channel-cells'}
LISTS={'qcom,bcm-voters','memory-region','hw-ctrl-addr'}
STRING_KEYS={'compatible','reg-names','reg-name','status','label','device_type','model',
             'clock-names','clock-output-names','reset-names','interconnect-names','interrupt-names','power-domain-names',
             'qcom,regulator-names','qcom,resource-name','qcom,bcm-voter-names',
             'regulator-name','qcom,iommu-dma','phy-names','mbox-names','dma-names'}


def cells(data):
    require(len(data)%4==0,'Non-cell property')
    return list(struct.unpack('>'+str(len(data)//4)+'I',data))


def parse_fdt(data):
    require(len(data)>=40,'Short FDT')
    magic,total,off_struct,off_strings,off_mem,version,last,boot,size_strings,size_struct=struct.unpack_from('>10I',data)
    require(magic==0xd00dfeed and total==len(data) and version>=17 and last<=17,'Invalid FDT header')
    require(40<=off_struct<=total-size_struct and 40<=off_strings<=total-size_strings,'FDT section bounds')
    strings=data[off_strings:off_strings+size_strings];at=off_struct;end=at+size_struct
    nodes={};stack=[];finished=False
    while at<end:
        require(at+4<=end,'Truncated FDT token');token=struct.unpack_from('>I',data,at)[0];at+=4
        if token==1:
            zero=data.find(b'\0',at,end);require(zero>=at,'Missing FDT name terminator')
            name=data[at:zero].decode('ascii');require('/' not in name,'Invalid node name')
            require(bool(stack) or not name,'Nonempty FDT root name')
            path=('/'.join(stack+[name])).rstrip('/') or '/'
            require(path not in nodes,'Duplicate FDT node')
            nodes[path]={};stack.append(name);at=(zero+4)&~3
        elif token==2:
            require(stack,'Unexpected FDT end-node');stack.pop()
        elif token==3:
            require(stack and at+8<=end,'FDT property outside a node')
            n,off=struct.unpack_from('>II',data,at);at+=8
            require(off<len(strings) and n<=end-at,'FDT property bounds')
            zero=strings.find(b'\0',off);require(zero>=off,'FDT property name bounds')
            key=strings[off:zero].decode('ascii');path=('/'.join(stack)).rstrip('/') or '/'
            require(key not in nodes[path],'Duplicate FDT property')
            nodes[path][key]=data[at:at+n];at=(at+n+3)&~3
        elif token==4:continue
        elif token==9:
            require(not stack,'Unclosed FDT nodes');finished=True;break
        else:raise ValueError('Unsupported FDT token')
    require(finished and '/' in nodes,'Incomplete FDT')
    return nodes


def parent(path):return path.rsplit('/',1)[0] or '/'
def children(nodes,path):return sorted(p for p in nodes if p!='/' and parent(p)==path)


class Projection:
    def __init__(self,nodes,digest):
        self.nodes=nodes;self.digest=digest;self.paths={v:k for k,v in SOURCES.items()};self.output={};self.mapping={};self.refs=[];self.unrepresented=[]
        # Assign descendants before following phandle edges, so a regulator
        # reached through clocks retains its real native RSC ancestry.
        for path in nodes:
            roots=[r for r in self.paths if path.startswith(r+'/') and r!=GPU]
            if roots:
                root=max(roots,key=len);suffix=path[len(root):]
                parts=[x.split('@')[0].replace('gpu_qtb','gpu-qtb') for x in suffix.split('/') if x]
                self.paths[path]=self.paths[root]+'/'+('/'.join(parts))
        self.handles={}
        for p,props in nodes.items():
            for key in ('phandle','linux,phandle'):
                if key not in props:continue
                value,=cells(props[key]);require(value not in (0,0xffffffff),'Invalid Linux handle')
                require(value not in self.handles or self.handles[value]==p,'Duplicate Linux handle')
                self.handles[value]=p
        self.gic_paths={p for p,v in nodes.items() if b'arm,gic-v3' in v.get('compatible',b'').split(b'\0')}
        require(nodes['/firmware/qcom_scm']['compatible']==b'qcom,scm-v1.1\0qcom,scm\0','SCM source mismatch')
        require(cells(nodes[GPU]['qcom,chipid'])==[0x43051401],'GPU source mismatch')
        require(nodes[GPU]['qcom,gpu-model']==b'Adreno750v2\0','GPU model mismatch')

    def native_handle(self,value):
        require(value in self.handles,'Unresolved Linux handle '+hex(value))
        p=self.handles[value]
        if p not in self.paths:self.paths[p]='/nx721j-gpu-providers/p'+format(value,'x')
        self.emit(p)
        return HANDLE_BASE+value

    def interrupt_parent(self,path):
        # Linux inherits interrupt-parent from ancestors. The projected native
        # ancestry differs, so materialize the measured effective parent.
        current=path
        while True:
            value=self.nodes[current].get('interrupt-parent')
            if value is not None:
                handle,=cells(value)
                require(handle in self.handles,'Unresolved interrupt parent '+path)
                provider=self.handles[handle]
                return 1 if provider in self.gic_paths else self.native_handle(handle)
            require(current!='/','Missing measured interrupt parent '+path)
            current=parent(current)

    def references(self,path,key,value):
        words=cells(value);at=0;out=[]
        while at<len(words):
            handle=words[at];at+=1
            # Linux permits zero placeholders in assigned-clock arrays.
            if handle==0 and key in ('clocks','assigned-clocks','assigned-clock-parents'):
                out.append(0);continue
            require(handle in self.handles,'Unresolved '+path+':'+key+' handle '+hex(handle))
            provider=self.handles[handle];props=self.nodes[provider]
            width=0 if key in LISTS or key.endswith('-supply') else cells(props[CELLS[key]])[0]
            require(width<=16 and width<=len(words)-at,'Provider cell count mismatch')
            self.refs.append(dict(consumer=path,key=key,linux_handle=handle,provider=provider,cells=width))
            out.append(self.native_handle(handle));out.extend(words[at:at+width]);at+=width
        return struct.pack('<'+str(len(out))+'I',*out)

    def registers(self,path,dest,data):
        props=self.nodes[parent(path)]
        ac=cells(props.get('#address-cells',b'\0\0\0\2'))[0]
        sc=cells(props.get('#size-cells',b'\0\0\0\1'))[0]
        require(ac in (1,2) and sc in (0,1,2),'Unsupported source register cells')
        if sc==0:
            values=cells(data);require(len(values)%ac==0,'Malformed index cells')
            return struct.pack('<'+str(len(values))+'I',*values)
        words=cells(data);require(len(words)%(ac+sc)==0,'Malformed register range')
        result=[]
        for at in range(0,len(words),ac+sc):
            address=0;size=0
            for w in words[at:at+ac]:address=(address<<32)|w
            for w in words[at+ac:at+ac+sc]:size=(size<<32)|w
            # RSC child offsets are bus-relative and stay offsets.
            if dest.startswith('/arm-io/'):
                require(address>=ARM_BASE,'GPU register below native bus')
                address-=ARM_BASE
            require(size>0 and address+size<=1<<64,'Invalid register extent')
            result.extend((address,size))
        return struct.pack('<'+str(len(result))+'Q',*result)

    def emit(self,path):
        require(path in self.nodes,'Missing measured node '+path)
        dest=self.paths[path]
        if dest in self.output:return
        props=self.nodes[path];out={'name':dest.rsplit('/',1)[-1].encode()+b'\0'}
        self.output[dest]=out;self.mapping[dest]=path
        out['nx721j,source-path']=path.encode()+b'\0'
        out['k80,source-path']=path.encode()+b'\0'
        if 'phandle' in props:out['k80,source-phandle']=props['phandle']
        out['nx721j,source-fdt-sha256']=bytes.fromhex(self.digest)
        if '@' in path.rsplit('/',1)[-1] and not dest.startswith('/arm-io/'):
            out['AAPL,unit-string']=path.rsplit('@',1)[1].encode()
        for key,value in props.items():
            if key in ('name','linux,phandle'):continue
            if key.endswith('-parent-supply'):
                import p0_26
                import gpu_arc26
                if p0_26.arguments() and key in gpu_arc26.PARENTS and path.startswith(gpu_arc26.PREFIX):
                    require(path.endswith('/'+gpu_arc26.PARENTS[key]) and 'vin-supply' not in props,
                            'Duplicate or misplaced ARC parent')
                    out['vin-supply']=self.references(path,key,value)
                    continue
            if len(key.encode())>31:
                self.unrepresented.append(dict(path=path,key=key,value_hex=value.hex(),reason='exceeds native ADT key width'))
                continue
            if key=='phandle':
                h,=cells(value);out[key]=struct.pack('<I',HANDLE_BASE+h)
                out['nx721j,linux-phandle']=value
                if '#interrupt-cells' in props:
                    # IODT AddPHandle/FindPHandle uses only AAPL,phandle.
                    out['AAPL,phandle']=out[key]
            elif key=='interrupt-parent':
                h,=cells(value);require(h in self.handles,'Unknown interrupt parent')
                out[key]=struct.pack('<I',1 if self.handles[h] in self.gic_paths else self.native_handle(h))
            elif key=='reg':out[key]=self.registers(path,dest,value)
            elif key in CELLS or key in LISTS or key.endswith('-supply'):
                out[key]=self.references(path,key,value)
            elif key in STRING_KEYS or not value:
                out[key]=value
            else:
                # Numeric native properties use little-endian cells. Preserve
                # non-cell data; source GPU bus tables are emitted separately BE.
                out[key]=struct.pack('<'+str(len(value)//4)+'I',*cells(value)) if len(value)%4==0 else value
        if 'interrupts' in props:
            out['interrupt-parent']=struct.pack('<I',self.interrupt_parent(path))
        for child in ([] if path==GPU else children(self.nodes,path)):
            name=child.rsplit('/',1)[1];base=name.split('@')[0].replace('gpu_qtb','gpu-qtb')
            self.paths.setdefault(child,dest+'/'+base)
            require(self.paths[child] not in self.output or self.mapping[self.paths[child]]==child,'Native child collision')
            self.emit(child)

    def bus_source(self):
        # This subtree is a provenance projection. Its Linux cells stay BE;
        # it is not published as a hardware provider or a clock controller.
        dest='/gpu-bus-source';p=self.nodes[GPU]
        keep=('interconnects','interconnect-names','qcom,bus-table-ddr','qcom,bus-table-ddr8')
        self.output[dest]={'name':b'gpu-bus-source\0','compatible':b'unixnu,k80-gpu-bus-source\0',
            'k80,source-path':GPU.encode()+b'\0','k80,fdt-sha256':bytes.fromhex(self.digest),
            **{k:p[k] for k in keep if k in p}}
        self.mapping[dest]=GPU
        def raw(path,dst):
            self.output[dst]={'name':dst.rsplit('/',1)[-1].encode()+b'\0',**self.nodes[path]}
            self.mapping[dst]=path
            for c in children(self.nodes,path):raw(c,dst+'/'+c.rsplit('/',1)[-1])
        bins=GPU+'/qcom,gpu-pwrlevel-bins'
        require(bins in self.nodes,'Missing live GPU frequency bins');raw(bins,dest+'/qcom,gpu-pwrlevel-bins')

    def build(self):
        for path in SOURCES.values():self.emit(path)
        # Keep the source-provenance field names consumed by the existing ICC
        # interface; their values come exclusively from this measured device.
        for dest in ('/gem-noc','/mc-virt'):
            source=self.nodes[SOURCES[dest]];out=self.output[dest]
            out['k80,source-path']=SOURCES[dest].encode()+b'\0'
            for key,original in [('k80,source-phandle','phandle'),
                ('k80,source-icc-cells','#interconnect-cells'),
                ('k80,source-voters','qcom,bcm-voters'),
                ('k80,source-voter-names','qcom,bcm-voter-names'),
                ('k80,source-reg-be','reg'),('k80,source-clocks','clocks'),
                ('k80,source-clock-names','clock-names')]:
                if original in source:out[key]=source[original]

        self.bus_source()
        soc={'name':b'soc\0'}
        if 'phandle' in self.nodes['/soc']:
            h,=cells(self.nodes['/soc']['phandle']);soc['phandle']=struct.pack('<I',HANDLE_BASE+h)
        import p0_26
        if p0_26.native():
            # registers() encodes 64-bit address AND size. IODTGetCellCounts
            # defaults to 2+1 when the parent omits #size-cells (RAM11).
            soc.update({'#address-cells':struct.pack('<I',2),'#size-cells':struct.pack('<I',2)})
            require(self.output['/soc/rsc']['reg']==struct.pack('<6Q',
                    0x17a00000,65536,0x17a10000,65536,0x17a20000,65536),'RSC ranges changed')
        self.output['/soc']=soc
        self.mapping['/soc']='/soc'
        xo=self.output['/soc/clocks/xo_board']
        self.output['/board-xo']={k:v for k,v in xo.items() if k not in ('phandle','nx721j,linux-phandle','k80,source-phandle')}
        self.output['/board-xo']['name']=b'board-xo\0'
        self.mapping['/board-xo']='/soc/clocks/xo_board'
        self.output['/firmware/qcom_scm']={'name':b'qcom_scm\0','compatible':self.nodes['/firmware/qcom_scm']['compatible']}
        self.mapping['/firmware/qcom_scm']='/firmware/qcom_scm'
        return self.output


def encode_tree(api,nodes):
    paths=set(nodes)
    for path in list(paths):
        while path!='/':path=parent(path);paths.add(path)
    def make(path):
        props=nodes.get(path,{'name':path.rsplit('/',1)[-1].encode()+b'\0'})
        return api['encode_node'](list(props.items()),[make(p) for p in sorted(paths) if p!='/' and parent(p)==path])
    return make('/')


def validate_interrupts(nodes):
    """Use XNU's controller lookup keys, never Linux phandle as a fallback.

    This projection has explicit direct-parent specifiers and no interrupt-map.
    Refuse unresolved parents before IODTGetICellCounts can dereference them.
    """
    def word(value,why):
        require(len(value)==4,why)
        return struct.unpack('<I',value)[0]
    providers={}
    for path,props in nodes.items():
        if '#interrupt-cells' not in props or 'AAPL,phandle' not in props:continue
        handle=word(props['AAPL,phandle'],'Invalid native interrupt handle '+path)
        require(handle and handle not in providers,'Duplicate native interrupt handle '+path)
        providers[handle]=path
    result={}
    for path,props in nodes.items():
        if 'interrupts' not in props:continue
        require('interrupt-map' not in props and 'AAPL,interrupts' not in props,
                'Unsupported interrupt translation at '+path)
        handles=props.get('interrupt-parent',b'')
        require(handles and len(handles)%4==0,'Missing native interrupt parent '+path)
        values=struct.unpack('<'+'I'*(len(handles)//4),handles)
        raw=props['interrupts'];require(raw and len(raw)%4==0,'Invalid interrupt bytes '+path)
        offset=0;index=0;routes=[]
        while offset<len(raw):
            handle=values[index] if index<len(values) else values[0]
            require(handle in providers,'Unresolved AAPL,phandle interrupt parent '+path)
            provider=providers[handle];p=nodes[provider]
            require(p.get('interrupt-controller')==b'' and 'interrupt-map' not in p,
                    'Unsupported native interrupt provider '+provider)
            width=word(p['#interrupt-cells'],'Invalid interrupt cell count '+provider)
            address=word(p.get('#address-cells',bytes(4)),'Invalid interrupt address count '+provider)
            require(0<width<=16 and address==0 and offset+4*width<=len(raw),
                    'Invalid native interrupt specifier '+path)
            routes.append({'provider':provider,'cells':list(struct.unpack_from('<'+'I'*width,raw,offset))})
            offset+=4*width;index+=1
        result[path]=routes
    return result


def project(base,live,original):
    raw=live.read_bytes();digest=hashlib.sha256(raw).hexdigest();require(digest==LIVE_SHA,'Unreviewed live GPU tree')
    source=parse_fdt(raw);projection=Projection(source,digest);extra=projection.build()
    api=runpy.run_path(str(base/'references/UniXNU-zorn/scripts/build-zorn-ios26-adt.py'))
    tree,end=api['parse_adt'](original);require(end==len(original),'Invalid original ADT')
    def flatten(n,path='/'):
        out={path:dict(n[0])}
        for c in n[1]:
            name=dict(c[0])['name'].rstrip(b'\0').decode()
            out.update(flatten(c,path.rstrip('/')+'/'+name))
        return out
    old=flatten(tree);new=copy.deepcopy(old)
    for path,props in extra.items():
        if path in ('/arm-io/gpu','/arm-io/gmu'):
            import p0_26
            if p0_26.mapped():
                from gpu_mapping26 import project_apertures
                props['reg-names']=project_apertures(path.split('/')[-1],props,old[path],ARM_BASE)
            # Keep the already validated MMIO,IRQ and firmware bounds intact.
            for key in ('reg','interrupts','interrupt-names','interrupt-parent'):
                if key in old[path]:props[key]=old[path][key]
            new[path].update(props)
        elif path=='/firmware/qcom_scm':new[path].update(props)
        else:require(path not in old,'Unexpected existing GPU dependency '+path);new[path]=props
    import p0_26
    if p0_26.qtb():
        import gpu_qtb26
        gpu_qtb26.project(new,source)
    result=encode_tree(api,new)
    # Every non-GPU node is compared, including original UFS/SMMU handles.
    for path,props in old.items():
        if path not in extra:require(new[path]==props,'Unrelated node changed '+path)
    handles={}
    for path,props in new.items():
        for key in ('phandle','AAPL,phandle'):
            if key in props and len(props[key])==4:
                value=struct.unpack('<I',props[key])[0]
                require(value not in handles or handles[value]==path,'Native phandle collision')
                handles[value]=path
    for edge in projection.refs:
        value=HANDLE_BASE+edge['linux_handle']
        require(value in handles,'Native reference has no provider '+hex(value))
    interrupts=validate_interrupts(new)
    report=dict(source_sha256=digest,adt_sha256=hashlib.sha256(result).hexdigest(),
        native_handle_base=HANDLE_BASE,native_nodes=len(extra),references=len(projection.refs),
        mapping=projection.mapping,reference_edges=projection.refs,
        native_interrupt_routes=interrupts,
        root_storage_and_boot_args_preserved=True,gpu_activation=False,
        unrepresented_properties=projection.unrepresented,
        consumer_source_tables_rebuilt=False,hardware_validated=False)
    return result,report


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--workspace',type=Path,default=Path(__file__).resolve().parents[3])
    p.add_argument('--output',type=Path,required=True);a=p.parse_args();base=a.workspace.resolve()
    raw,report=project(base,base/'.local-build/nx26/gpu-live-20261230/live.dtb',(base/'.local-build/nx26/bound-root/kernel.macho.adt').read_bytes())
    a.output.mkdir(exist_ok=False,parents=True);(a.output/'gpu-topology.adt').write_bytes(raw)
    (a.output/'gpu-topology.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k not in ('mapping','reference_edges')},indent=2))
if __name__=='__main__':main()
