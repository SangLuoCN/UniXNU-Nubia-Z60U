"""Check CPU-side GPU and display resource observations. Never infers Metal/scanout from them."""
import argparse,hashlib,importlib.util,json
from pathlib import Path


def require(ok,reason):
    if not ok:raise ValueError(reason)


def evaluate(events):
    reports={}
    def stage(code,name,ok):
        found=[e for e in events if int(e['code'],16)==code]
        reports[name]='missing' if not found else 'observed' if all(ok(e['result'],e['a'],e['b']) for e in found) else 'check'
    if any(e['code'] in ('1ED','1EE','1EF') for e in events):
        stage(0x1ed,'signed_mount_schedule',lambda rc,a,b:rc==0 and a==1 and b==1)
        stage(0x1ee,'root_registered',lambda rc,a,b:rc==0 and b==3)
        stage(0x1ef,'provider_claim',lambda rc,a,b:rc==0 and a==3 and b==15)
    if any(e['code'] in ('1F0','1F1') for e in events):
        stage(0x1f0,'register_views',lambda rc,a,b:rc==0 and a==((9<<32)|0x3f1f) and b==0x1f1f1f1f1f1f)
        stage(0x1f1,'cpu_cap',lambda rc,a,b:rc==1 and a!=0)
    if any(e['code'] in ('1F2','1F3','1F4','1F5') for e in events):
        stage(0x1f5,'host_preflight',lambda rc,a,b:rc==0 and a==56 and b==54)
        stage(0x1f4,'qtb_held',lambda rc,a,b:rc==0 and a==1 and b==1)
        stage(0x1f2,'host_mmu_fence',lambda rc,a,b:rc==0 and a!=0)
        cp=[(e['a'],e['result']) for e in events if e['code']=='1F3']
        reports['command_processor']='observed' if cp==[(i,0) for i in range(69,82,2)] else ('check' if cp else 'missing')
    if any(e['code'] in ('1F6','1F7') for e in events):
        stage(0x1f6,'gx_admission',lambda rc,a,b:rc==0 and a==(32767<<32|32767) and not b)
        stage(0x1f7,'gx_configuration',lambda rc,a,b:rc==0 and a>>32==102 and b==1)
    if any(e['code'] in ('1F8','1F9','1FA','1FB') for e in events):
        stage(0x1f8,'cp_admission',lambda rc,a,b:rc==0 and a==b==131071)
        stage(0x1f9,'cp_initialization',lambda rc,a,b:rc==0 and a>>32==0x303 and a&0xffffffff==7 and b>>32==1)
        stage(0x1fb,'gmu_stop',lambda rc,a,b:rc==0 and a==0)
    if any(e['code']=='1FC' for e in events):
        stage(0x1fc,'zap_authentication',lambda rc,a,b:rc==0 and a>>32==8 and a&0xffffffff==0 and (b>>32)==13 and (b&59)==59)
        stage(0x200,'bootstrap',lambda rc,a,b:rc==0 and b&0xffffffff>=2)
        stage(0x202,'runtime_attachment',lambda rc,a,b:rc==0)
        stage(0x203,'verified_image_fence',lambda rc,a,b:rc==0 and a&8 and b>>32!=0 and b>>32==b&0xffffffff)
    if any(e['code']=='207' for e in events):
        stage(0x208,'sqe_aqe_binding',lambda rc,a,b:rc==0 and a&0xffffffff==0 and b==15)
        stage(0x207,'common_liveness',lambda rc,a,b:(a&0x8f)==0x8f and (a>>32<73 or bool(a&16)))
    if any(e['code']=='20A' for e in events):
        stage(0x20a,'unmanaged_workers_isolated',lambda rc,a,b:rc==0 and a==0xffffffe6 and b==0)
        stage(0x209,'rsc_irq_health',lambda rc,a,b:rc==0 and a==0)
    if any(e['code']=='20B' for e in events):
        stage(0x20b,'copy_lease',lambda rc,a,b:rc==0 and (a&0xffffffff)==0)
    if any(e['code'] in ('20D','20E') for e in events):
        stage(0x20d,'back_alias_readonly',lambda rc,a,b:rc==8 and a==8<<32|16384 and b>>32==779)
        stage(0x20e,'panel_buffers',lambda rc,a,b:rc==0 and a==0xe4940000<<32|12763136 and b==0xe3940000<<32|4464)
    if any(e['code']=='212' for e in events):
        pixel_rows=[e for e in events if int(e['code'],16)==0x212]
        pixel_valid=[e for e in pixel_rows if e['a']&0xffffffff]
        # Startup callbacks can legitimately have no eligible pixels.
        # Such a record proves nothing. Preserve every error, including an
        # error on an empty record; require an actual sample before success.
        pixel_error=any(e['result'] or e['b'] for e in pixel_rows)
        reports['scalar_pixel_comparison']='check' if pixel_error else 'observed' if pixel_valid else 'missing'
        stage(0x213,'sampled_reference_colors',lambda rc,a,b:rc==0 and a>>32==a&0xffffffff and b>>32==b&0xffffffff)
        stage(0x214,'retained_alias_readback',lambda rc,a,b:rc==0 and a>>32==64 and not (a&0xffffffff))
    stage(0x188,'worker_submitted',lambda rc,a,b:rc==0 and a==1)
    stage(0x189,'gpu_board',lambda rc,a,b:rc==0 and a==3 and b==3)
    stage(0x1d0,'cpu_backing',lambda rc,a,b:rc==0 and a>>32==0 and b==7)
    stage(0x1d1,'commanddb_submitted',lambda rc,a,b:rc==0)
    stage(0x1d2,'commanddb_capture',lambda rc,a,b:rc==a==b==0)
    stage(0x1d3,'commanddb_binding',lambda rc,a,b:rc==0 and 0<a<2**32 and b>>32 and b&7==7)
    stage(0x1d4,'rsc',lambda rc,a,b:rc==0 and a>>32==0)
    stage(0x1d5,'managed_rsc',lambda rc,a,b:rc==a==0 and 0<b<2**32)
    stage(0x1d6,'clock_graph',lambda rc,a,b:rc==a==0 and b==(127<<32|15))
    stage(0x1de,'domain',lambda rc,a,b:rc==0 and a==(1023<<32) and b==0)
    stage(0x1df,'mapping',lambda rc,a,b:rc==a==0 and b==1023)
    stage(0x1d8,'handoff',lambda rc,a,b:rc==7 and a==(0xe3940000<<32|4464) and b>>32 and b&0xffffffff)
    stage(0x1dd,'display_route',lambda rc,a,b:rc==0 and b>>32==0x80021c00 and (b&0x300ff)==(a&0xffffffff))
    stage(0x1e1,'qseed_geometry_dry_run',lambda rc,a,b:rc==0 and a>>32 and b==4864)
    # RAM12 reuses the board's graph. The extra RAM11 owner is intentionally absent.
    if any(e['code'] in ('1E2','1E3','1E4','1E5','1E7') for e in events):
        reports.pop('cpu_backing',None)
        stage(0x1e2,'hardware_profile',lambda rc,a,b:rc==0 and (a&0xffffffff,b>>32,b&0xffffffff) in
              ((0,231000000,1),(1,320000000,4),(0,578000000,5),(1,575000000,6)))
        stage(0x1e3,'temperature',lambda rc,a,b:rc==0 and ((a>>22)&31)==19 and ((a>>27)&31)==8)
        stage(0x1e4,'guard',lambda rc,a,b:rc==0 and a==1)
        stage(0x1e5,'application_service',lambda rc,a,b:rc==0 and a==88 and b&0xffffffff==6)
        stage(0x1e6,'rsc_mapping',lambda rc,a,b:rc==0 and a==(2<<32|0xd00) and b==63)
        groups=[(e['a'],e['result']) for e in events if e['code']=='1E7']
        reports['gmu_prefix']='observed' if groups==[(i,0) for i in range(1,13)] else ('check' if groups else 'missing')
        checkpoints=[e['a'] for e in events if e['code']=='1E9']
        reports['publisher_checks']='observed' if checkpoints==[1,2,3,4,5,6] else ('check' if checkpoints else 'missing')
        for stage_id,label in [(83,'known_gpu_image'),(87,'display_lease')]:
            group=[e for e in events if e['code']=='1EB' and e['a']==stage_id]
            reports[label]='missing' if not group else ('observed' if all(e['result']==0 for e in group) else 'check')
        stage(0x1e8,'app_submit',lambda rc,a,b:rc==0 and b>0)
        stage(0x1ec,'surface_fence',lambda rc,a,b:rc==0 and (a&0xffffffff)>0 and
              ((b-a)&0xffffffff)<0x80000000)
    samples=[e for e in events if e['code']=='1DC' and e['result']==7]
    timeout=any(e['code']=='1D7' for e in events)
    def ordered(values):
        it=iter(values)
        return all(any(i==k for i in it) for k in ('100','187','1EE','1E2','1E4','188'))
    # Producer fence values can wrap. Compare only matching observations
    # in a coherent interval and never infer a new frame from CPU copies.
    submissions={e['b']&0xffffffff for e in events if e['code']=='1E8' and not e['result']
                 and e['a']>>32==1 and e['b'] and e['b']<=0xffffffff}
    completed={e['a']&0xffffffff for e in events if e['code']=='1EC' and not e['result']
               and e['a']&0xffffffff and ((e['b']-e['a'])&0xffffffff)<0x80000000}
    return dict(observations=reports,timeout=timeout,
        signed_mount_sequence=ordered([e['code'] for e in events]),
        matching_backboard_fences=sorted(submissions&completed),
        displayed_writes=max((e['b'] for e in events if e['code'] in ('184','205')),default=0),
        writer_samples=[dict(us=e['us'],phase=e['a']>>32,verified=(e['a']&0xffffffff)+int(e['a']>>32==10),stopped=bool(e['b'])) for e in events if e['code']=='206'],
        progress_samples=[dict(us=e['us'],interface=e['a']>>32,mdp=e['a']&0xffffffff) for e in samples],
        raw_graphics=[e for e in events if 0x1d0<=int(e['code'],16)<=0x215 or e['code'] in ('187','188','189')],
        hardware_metal_proven=False,dpu_direct_scanout_proven=False)


def check(package,raw):
    # Use the decoder installed alongside this local tool, never load code from input.
    spec=importlib.util.spec_from_file_location('livewire',Path(__file__).parent/'live10/livewire.py')
    wire=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(wire)
    p=json.loads((package/'checks/graphics.json').read_text())
    v=json.loads((package/'boot/verified.json').read_text())
    tid=p['trial_id']
    require(tid==v['trace']['trial_id'] and p['boot_sha256']==v['boot_sha256']==
        hashlib.sha256((package/'boot/boot.img').read_bytes()).hexdigest(),'Wrong package or boot receipt')
    require(0<raw.stat().st_size<=wire.MAX,'Unexpected recording size')
    data=raw.read_bytes()
    decoder=wire.Decoder(tid)
    frames=[f for i in range(0,len(data),511) for f in decoder.feed(data[i:i+511])]
    require(frames,'No valid CDC frames')
    events=[e for f in frames for e in f['events']]
    complete=bool(decoder.closed and not decoder.buf and not decoder.lost and not decoder.retained
                  and not decoder.start_frame and not decoder.skipped)
    return dict(trial_id=tid,sha256=hashlib.sha256(data).hexdigest(),frames=len(frames),
                events=len(events),capture_complete=complete,**evaluate(events))


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('package',type=Path)
    cli.add_argument('raw',type=Path)
    a=cli.parse_args()
    print(json.dumps(check(a.package,a.raw),indent=2))
