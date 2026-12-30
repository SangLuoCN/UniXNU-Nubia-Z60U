from pathlib import Path
import tempfile,zlib,json,sys
from check_graphics_trace26 import check
from live10.livewire import HEADER,EVENT,HELLO,END

def test(pkg):
    tid=bytes.fromhex(json.loads((pkg/'checks/graphics.json').read_text())['trial_id'])
    def frame(i,items,ident=tid):
        data=b''.join(EVENT.pack(i,*v) for v in items)
        block=HEADER.pack(b'NXLIVE05',ident,i,0,len(items),0,i,END if i else HELLO,0,0,0)
        return block[:60]+zlib.crc32(block+data).to_bytes(4,'little')+data
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)/'cdc.raw'
        def read(data):
            path.write_bytes(data)
            return check(pkg,path)
        first=frame(0,[])
        assert not read(first)['capture_complete']
        rows=[(0x189,0,3,3),(0x1d8,7,(0xe3940000<<32)|4464,(1<<32)|0x30000),
              (0x1de,0,1023<<32,0),(0x1df,0,0,1023),(0x1dc,7,127<<32,127),
              (0x1d7,-1,1,0),(0x1d6,0,0,15)]
        complete=first+frame(1,rows)
        r=read(complete)
        assert r['capture_complete'] and r['timeout'] and not r['hardware_metal_proven']
        assert r['observations']['handoff']=='observed' and r['observations']['mapping']=='observed'
        assert r['observations']['clock_graph']=='check' and r['observations']['rsc']=='missing'
        stages=[(0x100,0,1,512),(0x187,0,0,0),(0x1ee,0,4,3),(0x1e2,0,0,(231000000<<32)|1),
                (0x1e4,0,1,0),(0x188,0,1,0),(0x1ef,0,3,15),(0x1ed,0,1,1),
                (0x1e8,0,(1<<32)|2,200),(0x1ec,0,(1<<32)|200,(201<<32)|200)]
        native=read(first+frame(1,stages))
        assert native['signed_mount_sequence'] and native['matching_backboard_fences']==[200]
        assert native['observations']['provider_claim']=='observed'
        assert not native['hardware_metal_proven'] and not native['dpu_direct_scanout_proven']
        stages[-1]=(0x1ec,0,(1<<32)|200,(201<<32)|199)
        assert not read(first+frame(1,stages))['matching_backboard_fences']
        assert read(first+frame(1,[(0x212,0,0,0)]))['observations']['scalar_pixel_comparison']=='missing'
        pixel=[(0x212,0,0,0),(0x212,0,(1<<32)|64,0)]
        assert read(first+frame(1,pixel))['observations']['scalar_pixel_comparison']=='observed'
        for bad in [(0x212,0,0,1),(0x212,-1,0,0),(0x212,0,(2<<32)|64,1<<32)]:
            assert read(first+frame(1,pixel+[bad]))['observations']['scalar_pixel_comparison']=='check'
        assert not read(complete[:-1])['capture_complete']
        for corrupt in [complete[:-1]+bytes([complete[-1]^1]),frame(0,[],bytes(16))]:
            try:read(corrupt)
            except ValueError:continue
            raise AssertionError('corruption accepted')
    print('PASS RAM11–13 offline typed events, foreign capture, damaged CRC, incomplete tail, timeout and missing stage')
if __name__=='__main__':test(Path(sys.argv[1]))
