"""RAM4: present the installed 23G90 Data read-only through a private K80 page overlay."""
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

import setup_ram26 as ram
from firmware26 import require,sha,revision
from setup_ram26 import K80,KERNEL,PATCH,DRIVER,replace
import sources

HERE=Path(__file__).resolve().parent
ARG='nx721j-cow-data=1'
META='85c215edbdd24cddedc9d148e63a7d75d9900593928e92c450244a490421575b'
STORE='ZornPersistentRamBlockStore26.inc'
SLOT=Path('storage-objs/NativeRamBlock.cpo')
MARKER=b'NX721J RAM4 populated read-only base'
SNAP=HERE/'RAM3-BASE-23G90.json'
FIRST='1ec47eb95d82ee0ef00694735a4924d623eb0a1ea9bb2afc0c30ea57af4b83f7'


def base_proof():
    require(revision(K80)==sources.K80 and sha(SNAP)=='bffbfaa8796f3be67a5731d55f7af0e6744c0a3d6b72a3c9272009638292bbde','Changed K80 or Data cohort')
    proof=json.loads(SNAP.read_text())
    require(proof['metadata_sha256']==META and proof['first_page_sha256']==FIRST
            and all(proof['unchanged_vs_previous'].values()) and proof['mask']=='0x3ffffffeffff7',
            'Unexpected recovered Data base')
    return proof


def store_text():
    # Same K80 control as build-writable.py, with no write-through boot option.
    text=(KERNEL/'xnu-src/EXTERNAL_HEADERS/zorn26'/STORE).read_text()
    require(text.count('#ifdef ZORN_POPULATED_MIGRATION_CONTROL')==2,'Missing K80 write prohibitions')
    a=text.index('    unsigned ro = 0, rw = 0;')
    b=text.index('\n}',a)
    text=text[:a]+'''    int enable=0, reject=0;
    if (!PE_parse_boot_argn("nx721j-cow-data",&enable,sizeof(enable)) || enable!=1 ||
        PE_parse_boot_argn("zorn26_data_write",&reject,sizeof(reject)) ||
        PE_parse_boot_argn("zorn26_retained_data_ro",&reject,sizeof(reject)) ||
        PE_parse_boot_argn("zorn26_migration_ram_data",&reject,sizeof(reject)) ||
        PE_parse_boot_argn("sheng-data-reset",&reject,sizeof(reject))) return 0;
    return 2; // PID1 HFS mount ABI, not permission to persist writes.
''' + text[b:]
    a=text.index('    if (!buffer || (!offset && write)')
    b=text.index('    if (result != kIOReturnSuccess) writableClosed',a)
    text=text[:a]+'''    if (write || !buffer || !zornDataRangeWithin(offset,blocks,writableBlocks) ||
        blocks>kDataMax/4096 || !gHost.ready || !gHost.lock) return false;
    IOLockLock(gHost.lock);
    IOReturn result=kIOReturnNotPermitted;
    if (writableReadyLocked())
        result=read4kLocked(0,static_cast<uint32_t>(writableFirst+offset),blocks,buffer);
''' + text[b:]
    a=text.index('extern "C" int native_ufs_store_sync()\n{')
    text=text[:a]+'''extern "C" int native_ufs_store_sync() { return 0; }
'''
    return '#define ZORN_POPULATED_MIGRATION_CONTROL 1\n'+text


def compile_store(d):
    (d/STORE).write_text(store_text())


def overlay_source():
    # No host-generated replacement pages. HFSX replays its own journal into RAM.
    ref=(PATCH/'ZornPopulatedMigrationMedia26.inc').read_text()
    start=ref.index('static constexpr uint64_t migrationOverlayLimit')
    a=ref.index('bool NativeRamBlock::importMigrationPages()')
    b=ref.index('uint64_t NativeRamBlock::migrationIO',a)
    text=ref[:ref.index('static const uint8_t zornMigrationRecords')]+ref[start:a]+ref[b:]
    text=replace(text,"    struct Operations {","    struct Operations : BaseReader {")
    text=replace(text,"        NativeRamBlock &owner;","")
    text=replace(text,"        uint8_t *allocate() { return owner.allocateMigrationPage(); }",
                 "        bool base(uint32_t i,uint8_t *out) { return owner.migrationBase(i,out); }")
    text=replace(text,"    } ops = {*this, *buffer};","    } ops = {{*this}, *buffer};")
    text=replace(text,"    auto base = [this](uint32_t i, uint8_t *out) { return migrationBase(i, out); };","")
    return replace(text,"ZornMigrationData::transfer(sparse, write, offset, bytes, stage, base, ops, error)",
                   "NXDesktop26::transfer(sparse,write,offset,bytes,stage,kStagePages,ops,error,nxStats)")


def driver_text():
    text=DRIVER.read_text()
    text=replace(text,'#include "DirectDisk.h"', '''#include "DirectDisk.h"
#include "NX721JDesktop26.h"
static NXDesktop26::Stats nxStats;
extern "C" void nxDesktopCounters(uint64_t *out) {
  out[0]=__atomic_load_n(&nxStats.runs,__ATOMIC_RELAXED);
  out[1]=__atomic_load_n(&nxStats.pages,__ATOMIC_RELAXED);
  out[2]=__atomic_load_n(&nxStats.full,__ATOMIC_RELAXED);
  out[3]=__atomic_load_n(&nxStats.homeReads,__ATOMIC_RELAXED);
  out[4]=__atomic_load_n(&nxStats.homeWrites,__ATOMIC_RELAXED);
}
extern "C" void nx6_emit(unsigned,int,uint64_t,uint64_t);
extern "C" void nx26_diag_lane(unsigned,unsigned);
static unsigned nxCowStage;
extern "C" unsigned zorn26_isolated_data_stage() {
    return __atomic_load_n(&nxCowStage,__ATOMIC_ACQUIRE);
}
static void nxCowProgress(unsigned stage) {
    const unsigned prev=__atomic_exchange_n(&nxCowStage,stage,__ATOMIC_ACQ_REL);
    if (prev!=stage) {
        nx6_emit(0x180,0,stage,prev);
        nx26_diag_lane(1,0xa0+stage);
    }
}''')
    text=replace(text,'  void persistFailed()', '''  bool migrationBase(uint32_t,uint8_t *);
  uint8_t *allocateMigrationPage();
  struct BaseReader {
      NativeRamBlock &owner;
      bool present(uint32_t i) const {
          return owner.overlay.active && owner.overlay.readOnly && i<owner.overlay.pages && owner.overlay.has(i);
      }
      bool fetch(uint32_t i,unsigned n,uint8_t *out) {
          StoreOps store;
          return store.read(persist::pageBlock(owner.overlay.pages,i),n,out);
      }
      uint8_t *allocate() { return owner.allocateMigrationPage(); }
  };
  uint64_t migrationIO(IOMemoryDescriptor *,bool,uint64_t,uint64_t,bool &);
  void persistFailed()''')
    text=replace(text,'return native_ufs_store_write(b, n, s);','return false;')
    text=replace(text,'return native_ufs_store_sync();','return false;')
    text=replace(text,' && &native_ufs_store_write &&\n        &native_ufs_store_sync && &native_ufs_store_gpt_check',
                 ' && &native_ufs_store_gpt_check')
    text=replace(text,'overlay.readOnly = mode == 1;', 'overlay.readOnly = true;')
    text=replace(text,'      if (native_ufs_store_mode() == 2 && (directFailed || !native_ufs_store_sync()))\n        status = kIOReturnIOError;',
                 '      // The gate covers all volatile writes. No backing-store sync.')
    text=replace(text,'  if (storeMode != 1 && storeMode != 2) return false;', '''  nxCowProgress(1);
  if (storeMode != 2) return false;
  nxCowProgress(2);''')
    for statement,stage in [('  if (!IOBlockStorageDevice::start(provider)) return false;',3),
                            ('  if (!map) return false;',4),('  if (loaderSeed) return false;',5),
                            ('  struct ImportOps {',6),('  capacity = logical / 512;',8),
                            ('  // K80\'s trigger fires after UFS root registration. Validate and attach',9),
                            ('  registerService();',10)]:
        mark='  nxCowProgress(%d);'%stage
        text=replace(text,statement,mark+'\n'+statement if stage in (6,9,10) else statement+'\n'+mark)
    text=replace(text,'  if (!big.index || !big.page || !seedImportSparse(big, seed, bytes, ops)) return false;',
                 '''  if (!big.index || !big.page) return false;
  nxCowProgress(7);
  if (!seedImportSparse(big, seed, bytes, ops)) return false;''')
    a=text.index('  if (!direct || overlay.readOnly != (storeMode == 1)')
    b=text.index('  memcpy(native_ram_block_seed_sha256',a)
    text=text[:a]+'''  if (!direct || !overlay.readOnly || !overlay.active || native_data_persist_state!=2 ||
      !overlayBits || !stage || overlay.pages!=logical/4096 || overlay.generation!=1) return false;
  // Bind the header and bitmap to the known bootable Data cohort, without
  // embedding any Data file, journal content or mobile identifiers.
  static const uint8_t expected[32]={''' + ','.join(map(str,bytes.fromhex(META))) + '''};
  StoreOps source;
  if (!source.read(0,1,stage)) return false;
  uint8_t digest[32];
  SHA256_Init(&context);
  SHA256_Update(&context,stage,4096);
  SHA256_Update(&context,overlayBits,32*4096);
  SHA256_Final(digest,&context);
  if (memcmp(digest,expected,sizeof(digest))) {
      nx6_emit(0x190,1,overlay.present,overlay.generation);
      return false;
  }
  static const uint8_t firstPage[32]={''' + ','.join(map(str,bytes.fromhex(FIRST))) + '''};
  if (!migrationBase(0,stage)) return false;
  SHA256_Init(&context);SHA256_Update(&context,stage,4096);SHA256_Final(digest,&context);
  if (memcmp(firstPage,digest,sizeof(digest))) {
      nx6_emit(0x190,2,overlay.present,overlay.generation);
      return false;
  }
  sparse.bytes=big.bytes;
  sparse.pages=static_cast<uint8_t **>(IOMallocZero((sparse.bytes/4096)*sizeof(uint8_t *)));
  if (!sparse.pages) return false;
  nx6_emit(0x190,0,overlay.present,overlay.generation);
  struct HomeOps : BaseReader {
      SHA256_CTX sha;
      void hash(uint8_t *page,unsigned n) { SHA256_Update(&sha,page,n); }
      void release(uint8_t *page) { IOFree(page,4096); }
      bool match() {
          uint8_t actual[32];
          const uint8_t wanted[32]={182,88,173,175,97,96,87,161,89,46,119,178,100,124,191,134,117,188,100,71,198,32,30,126,175,78,32,166,44,193,111,252};
          SHA256_Final(actual,&sha);
          return memcmp(actual,wanted,sizeof(actual))==0;
      }
  } homeOps={{*this},{}};
  SHA256_Init(&homeOps.sha);
  int homeStatus=NXDesktop26::prepare(sparse,stage,kStagePages,homeOps);
  nx6_emit(0x19c,homeStatus,NXDesktop26::home,sparse.resident);
  IOLog("NX721J RAM4 populated read-only base, volatile writes only\\n");
''' + text[b:]
    a=text.index('  if (direct && overlay.readOnly && buffer->getDirection()')
    b=text.index('  IOReturn status = actual == bytes',a)
    text=text[:a]+'''  const bool write=buffer->getDirection()==kIODirectionOut;
  bool noMemory=false;
  const uint64_t actual=migrationIO(buffer,write,block*512,bytes,noMemory);
  if (write) __atomic_fetch_add(&native_ram_block_writes,1,__ATOMIC_RELAXED);
  else __atomic_fetch_add(&native_ram_block_reads,1,__ATOMIC_RELAXED);
  __atomic_store_n(&native_ram_block_resident_bytes,sparse.resident,__ATOMIC_RELAXED);
''' + text[b:]
    text=replace(text,'  native_ram_block_resident_bytes=isBig?big.resident:sparse.pages?sparse.resident:logical;',
                 '  __atomic_store_n(&native_ram_block_resident_bytes,0,__ATOMIC_RELAXED);')
    text=replace(text,'  if (status) __atomic_fetch_add(&native_ram_block_failures, 1, __ATOMIC_RELAXED);',
        '''  if (status) {
    uint64_t n=__atomic_add_fetch(&native_ram_block_failures,1,__ATOMIC_RELAXED);
    if (n<=8 || !(n&(n-1))) nx6_emit(0x181,(int)status,sparse.resident,(write?2u:0u)|(noMemory?1u:0u));
  }''')
    text=replace(text,'#include "ZornPersistentDataMedia26.inc"','#include "NX721JCowMedia26.inc"')
    if stock_poster():
        a=text.index('  struct HomeOps : BaseReader {')
        b=text.index('  IOLog("NX721J RAM4 populated',a)
        text=text[:a]+'  nx6_emit(0x20c,0,0,sparse.resident);\n'+text[b:]
    return text+'\n#include "NX721JCowOverlay26.inc"\n'


def media_text():
    src=(PATCH/'ZornPersistentDataMedia26.inc').read_text()
    return replace(src,'    zorn26_isolated_data_advance(ZornIsolatedDataStage::BSDDeviceResolved);',
                       '    zorn26_isolated_data_advance(ZornIsolatedDataStage::BSDDeviceResolved);\n#else\n    nxCowProgress(11);')


def stock_poster():
    import p0_26
    return p0_26.present()

def home_header():
    text=(HERE/'NX721JDesktop26.h').read_text()
    if stock_poster():
        text=text[:text.index('// The captured Mercury home ATX')]+'}\n'
    return text

def generated():
    return {'NX721JCow26.cpp':driver_text(),'NX721JCowOverlay26.inc':overlay_source(),
            'NX721JCowMedia26.inc':media_text(),
            'ZornMigrationDataOverlay26.h':(PATCH/'ZornMigrationDataOverlay26.h').read_text(),
            'NX721JDesktop26.h':home_header(),
            STORE:store_text()}


def compile_media(dest,report):
    base_proof()
    folder=report/'cow';folder.mkdir()
    files=generated()
    for n,s in files.items():(folder/n).write_text(s)
    args=ram.storage_args()
    with tempfile.TemporaryDirectory(dir=report) as tmp:
        baseline=Path(tmp)/'ref.o'
        subprocess.run([*args,'-o',baseline,DRIVER],check=True)
        require(sha(baseline)==sha(KERNEL/SLOT),'NativeRamBlock baseline changed')
        subprocess.run([*args,'-o',dest/SLOT,folder/'NX721JCow26.cpp'],check=True)
        syms=subprocess.check_output(['xcrun','nm','-u',dest/SLOT],text=True)
        require('_native_ufs_store_write' not in syms and '_native_ufs_store_sync' not in syms and
                '_native_ufs_store_read' in syms,'COW block device must only import the read path')
        (folder/'imports.txt').write_text(syms)
    receipt=dict(builder=sha(Path(__file__)),driver=sha(dest/SLOT),baseline=sha(KERNEL/SLOT),
                 metadata_sha256=META,files={n:sha(folder/n) for n in files},
                 selector=ARG,read_only_base=True,volatile_writes=True,ram_limit_mib=1280,
                 imported_replacement_pages=0,home_snapshot_conditional_pages=0 if stock_poster() else 778,max_read_pages=32,hardware_verified=False)
    (report/'cow.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print('PASS exact K80 storage baseline and read-only Data overlay',flush=True)


def check(result):
    r=json.loads((result/'cow.json').read_text())
    require(r['builder']==sha(Path(__file__)) and r['metadata_sha256']==META and
            r['baseline']==sha(KERNEL/SLOT) and r['selector']==ARG and r['read_only_base']
            and r['volatile_writes'],'COW media receipt drift')
    for n,s in generated().items():
        f=result/'cow'/n
        require(f.read_text()==s and sha(f)==r['files'][n],'COW implementation drift '+n)
    image=result/'linked/kernel.macho'
    raw=image.read_bytes()
    require(MARKER in raw and bytes.fromhex(META) in raw and b'nx721j-cow-data\0' in raw
            and ram.MARKER not in raw and b'NX721J BUDDY ' not in raw,'Conflicting media profile')
    return dict(r,kernel_sha256=sha(image))


def diagnostics(d):
    compile_store(d)
    shutil.copyfile(HERE/'NX721JCowSamples26.inc',d/'NX721JCowSamples26.inc')
    shutil.copyfile(PATCH/'ZornMigrationCatalog26.h',d/'ZornMigrationCatalog26.h')
    p=d/'NX721JRamTrace26.inc'
    text=replace(p.read_text(),'extern "C" bool zorn26_isolated_data_selected(void);','')
    text=replace(text,'native_ufs_store_mode()==0 && zorn26_isolated_data_selected() &&','native_ufs_store_mode()==2 &&')
    text=replace(text,'    houji_framebuffer_counts(&swaps,&presented);','    houji_framebuffer_counts(&swaps,&presented);\n    nxCowSample();')
    p.write_text(text)
    p=d/'NX721JTraceStore26.inc'
    p.write_text(replace(p.read_text(),'    nx26_diag_lane(0,0xf0);','    nx26_diag_lane(0,0xf0);\n    nxCowMonitor();'))


def exec_source(text):
    text=replace(text,'\t\tif (error == EAGAIN) zorn26_hide_placeholders_reset_once(p);\n\t\telse if (error) goto bad_notrans;',
                 '''        if (error) { nx5_progress(0xe1,0x30,error); goto bad_notrans; }
        nx6_emit(0x19b,0,NX26_INSTALLED_APPS_MASK,0);''')
    # Never run the original reset path on a changed base.
    return replace(text,'static void zorn26_hide_placeholders_reset_once(struct proc *p) {',
                   'static void __attribute__((unused)) zorn26_hide_placeholders_reset_once(struct proc *p) {')
