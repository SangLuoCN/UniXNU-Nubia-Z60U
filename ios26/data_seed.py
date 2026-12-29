"""Check the native K80 overlay encoder and reconstruct a host-side sparse Data seed."""
import hashlib
import json
import struct
import subprocess
import tempfile
import zlib
from pathlib import Path


INIT_SHA256 = 'b898465fa0cab274bf42b6b83cd77b9d36e2f3e32a67686d58db704b100395ff'


def require(value, msg):
    if not value:
        raise ValueError(msg)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def storage_id(size, pieces):
    """Mirror SeedDisk.h for this 4 GiB sparse Data disk, independent of packing."""
    require(size == 4 << 30, 'unsupported Data size')
    digest = hashlib.sha256(b'SHNGSEED2' + struct.pack('<Q', size))
    for offset, extent in pieces:
        for pos in range(0, len(extent), 4096):
            page = extent[pos:pos + 4096]
            if any(page):
                digest.update(struct.pack('<Q', (offset + pos) // 4096))
                digest.update(page)
    return digest.digest()


def validate_metadata(ref, init):
    """Run the actual K80 consumer with the compiled-in seed, then check the host pin."""
    require(len(init) == 33 * 4096, 'Data metadata length')
    with tempfile.TemporaryDirectory() as tmp:
        checker = Path(tmp) / 'check-data'
        subprocess.run([
            'xcrun', 'clang++', '-std=c++17', '-Wall', '-Wextra', '-Werror', '-O2',
            '-I', ref / 'native/ios26/storage', Path(__file__).with_name('check_data_seed26.cpp'),
            '-o', checker,
        ], check=True)
        result = subprocess.run([checker], input=init, check=False)
        require(
            result.returncode == 0,
            'K80 rejected Data metadata (consumer exit %d). '
            'Generate current artifacts with host26.py data --output <fresh-directory> '
            'and select <fresh-directory>/data with --data-dir when running test/root; '
            'keep prior deployment artifacts unchanged.' % result.returncode,
        )
    require(sha(init) == INIT_SHA256, 'Data metadata differs from the 23G90 reference')


def build(install, work):
    dest = work/'data'
    dest.mkdir(parents=True, exist_ok=True)

    def save(name, b):
        p = dest/name
        if not p.exists():
            with p.open('xb') as f:
                f.write(b)
        require(p.read_bytes() == b, name)
        return sha(b)

    seed = install['extract_embedded_seed_bytes']()
    require(sha(seed)=='3fc25a8df5a044c3cac30b594a61b448c812d329ca3ff2c6c6634612f1edceb4','packed seed file')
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
    identity = storage_id(size, pieces)
    pages = size // bs
    bb = (pages + bs * 8 - 1) // (bs * 8)
    head = struct.pack('<8sIIQ32sI', b'SHNGDATA', 1, 64, pages, identity, 1)
    head += struct.pack('<I', zlib.crc32(head)) + bytes(bs - 64)
    init = head + bytes(bs * bb)
    # Exercise the stock encoder without publishing its packed-file digest as a disk ID.
    with tempfile.TemporaryDirectory() as tmp:
        encoder = Path(tmp) / 'encode-data-header'
        subprocess.run([
            'xcrun', 'clang++', '-std=c++17', '-Wall', '-Wextra', '-Werror', '-O2',
            '-I', install['REPO'] / 'native/ios26/storage',
            install['RAMBLOCK_DIR'] / 'encode-data-header.cpp', '-o', encoder,
        ], check=True)
        require(subprocess.check_output([encoder, identity.hex(), '4']) == head, 'K80 header codec')
    validate_metadata(install['REPO'], init)
    for name, expected in [('shngdata-header.bin', head), ('shngdata-init-33blocks.bin', init)]:
        path = dest / name
        require(not path.exists() or path.read_bytes() == expected,
                f'{name} differs, preserve prior deployment and use a fresh output directory')
    img=dest/'NX721J-23G90-Data-seed.hfsx'
    if not img.exists():
        with img.open('xb') as f:
            f.truncate(size)
            for addr,b in pieces:
                f.seek(addr)
                f.write(b)
    require(img.stat().st_size==size,'logical size')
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
    require(full.hexdigest() == 'b40a70d40bb06248ff015450227be413263ee4474df6e8dcb50abf9b7cac2df1', 'seed image vector')
    record={'type':'K80 retained Data seed only, no root, no physical LBAs','seed_sha256':save('seed.dbrdisk',seed),
            'seed_identity':identity.hex(),
            'extents':[(a,len(b)) for a,b in pieces],'data_bytes':size,'volume':img.name,'data_sha256':full.hexdigest(),
            'primary_and_alternate':'HFSX 5','block_size':bs,'data_blocks':pages,'bitmap_blocks':bb,
            'overlay_header_sha256':save('shngdata-header.bin',head),
            'overlay_init_sha256':save('shngdata-init-33blocks.bin',init)}
    (dest/'manifest.json').write_text(json.dumps(record,indent=2)+'\n')
    md = dict(seed_bytes=len(seed), seed_sha256=sha(seed), seed_identity=identity.hex(), data_gib=4,
              header_path=str(dest/'shngdata-header.bin'), header_bytes=len(head), header_sha256=sha(head),
              init_33blocks_path=str(dest/'shngdata-init-33blocks.bin'), init_33blocks_bytes=len(init),
              init_33blocks_sha256=sha(init))
    (dest/'data-header-manifest.json').write_text(json.dumps(md, indent=2)+'\n')
    print('PASS K80 Data seed and empty overlay', img)
