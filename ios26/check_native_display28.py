"""Report separate rendering and scanout evidence; never treats a test image as system acceptance."""
import argparse,json,hashlib
from pathlib import Path
import check_graphics_trace26 as graphics
from live10.livewire import Decoder
NAMES=('RGBA渐变','BGRA渐变','纹理采样','mip视图','透明混合','四倍MSAA',
       'sRGB写入','sRGB采样','IOSurface共享','多个颜色附件')

def evaluate(events):
    def find(code):return [e for e in events if int(e['code'],16)==code]
    cases=[]
    probes=find(0x225)
    for i,name in enumerate(NAMES):
        rows=[e for e in probes if e['a']>>40==i]
        stages={(e['a']>>32)&255:e['b'] for e in rows}
        ok=all(n in stages for n in (1,2,3,4,5,6)) and not any(n in stages for n in (14,15))
        ok=ok and stages.get(5)==0xffffffff and stages.get(6,0xffffffff)>>16<=2 and stages.get(6,1)&65535==0
        cases.append(dict(id=i,name=name,status='observed' if ok else 'missing' if not rows else 'check',
                          stages={str(n):v for n,v in stages.items()}))
    state=find(0x220);fault=find(0x226);scan=find(0x222);wait=find(0x221)
    return dict(metal_cases=cases,native_device_identity_observed=any(e['a']>>40==255 and ((e['a']>>32)&255)==2 and e['b']==1 for e in probes),metal_suite_finished=any(e['a']>>40==255 and ((e['a']>>32)&255)==7 for e in probes),
        qseed_admitted=any(e['a']>>32==7 for e in state),
        dpu_context_admitted=any(e['a']&0xffffffff==0x80000003 for e in state),
        programmed_direct_requests=max((e['b']>>32 for e in state),default=0),
        prior_requests_latched_lower_bound=max(0,max((e['b']>>32 for e in state),default=0)-1),
        latest_request_latched='not_identified_by_periodic_counter',
        latch_sample_observed=any((e['b']&0xffffffff)&(1<<27) and (((e['b']&0xffffffff)>>20)&127)>=1 and not(e['b']&0x7e) for e in fault),
        dpu_transfer_failures=[e for e in fault if e['a']&0xffffffff],
        dpu_fault_mask_events=[e for e in fault if e['b']&0x7e],
        swap_timeouts=max((e['b']&0xffffffff for e in wait),default=0),
        scan_intervals=[dict(log_us=e['us'],begin_us=e['a']>>32,end_us=e['a']&0xffffffff,
                            dsi_frames=e['b']>>32,mdp_frames=e['b']&0xffffffff) for e in scan],
        system_wallpaper_correctness='awaiting_screen_validation',
        static_flicker='awaiting_screen_validation',interaction_latency='awaiting_device_validation',
        p0_complete=False)

HANDOFF_FIELDS=('kind','from','to','state','keep','polls','saved_vsync','busy','line','counter','begin_us','end_us',
 'initial_config','last_config','initial_vsync','last_vsync','tear_enable','initial_dsi','last_dsi','dsi_status',
 'reads','writes','last_call','last_offset','last_value','last_ok','selected_first','selected_second')

SCAN_FIELDS=('layers','swap','sid0','sid1','sid2','sid3','enabled','set','cleared','requested_coherent','io_coherent','import_fallbacks',
 'lease','gpu_lease','producer','tail','completed','eligible','matched_retired','tail_receipt','producer_receipt','smmu_state','scan_reason','pitch','width','height','cpu_coherent_skips','scanned')

def transaction_records(events,header):
    result=[];pending=None;incomplete=0
    for e in events:
        code=int(e['code'],16)
        if code==header:
            if pending:incomplete+=1
            pending=dict(generation=e['a']>>32,kind=e['a']&0xffffffff,meta=e['b'],us=e['us'],words=[],expected=header+1)
        elif header<code<=header+7:
            if not pending or code!=pending['expected'] or e['result']:
                incomplete+=1;pending=None;continue
            pending['words'].extend([e['a']>>32,e['a']&0xffffffff,e['b']>>32,e['b']&0xffffffff])
            pending['expected']+=1
            if code==header+7:
                words=pending['words']
                valid=bool(pending['generation'] and len(words)==28 and words[0]==pending['kind'])
                valid=valid and (pending['meta']==(words[3]<<32|words[4]) if header==0x228 else pending['meta']==(words[9]<<32|words[10]) if header==0x238 else pending['meta']==words[23])
                if valid:result.append(dict(generation=pending['generation'],us=pending['us'],values=dict(zip(HANDOFF_FIELDS if header==0x228 else SCAN_FIELDS,words)) if header in (0x228,0x238) else words))
                else:incomplete+=1
                pending=None
    return dict(records=result,incomplete=incomplete+int(pending is not None))

def check(package,raw):
    verified=json.loads((package/'boot/verified.json').read_bytes())
    if verified['ram_trace']['profile'] not in ('RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):raise ValueError('Expected RAM28 or RAM29 package')
    baseline=graphics.check(package,raw)
    decoder=Decoder(verified['trace']['trial_id'])
    data=raw.read_bytes();frames=[]
    for at in range(0,len(data),511):frames.extend(decoder.feed(data[at:at+511]))
    events=[e for frame in frames for e in frame['events']]
    return dict(trial_id=verified['trace']['trial_id'],boot_sha256=verified['boot_sha256'],
        capture_sha256=hashlib.sha256(data).hexdigest(),capture_complete=baseline['capture_complete'],
        lost=decoder.lost,retained_lost=decoder.retained,handoff=transaction_records(events,0x228),dpu_init=transaction_records(events,0x230),scan_gate=transaction_records(events,0x238),checkpoint_events=[e for e in events if 0x240<=int(e['code'],16)<=0x244 or int(e['code'],16)==0x246],dpu_register_observations=[e for e in events if int(e['code'],16)==0x245],**evaluate(events))

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('package',type=Path);parser.add_argument('raw',type=Path)
    args=parser.parse_args();print(json.dumps(check(args.package,args.raw),ensure_ascii=False,indent=2))
