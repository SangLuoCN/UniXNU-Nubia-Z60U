"""Check the native K80 overlay encoder and reconstruct a host-side sparse Data seed."""
import hashlib
import json
import struct
import zlib


def require(value, msg):
    if not value:
        raise ValueError(msg)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def build(install, work):
    dest = work/'data'
    dest.mkdir(parents=True, exist_ok=True)
    md = install['stage_build_data_header'](work)
    md.pop('unixnu_relative_lba', None)
    (dest/'data-header-manifest.json').write_text(json.dumps(md, indent=2)+'\n')

    def save(name, b):
        p = dest/name
        if not p.exists():
            with p.open('xb') as f:
                f.write(b)
        require(p.read_bytes() == b, name)
        return sha(b)

    seed = install['extract_embedded_seed_bytes']()
    require(sha(seed)=='3fc25a8df5a044c3cac30b594a61b448c812d329ca3ff2c6c6634612f1edceb4','seed identity')
    magic,v,bs,size,n=struct.unpack_from('<8sIIQQ',seed)
    require((magic,v,bs,size,n)==(b'DBRDISK1',1,4096,4<<30,8),'seed geometry')
    pieces=[]
    at=32+16*n
    end=0
    for i in range(n):
        off,length=struct.unpack_from('<QQ',seed,32+16*i)
        require(off>=end and off%bs==length%bs==0 and length and off+length<=size and at+length<=len(seed),'extent')
        pieces.append((off,seed[at:at+length]))
        at+=length
        end=off+length
    require(at==len(seed) and end==size,'packed length')
    img=dest/'NX721J-23G90-Data-seed.hfsx'
    if not img.exists():
        with img.open('xb') as f:
            f.truncate(size)
            for addr,b in pieces:
                f.seek(addr)
                f.write(b)
    require(img.stat().st_size==size,'logical size')
    pages=size//bs
    full=hashlib.sha256()
    with img.open('rb') as f:
        zero=bytes(4<<20)
        for addr,b in pieces:
            while f.tell()<addr:
                want=zero[:min(len(zero),addr-f.tell())]
                require(f.read(len(want))==want,'sparse gap')
                full.update(want)
            require(f.read(len(b))==b,'extent check')
            full.update(b)
        for location in (1024,size-1024):
            f.seek(location)
            vh=f.read(512)
            require(vh[:4]==b'HX\x00\x05' and struct.unpack_from('>II',vh,40)==(bs,pages),'HFSX geometry')
    head=struct.pack('<8sIIQ32sI',b'SHNGDATA',1,64,pages,hashlib.sha256(seed).digest(),1)
    head+=struct.pack('<I',zlib.crc32(head))+bytes(bs-64)
    bb=(pages+bs*8-1)//(bs*8)
    init=head+bytes(bs*bb)
    record={'type':'K80 retained Data seed only, no root, no physical LBAs','seed_sha256':save('seed.dbrdisk',seed),
            'extents':[(a,len(b)) for a,b in pieces],'data_bytes':size,'volume':img.name,'data_sha256':full.hexdigest(),
            'primary_and_alternate':'HFSX 5','block_size':bs,'data_blocks':pages,'bitmap_blocks':bb,
            'overlay_header_sha256':save('shngdata-header.bin',head),
            'overlay_init_sha256':save('shngdata-init-33blocks.bin',init)}
    (dest/'manifest.json').write_text(json.dumps(record,indent=2)+'\n')
    require(record['overlay_init_sha256'] == '2eb1b9053508e9e8567efdb2cab238ffc7f5353f85a9b5569647071052c67975', 'header vector')
    require(record['data_sha256'] == 'b40a70d40bb06248ff015450227be413263ee4474df6e8dcb50abf9b7cac2df1', 'seed image vector')
    print('PASS K80 Data seed and empty overlay', img)
