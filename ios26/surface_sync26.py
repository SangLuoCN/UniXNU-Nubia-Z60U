"""Verify the compatibility switch against the deployed, unmodified 23G90 cache."""
from pathlib import Path
import bisect
import json
import struct
import tempfile
import mac_root
from firmware26 import require,sha

CACHE_UUID='46e741b70e753f19a3080464f4140b00'
CA_UUID='8f1e0b3fadd63710a790009333597ab4'


def verify(base,kernel):
    raw=kernel.read_bytes()
    require(b'exec_env\0' in raw and b'exec: %.*s gets %s (exec_env)' in raw,
            'Kernel lacks the existing per-process environment channel')
    source=(base/'.local-build/nx26/kernel/xnu-src/bsd/kern/kern_exec.c').read_text()
    require('static char rule[96];' in source and
            'strncmp(rule, imgp->ip_ndp->ni_cnd.cn_nameptr, (size_t)(colon - rule)) == 0' in source,
            'Exec environment implementation drift')
    root=base/'Z60U-output/NX721J-iOS26.6.2/root/ios26-root.hfsx'
    with tempfile.TemporaryDirectory(dir=kernel.parent.parent) as tmp:
        mount=Path(tmp)/'readonly-root'
        with mac_root.image(root,mount,raw=True):
            directory=mount/'System/Cryptexes/OS/System/Library/Caches/com.apple.dyld'
            main=(directory/'dyld_shared_cache_arm64e').read_bytes()
            require(main[88:104].hex()==CACHE_UUID,'Wrong 23G90 cache identity')
            mappings=[]
            for f in directory.glob('dyld_shared_cache_arm64e*'):
                if f.name.endswith(('.atlas','.symbols')):continue
                with f.open('rb') as stream:header=stream.read(4096)
                if not header.startswith(b'dyld_v1'):continue
                off,count=struct.unpack_from('<II',header,16)
                require(off+count*32<=len(header),'Cache mapping header bounds')
                for i in range(count):
                    address,size,fileoff,_,_=struct.unpack_from('<QQQII',header,off+32*i)
                    mappings.append((address,address+size,f,fileoff))
            mappings.sort();keys=[r[0] for r in mappings]
            def read(address,size):
                i=bisect.bisect_right(keys,address)-1
                require(i>=0,'Cache address below mapped range')
                lo,hi,path,fileoff=mappings[i]
                require(lo<=address<=address+size<=hi,'Cache evidence bounds')
                with path.open('rb') as stream:
                    stream.seek(fileoff+address-lo);data=stream.read(size)
                require(len(data)==size,'Short original cache evidence');return data
            off,count=struct.unpack_from('<QQ',main,136);images=[]
            for i in range(count):
                identity,address,size,path=struct.unpack_from('<16sQII',main,off+32*i)
                name=main[path:main.index(0,path)].decode()
                if name=='/System/Library/Frameworks/QuartzCore.framework/QuartzCore':
                    images.append((identity.hex(),address))
            require(images==[(CA_UUID,0x183ed3000)],'Wrong QuartzCore build')
            key=b'CA_DISABLE_ASYNCHRONOUS\0'
            require(read(0x18427a23f,len(key))==key,'Missing native policy key')
            ptr,=struct.unpack('<Q',read(0x1e61fefd0,8))
            require((ptr&((1<<34)-1))+0x180000000==0x18427a23f,'Debug option table mismatch')
            require((0x1e61fefd0-0x1e61fede8)//8==61,'Debug option index changed')
            def words(address,expected):
                require(read(address,len(expected)*4)==struct.pack('<'+'I'*len(expected),*expected),
                        'QuartzCore policy instruction mismatch '+hex(address))
            # init_debug reads each named option into ca_debug_options[index].
            words(0x183f99f44,[0xf8777b01,0x6f00e400,0xaa1303e0,0x9400bc40,
                                0x1e202008,0x1a9f07e8,0x38376a88])
            # CADefaultsGetFloat first reads the named environment variable.
            words(0x183fc9084,[0xaa0103e0,0x94b0896a,0xb4000080,0x94b08824])
            # LayerHost decoder: option 61 clears renders-asynchronously bit 10.
            words(0x183fb7ae8,[0xd0346f08,0x3952a509,0xb9400e68,0x7100053f,0x54000380])
            words(0x183fb7b68,[0x12157908,0xb9000e68])
            # Keep the original assertion: this policy does not remove checks.
            assertion=b'found != slist->end ()\0'
            require(read(0x184263f30,len(assertion))==assertion,
                    'Original surface assertion bytes changed')
    import p0_26
    if p0_26.snapshot():
        require(b'CA_DISABLE_ASYNCHRONOUS=1' not in raw,'Unexpected forced synchronous UI')
        return dict(cache_uuid=CACHE_UUID,quartzcore_uuid=CA_UUID,
                    environment=None,process=None,forced_synchronous_ca=False,
                    original_assertion_retained=True,framework_bytes_modified=False)
    return dict(cache_uuid=CACHE_UUID,quartzcore_uuid=CA_UUID,
                environment='CA_DISABLE_ASYNCHRONOUS=1',process='backboardd',
                debug_option_index=61,decoded_layer_flag_cleared='0x400',
                original_assertion_retained=True,framework_bytes_modified=False,
                device_writes_performed=False,kernel_sha256=sha(kernel))
