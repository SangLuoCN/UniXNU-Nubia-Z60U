"""Independent RAM10 readback against the last Setup run and the K80 profile."""
from pathlib import Path
import sys,json,os,struct,subprocess
from test_k80_identity26 import read_image,BASE,REF,RAM1,sha,check_interrupts
import resume_cow26 as cow
import migration26
import ram_trace26


def main(out,work):
    os.environ['PATH']=str(BASE/'.local-build/mtools-4.0.49')+os.pathsep+os.environ['PATH']
    pkg,meta,firmware=read_image(out)
    kernel=pkg['kernel.macho']
    prs=RAM1.parent/'NX721J-23G90-R10-iPhone17Pro-buddy1'
    k80=RAM1.parent/'NX721J-23G90-R10-K80Identity-RAM2-1'
    ram3,v3,fd3=read_image(RAM1.parent/'NX721J-23G90-R10-Resume-RAM3-1')
    assert v3['boot_sha256']=='e6ee0e9233d33babba1871999b131e9659f99871aec7ae5447f2abee83c90e30'
    import desktop10
    ram9,v9,fd9=read_image(RAM1.parent/'NX721J-23G90-R10-UsbCtl-RAM9-1')
    assert v9['boot_sha256']=='287372ec85d62cf44d81aebb982ec0847a61c3931d544272ecabb4d08694055c'
    assert v9['args']==meta['args'] and v9['trace']['trial_id']!=meta['trace']['trial_id']
    assert v9['trace']['absolute_lba']+512==meta['trace']['absolute_lba']
    assert v9['populated_cow']['driver']==meta['populated_cow']['driver']
    assert desktop10.check(work/'progress',v9['components'])==meta['components']
    assert {k for k in v9['components'] if v9['components'][k]!=meta['components'][k]}=={'poster_init'}
    prevtc=ram9['kernel.macho.trustcache']; newtc=pkg['kernel.macho.trustcache']
    assert prevtc[:12]==newtc[:12]
    at=struct.unpack_from('<I',prevtc,8)[0]
    assert prevtc[:at]==newtc[:at] and len(prevtc)==len(newtc)
    oldset={prevtc[i:i+20].hex() for i in range(at+24,len(prevtc),24)}
    newset={newtc[i:i+20].hex() for i in range(at+24,len(newtc),24)}
    assert oldset==set(v9['components'].values()) and newset==set(meta['components'].values())
    ram8,v8,fd8=read_image(RAM1.parent/'NX721J-23G90-R10-UsbAux-RAM8-1')
    assert v8['boot_sha256']=='046daa523635dbc07571176b8c9cd102050a84635893ebab2ea5a18205d61f7d'
    assert v8['args']==meta['args'] and v8['trace']['trial_id']!=meta['trace']['trial_id']
    assert v8['trace']['absolute_lba']+1024==meta['trace']['absolute_lba']
    assert v8['populated_cow']['driver']==meta['populated_cow']['driver']
    assert ram8['kernel.macho.trustcache']==ram9['kernel.macho.trustcache']
    ram7,v7,fd7=read_image(RAM1.parent/'NX721J-23G90-R10-NXUSB-RAM7-1')
    assert v7['boot_sha256']=='7e7c5394bba0e7ce5552383591d8c95504d26702f53653494bc60a9c358d5059'
    assert v7['args']==meta['args'] and v7['trace']['trial_id']!=meta['trace']['trial_id']
    assert v7['trace']['absolute_lba']+1536==meta['trace']['absolute_lba']
    assert v7['populated_cow']['driver']==meta['populated_cow']['driver']
    assert ram7['kernel.macho.trustcache']==ram9['kernel.macho.trustcache']
    ram6,v6,fd6=read_image(RAM1.parent/'NX721J-23G90-R10-UsbRoute-RAM6-1')
    assert v6['boot_sha256']=='337063301c5aaf86efa54942c528c3b4117918e52c98264d7fe4ad18ffc17134'
    assert v6['args']==meta['args'] and v6['trace']['trial_id']!=meta['trace']['trial_id']
    assert v6['trace']['absolute_lba']+2048==meta['trace']['absolute_lba']
    assert v6['populated_cow']['driver']==meta['populated_cow']['driver']
    assert ram6['kernel.macho.trustcache']==ram9['kernel.macho.trustcache']
    ram5,v5,fd5=read_image(RAM1.parent/'NX721J-23G90-R10-Live-RAM5-1')
    assert v5['boot_sha256']=='cc012be44b65356bc4c61d7ea24c14b298f967e0c7bcaf87aa0f044026e78cbb'
    assert v5['args']==meta['args'] and v5['trace']['trial_id']!=meta['trace']['trial_id']
    assert v5['trace']['absolute_lba']+2560==meta['trace']['absolute_lba']
    assert v5['populated_cow']['driver']==meta['populated_cow']['driver']
    assert ram5['kernel.macho.trustcache']==ram9['kernel.macho.trustcache']
    ram4,v4,fd4=read_image(RAM1.parent/'NX721J-23G90-R10-Desktop-RAM4-1')
    assert v4['boot_sha256']=='cd4e52e44c09fb2a0c03ba3dba46181dd575518682147c25cf786f1d47b2e2d8'
    assert v3['trace']['absolute_lba']+512==v4['trace']['absolute_lba']==meta['trace']['absolute_lba']-3072
    assert v4['args']==meta['args'] and v4['trace']['trial_id']!=meta['trace']['trial_id']
    assert v4['populated_cow']['driver']==meta['populated_cow']['driver']
    assert ram4['kernel.macho.trustcache']==ram9['kernel.macho.trustcache']
    assert v3['args']==meta['args'] and v3['trace']['trial_id']!=meta['trace']['trial_id']
    ram2,v2,fd2=read_image(k80)
    old,v0,fd0=read_image(prs)
    assert v0['boot_sha256']=='58dfeb65dae818c83739399f923ed053bd0cd485036845995dbafef7ec8cb3c8'
    assert v2['boot_sha256']=='7f4b7731c74890b76adaeb0986829999b8b92d1c7924e860fb1cfcbe7a619d20'
    assert firmware==fd9==fd8==fd7==fd6==fd5==fd4==fd3==fd2==fd0
    for key in ('root_sha256','root_uuid','trust'):
        assert meta[key]==v0[key]==v2[key]==v3[key]==v4[key]==v5[key]==v6[key]==v7[key]==v8[key]==v9[key]
    assert ram9['kernel.macho.trustcache']==old['kernel.macho.trustcache']==ram2['kernel.macho.trustcache']
    def tree(p):
        nodes=check_interrupts.nodes(p['kernel.macho.adt'],REF)
        for field in ('random-seed','houji,pac-entropy'):del nodes['/chosen'][field]
        return nodes
    assert tree(pkg)==tree(ram2)==tree(ram3)==tree(ram4)==tree(ram5)==tree(ram6)==tree(ram7)==tree(ram8)==tree(ram9)
    assert meta['args']==v2['args'].replace('zorn26_migration_ram_data=1',cow.ARG)
    assert not any(flag in meta['args'] for flag in ('zorn26_data_write','sheng-data-reset','retained_data_ro'))
    assert v2['trace']['absolute_lba']+4096==meta['trace']['absolute_lba']==122174720
    assert meta['ram_trace']['profile']=='RAM10' and meta['ram_trace']==ram_trace26.check(work/'progress')
    assert meta['populated_cow']==cow.check(work/'progress')
    seed=(BASE/'Z60U-output/NX721J-23G90-Data-host/data/seed.dbrdisk').read_bytes()
    assert kernel.count(seed)==old['kernel.macho'].count(seed)==1 and seed not in ram2['kernel.macho']
    assert cow.MARKER in kernel and bytes.fromhex(cow.FIRST) in kernel and bytes.fromhex(cow.META) in kernel
    expected=migration26.check_reference(REF)
    proof=cow.base_proof()
    for key,name in [('dm_bytes','com.apple.DataMigration.plist'),('mig_bytes','com.apple.migration.plist')]:
        assert proof['prefs']['mobile/Library/Preferences/'+name]['sha256']==expected[key]
    display=json.loads((out/'checks/iphone-display.json').read_text())
    assert display['uniform_scale']==[1240,1311] and display['panel']==[1116,2480]
    assert display['panel_transform']=='height-fill-centred-horizontal-crop'
    for key in ['iphone-display.json','touch-gpio.json']:
        rows=[json.loads((item/'checks'/key).read_text()) for item in [k80,out]]
        for item in rows:
            for field in ['kernel_sha256','object']:item.pop(field,None)
        if key=='iphone-display.json':
            for row in rows:
                for k in ('builder','source'):row.pop(k)
        assert rows[0]==rows[1]
    # Verify our own compiled physical Data write/sync callbacks are just BTI, return false.
    path=work/'progress/linked/kernel.macho'
    assert path.read_bytes()==kernel
    symbols={f[2]:int(f[0],16) for line in subprocess.check_output(['xcrun','nm','-n',path],text=True).splitlines()
             if len(f:=line.split())==3 and f[2] in ('_native_ufs_store_write','_native_ufs_store_sync')}
    at=32;checked=[]
    for i in range(struct.unpack_from('<I',kernel,16)[0]):
        cmd,n=struct.unpack_from('<II',kernel,at)
        if cmd==25:
            va,vs,off,size=struct.unpack_from('<QQQQ',kernel,at+24)
            for key,addr in symbols.items():
                if va<=addr<va+size:
                    assert kernel[off+addr-va:off+addr-va+12]==bytes.fromhex('5f2403d500008052c0035fd6')
                    checked.append(key)
        at+=n
    assert len(checked)==2
    print(json.dumps(dict(boot=meta['boot_sha256'],trial=meta['trace']['trial_id'],kernel_sha256=sha(kernel),
        ram9_boot=v9['boot_sha256'],ram9_cow_driver_same=True,ram8_boot=v8['boot_sha256'],ram8_cow_driver_same=True,ram7_boot=v7['boot_sha256'],ram7_cow_driver_same=True,ram6_boot=v6['boot_sha256'],ram6_cow_driver_same=True,ram5_boot=v5['boot_sha256'],ram5_cow_driver_same=True,ram4_boot=v4['boot_sha256'],ram4_cow_driver_same=True,ram3_boot=v3['boot_sha256'],ram3_adt_except_entropy_and_args_unchanged=True,
        old_boot=v0['boot_sha256'],k80_profile_boot=v2['boot_sha256'],adt_matches_ram2_except_entropy=True,
        physical_data_callbacks_return_false=checked,installed_base_seed_matches_buddy1=True,
        migration_preference_hashes=expected,original_seed_sha256=sha(seed),signed_root_unchanged=True,
        firmware_and_static_trust_unchanged=True,engineering_change="poster_init only",uniform_scale=display['uniform_scale'],touch_unchanged=True,
        hardware_verified=False),indent=2))


if __name__=='__main__':main(Path(sys.argv[1]),Path(sys.argv[2]))
