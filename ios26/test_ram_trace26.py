"""RAM1 and RAM2: exercise actual staged writer, gates, framing, aborts and offline reader."""
from pathlib import Path
import hashlib
import json
import subprocess
import sys
import tempfile

import capture10
from capture26 import swap
import package26
import ram_trace26 as rt
import read_trace26 as reader
import test_trace10
import trial26

MOCK = r'''
static int native_ufs_store_mode(){return fault==10?2:0;}
static bool PE_parse_boot_argn(const char *key,int *v,unsigned n){
    assert(n==sizeof(int));
    if(!strcmp(key,"nx721j-ram-log")){*v=fault==17?0:1;return fault!=16;}
    assert(!strcmp(key,"zorn26_trial_seconds"));*v=fault==11?300:0;return true;
}
static uint64_t mach_absolute_time(){return 300000001ULL-rem;}
static void absolutetime_to_nanoseconds(uint64_t t,uint64_t *p){*p=t*1000;}
extern "C" bool zorn26_isolated_data_selected(){return fault!=18;}
extern "C" unsigned zorn26_isolated_data_stage(){return 11;}
extern "C" void houji_framebuffer_counts(uint64_t *a,uint64_t *b){*a=58;*b=55;}
extern "C" void nx26_diag_lane(unsigned lane,unsigned code){
    assert(!locked && lane==0 && code>=0xe0 && code<=0xf1);
}
extern "C" {
volatile uint64_t native_ram_block_reads=92, native_ram_block_writes=23;
volatile uint64_t native_ram_block_resident_bytes=24000000,native_ram_block_failures=1;
}
'''


def harness(profile='RAM1'):
    _,start=rt.window(profile)

    t=test_trace10.harness()
    t=t[:t.index('static int native_ufs_store_mode()')]+MOCK+t[t.index('static bool validateRetainedGptLocked'):]
    t=swap(t,'lba==122169600+reads',f'lba=={start}+reads')
    t=swap(t,'122169600+writes && lba<122170112',f'{start}+writes && lba<{start+512}')
    t=swap(t,'uint64_t zorn26_platform_trial_remaining_us(){return rem;}',
           'uint64_t zorn26_platform_trial_remaining_us(){return 1200000000ULL;}')
    t=swap(t,'nxFirst==5986','nxFirst>5986')
    t=swap(t,'    nx6_start();\n    assert(!locked', '''    nx6_emit(0x130,0,12,0); // arriving before the signed-root handoff
    nx6_start();
    assert(!locked''')
    t=swap(t,'    nx6_emit(0xdc,0,0,0);','''    nx6_emit(0x180,0,11,10);
    nx6_emit(0x181,12,24000000,3);
    nx6_emit(0x186,0,0,0);
    nx6_emit(0x187,0,120000,0);
    nx6_emit(0x188,0,1,0);
    nx6_emit(0x189,0,3,3);
    nx6_emit(0x18a,0,2,0);
    nx6_emit(0x120,0,8,0);
    nx6_emit(0x121,0,8,0);
    nx6_emit(0xdc,0,0,0);''')
    t=swap(t,'    if(fault==12)gHost.poisoned=true;', '''    if(fault==12)gHost.poisoned=true;
    if(fault==19)gLogEnabled=true;
    if(fault==20)gRecoveryArmed=true;''')
    if profile in ('RAM3', 'RAM4', 'RAM5', 'RAM6', 'RAM7', 'RAM8', 'RAM9', 'RAM10', 'RAM11', 'RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
        t=swap(t,'return fault==10?2:0;', 'return (fault==10 || fault==18)?0:2;')
        t=swap(t,'#include "NX721JTraceStore26.inc"',r'''
static void nxCowMonitor(){nx6_emit(0x191,0,0,0);}
static void nxCowSample(){
    nx6_emit(0x192,0,(1ULL<<32)|1,3);
    nx6_emit(0x193,0,0x2ff,1ULL<<63);
    nx6_emit(0x194,0,(1ULL<<32)|28,0x020200);
    nx6_emit(0x198,0,1ULL<<16,1ULL<<16);
}
#include "NX721JTraceStore26.inc"''')
        t=swap(t,'    nx6_emit(0x186,0,0,0);', '''    nx6_emit(0x170,0,0,0);
    nx6_emit(0x190,0,1046678,1);
    nx6_emit(0x19b,0,0x3ffffffeffff7ULL,0);''')
    if profile in ('RAM4', 'RAM5', 'RAM6', 'RAM7', 'RAM8', 'RAM9', 'RAM10', 'RAM11', 'RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
        t=swap(t,'    nx6_emit(0x198,0,1ULL<<16,1ULL<<16);','''    nx6_emit(0x198,0,1ULL<<16,1ULL<<16);
    nx6_emit(0x19c,0,661214,778*4096);
    nx6_emit(0x19d,0,3,64);
    nx6_emit(0x19e,0,778,1);
    nx6_emit(0x19f,0,(10ULL<<32)|2,(5ULL<<32)|6);
    nx6_emit(0x1a0,0,100,31);
    nx6_emit(0x1a1,0,345670,3);''')
    if profile in ('RAM5', 'RAM6', 'RAM7', 'RAM8', 'RAM9', 'RAM10', 'RAM11', 'RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
        t=swap(t,'    nx6_emit(0x190,0,1046678,1);','''    nx6_emit(0x190,0,1046678,1);
    nx6_emit(0x1a2,0,10,1);
    nx6_emit(0x1a4,0,1,(22ULL<<32)|5);
    nx6_emit(0x1a4,0,3,(33ULL<<32)|8);''')
        t='#define NX5_HOST_TEST 1\n'+t
    if profile in ('RAM6', 'RAM7', 'RAM8', 'RAM9', 'RAM10', 'RAM11', 'RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
        t=swap(t,'    nx6_emit(0x1a2,0,10,1);','''    nx6_emit(0x1a2,1,7,0);
    nx6_emit(0x1a5,0,(0x4c017e6bULL<<32)|0x60000047,(0x5111ULL<<32)|0x2d0406);
    nx6_emit(0x1a6,0,9,(1ULL<<32)|67);
    nx6_emit(0x1a8,0,0,1ULL<<31);
    nx6_emit(0x1a9,0,33ULL<<32|8,1ULL<<32|64);''')
    if profile in ('RAM7', 'RAM8', 'RAM9', 'RAM10', 'RAM11', 'RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
        t=swap(t,'    nx6_emit(0x1a6,0,9,(1ULL<<32)|67);','''    nx6_emit(0x1a6,0,9,(1ULL<<32)|67);
    nx6_emit(0x1ab,0,(7ULL<<48)|(100ULL<<32)|100,0x20001);
    nx6_emit(0x1ac,0,(8ULL<<48)|(3ULL<<32),63);
    nx6_emit(0x1ad,0,0x20300ULL<<32,0x20300);''')
    if profile in ('RAM8', 'RAM9', 'RAM10', 'RAM11', 'RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
        t=swap(t,'    nx6_emit(0x1ad,0,0x20300ULL<<32,0x20300);','''    nx6_emit(0x1ad,0,0x20300ULL<<32,0x20300);
    nx6_emit(0x1ae,0,(64ULL<<32)|64,(3ULL<<32)|3);
    nx6_emit(0x1af,0,(5ULL<<32)|7,0);''')
    if profile in ('RAM9', 'RAM10', 'RAM11', 'RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
        t=swap(t,'(7ULL<<48)|(100ULL<<32)|100,0x20001','(2ULL<<48)|(105ULL<<32)|(100ULL<<16),(5ULL<<32)|0x10002')
        t=swap(t,'(8ULL<<48)|(3ULL<<32),63','3ULL<<48,(4ULL<<32)|64')
        t=swap(t,'0x20300ULL<<32,0x20300','0x20000ULL<<32,0x20000')
        t=swap(t,'    nx6_emit(0x1af,0,(5ULL<<32)|7,0);','''    nx6_emit(0x1af,0,(5ULL<<32)|7,0);
    nx6_emit(0x1b0,0,(64ULL<<32)|64,(0x2a0d6304ULL<<32)|0x2a0d6304);
    nx6_emit(0x1b1,0,0x2a0d6304ULL<<32,(0x1027ULL<<32)|0x1027);
    nx6_emit(0x1b2,0,(3ULL<<16)|4,(0x20000ULL<<32)|0x20000);''')
    if profile in ('RAM10', 'RAM11', 'RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
        t=swap(t,'    nx6_emit(0x190,0,1046678,1);','''    nx6_emit(0x190,0,1046678,1);
    nx6_emit(0x1c0,0,4,16342);
    nx6_emit(0x1c1,0,2,(1ULL<<32)|30);
    nx6_emit(0x1c3,9,(2ULL<<32)|30,(10ULL<<32)|0x5bc1ea44);
    nx6_emit(0x1c1,0,2,(2ULL<<32)|420);
    nx6_emit(0x1c4,0,(1ULL<<48)|(8ULL<<32)|420,3);
    nx6_emit(0x1c2,0,2,(2ULL<<32)|420);''')
    if profile in ('RAM11', 'RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
        t=swap(t,'    nx6_emit(0x189,0,3,3);','''    nx6_emit(0x189,0,3,3);
    nx6_emit(0x1d1,0,10,0);
    nx6_emit(0x1d3,0,42,(8192ULL<<32)|7);
    nx6_emit(0x1d6,0,0,(127ULL<<32)|15);
    nx6_emit(0x1d8,7,(0xe3940000ULL<<32)|4464,0x100030000ULL);
    nx6_emit(0x1dc,7,(33ULL<<32)|32,(1ULL<<32)|219);''')
    if profile in ('RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
        t='extern "C" void nx13MountedGpu() {}\n'+t
    if profile in ('RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
        t=swap(t,'nx6_emit(0x19c,0,661214,778*4096);','nx6_emit(0x20c,0,0,0);')
        t=swap(t,'nx6_emit(0x19e,0,778,1);','nx6_emit(0x19e,0,0,0);')
    return t


def test(folder):
    import p0_26
    profile=reader.load(folder/'boot/verified.json')['ram_trace']['profile']
    with p0_26.build_profile(profile if profile in p0_26.PROFILES else 'RAM10'):
        return check_profile(folder)


def check_profile(folder):
    v=reader.load(folder/'boot/verified.json')
    tid=bytes.fromhex(v['trace']['trial_id'])
    names=reader.load(folder/'checks/staging.json')['bundles']
    obj=reader.load(folder/'checks/objects.json')
    isolated=v['ram_trace']['profile'] not in ('RAM3', 'RAM4', 'RAM5', 'RAM6', 'RAM7', 'RAM8', 'RAM9', 'RAM10', 'RAM11', 'RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32')
    sync=v['ram_trace']['profile'] not in ('RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32')
    assert v['args']==package26.boot_args(True,True,sync,isolated,True)
    assert rt.FLAG not in package26.boot_args(True,True,True,True)
    assert trial26.normal_boot_args(v['args'],True,True,sync,isolated,True)==trial26.normal_boot_args(package26.ARGS)
    profile=v['ram_trace']['profile']
    assert (v['trace']['relative_lba'],v['trace']['absolute_lba'])==reader.REGIONS[profile]==rt.window(profile)
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp)
        capture10.headers(d)
        rt.headers(d,profile)
        for name,digest in obj['emitted_headers'].items():
            assert hashlib.sha256((d/name).read_bytes()).hexdigest()==digest,name
        (d/'ram.cpp').write_text(harness(profile))
        exe=d/'ram'
        test_trace10.compile_test(d/'ram.cpp',exe)
        for i in range(1,21):
            subprocess.run([exe,str(i),tid.hex()],check=True)
        log=subprocess.check_output([exe,'0',tid.hex()])
        def decode(raw):
            return reader.decode(raw,tid,names,profile)
        r=decode(log)
        assert r['status']=='closed' and not r['dropped'] and 295000000<=r['last_us']<300000000
        assert r['events'][0]['code']=='100' and r['events'][1]['code']=='130'
        summary=reader.analyze(r,d)
        if not isolated:
            assert summary['cow_base_verified'] and summary['cow_last']['194']['pid']==28
            assert summary['cow_last']['198']['executables']==['CoreLocationMigrator']
            assert summary['cow_last']['193']['first_swap_returned']
        if profile in ('RAM4', 'RAM5', 'RAM6', 'RAM7', 'RAM8', 'RAM9', 'RAM10', 'RAM11', 'RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
            desktop=summary['desktop_last']
            if profile in ('RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
                assert desktop['19C'] is None and desktop['19E']['snapshot_read_pages']==0
            else:
                assert desktop['19C']['installed'] and desktop['19E']['snapshot_read_pages']==778
            assert desktop['19D']['pages']==64 and desktop['19F']['over80ms']==6
            assert desktop['1A0']['opened_mask']==31 and desktop['1A1']['draw_us']==345670
            assert reader.decode(log,tid,names,'RAM3')['status']=='invalid'
        if profile in ('RAM5', 'RAM6', 'RAM7', 'RAM8', 'RAM9', 'RAM10', 'RAM11', 'RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
            assert summary['usb_cdc']['probe']['probe_result']==(7 if profile in ('RAM6', 'RAM7', 'RAM8', 'RAM9', 'RAM10', 'RAM11', 'RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32') else 10)
            if profile in ('RAM6', 'RAM7', 'RAM8', 'RAM9', 'RAM10', 'RAM11', 'RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
                events=summary['usb_cdc']['events']
                assert events[0]['matches']==0 and events[0]['operation']=='MissingStream'
                assert events[2]['phase']==9 and events[2]['slot']==1 and events[2]['bank']==67
                assert reader.decode(log,tid,names,'RAM5')['status']=='invalid'
            assert summary['usb_cdc']['configured'] and summary['usb_cdc']['dtr']
            assert reader.decode(log,tid,names,'RAM4')['status']=='invalid'
        if profile in ('RAM7', 'RAM8', 'RAM9', 'RAM10', 'RAM11', 'RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
            usb={e['code']:e for e in summary['usb_cdc']['events']}
            if profile in ('RAM9', 'RAM10', 'RAM11', 'RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
                assert usb['1AB']['clean']==100 and usb['1AC']['eligible']==64
                assert usb['1AD']['chosen_s2cr']=='0x20000'
            else:
                assert usb['1AB']['reset']==100 and usb['1AC']['eligible']==63
                assert usb['1AD']['chosen_s2cr']=='0x20300'
            assert reader.decode(log,tid,names,'RAM6')['status']=='invalid'
        if profile in ('RAM8', 'RAM9', 'RAM10', 'RAM11', 'RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
            assert usb['1AE']['aux_three']==64 and usb['1AE']['selected_aux']==usb['1AE']['readback_aux']==3
            assert usb['1AF']['program_phase']==5 and usb['1AF']['fault_status']==0
            assert reader.decode(log,tid,names,'RAM7')['status']=='invalid'
        if profile in ('RAM9', 'RAM10', 'RAM11', 'RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
            assert usb['1B0']['idle_nonzero']==64 and usb['1B1']['disabled']=='0x0'
            assert usb['1B1']['observed']==usb['1B1']['expected']=='0x1027'
            assert usb['1B2']['stream_phase']==4 and not usb['1B2']['raw_delta']
            assert reader.decode(log,tid,names,'RAM8')['status']=='invalid'
        if profile in ('RAM10', 'RAM11', 'RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
            ui=summary['desktop_events']
            assert [e.get('pid') for e in ui]==[None,30,30,420,420,420]
            assert ui[0]['locale_stage']==4 and ui[2]['exit_code']==0x5bc1ea44
            assert ui[4]['ui_event']==8 and ui[4]['value']==3 and ui[5]['generation']==2
            assert reader.decode(log,tid,names,'RAM9')['status']=='invalid'
        assert summary['ram_io_errors'][0]['out_of_memory'] and summary['gpu'][-1]['phase']==3
        assert summary['last_sample']['184']['presents']==55 and summary['data_device_resolved']
        assert summary['service_activation'][1]['service']=='Setup'
        assert reader.decode(log,bytes(16),names,profile)['status']=='foreign'
        assert reader.decode(log,tid,names,'R10')['status']=='invalid'
        assert decode(bytes(len(log)))['status']=='empty'
        cut=4096*4
        partial=decode(log[:cut]+bytes(len(log)-cut))
        assert partial['status']=='incomplete' and partial['valid_frames']==4
        damaged=bytearray(log);damaged[cut+74]^=1
        broken=decode(damaged)
        assert broken['status']=='damaged' and broken['events']==partial['events']
        print(json.dumps(dict(host_ram_simulation=True,hardware_verified=False,
                              faults=20,frames=r['valid_frames'],events=len(r['events']),
                              last_us=r['last_us'],dropped=r['dropped'],slot_boundaries=512,
                              valid_prefix_frames=broken['valid_frames'],crc_corruption_detected=True,
                              foreign_id_rejected=True,earlier_region_rejected=True,
                              isolated_unlimited_clock_verified=True),indent=2))


if __name__=='__main__':test(Path(sys.argv[1]).resolve())
