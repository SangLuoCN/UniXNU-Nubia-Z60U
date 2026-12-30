"""Extract only board facts from NX721J Recovery FDT, UDC status and signed-root trace."""
from pathlib import Path
import subprocess,json,hashlib,sys,re

def extract(case):
    c=case/'capture'; f=c/'fdt.bin'
    def read(p):return json.loads(p.read_bytes())
    def prop(node,key,typ='x'):
        raw=subprocess.check_output(['fdtget','-t'+typ,f,node,key],text=True).strip()
        return raw if typ=='s' else [int(i,16) for i in raw.split()]
    def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
    manifest={r['file']:r['sha256'] for r in read(c/'files.json')}
    assert read(c/'acquisition.json')['complete'] and digest(f)==manifest['fdt.bin']
    trace=read(case/'analysis/decoded.json')
    assert trace['revision'] in ('RAM6','RAM7','RAM8') and trace['trial_id']==read(c/'trace-receipt.json')['expected_trial_id']
    if trace['revision']=='RAM8':
        # Accept only this digest-checked, independently decoded
        # prefix for board inventory. Never treat an open trace as complete.
        assert trace['trial_id']=='fe7e60445aa8d34a62b034d9d48aeaf4'
        assert trace['status']=='incomplete' and trace['valid_frames']==97 and trace['dropped']==0
        assert trace['sha256']=='25c9f35babcabf857bd2916461dc9c6851acfc04d27755a809b5108bbf30dadc'
    else:
        assert trace['status']=='closed'
    assert trace['sha256']==digest(c/'trace.bin')==manifest['trace.bin']
    rec,=[e for e in trace['events'] if e['code']=='1A5']
    core='/soc/ssusb@a600000/dwc3@a600000'
    phy='/soc/hsphy@88e3000'
    sm='/soc/apps-smmu@15000000'
    rep='/soc/qcom,spmi@c42d000/qcom,pm8550b@7/qcom,eusb2-repeater@fd00'
    host,sid,mask=prop(core,'iommus')
    assert [host]==prop(sm,'phandle') and mask==0
    assert prop(core,'usb-phy')[0]==prop(phy,'phandle')[0]
    assert prop(phy,'usb-repeater')==prop(rep,'phandle')
    act=prop(sm,'qcom,actlr')
    assert len(act)%3==0
    actlr=[v for i,m,v in zip(act[::3],act[1::3],act[2::3]) if ((i^sid)&~m)==0]
    status=(case/'recovery-usb.txt').read_text()
    assert '/a600000.dwc3/state\nconfigured' in status and '/current_speed\nhigh-speed' in status
    assert re.search(r'GICv3\s+165 Level\s+dwc3',status)
    v=dict(board='NX721J',fdt_sha256=digest(f),trace_sha256=trace['sha256'],recovery_usb_sha256=digest(case/'recovery-usb.txt'),
        dwc3=prop(core,'reg'),spi=prop(core,'interrupts'),mode=prop(core,'dr_mode','s'),
        sid=sid,mask=mask,iova_pool=prop(core,'qcom,iommu-dma-addr-pool'),
        smmu=prop(sm,'reg'),smmu_type=prop(sm,'compatible','s'),handoff=prop(sm,'qcom,handoff-smrs'),
        tbu=prop(sm+'/anoc_1_qtb@16f1000','qcom,stream-id-range'),iova_width=prop(sm+'/anoc_1_qtb@16f1000','qcom,iova-width')[0],
        usb_actlr=actlr,phy=prop(phy,'reg')[:2],repeater=prop(rep,'reg')[0],device_overrides=prop(rep,'qcom,param-override-seq'),
        gcc=prop('/soc/clock-controller@100000','reg'),tcsr=prop('/soc/clock-controller@1f40000','reg'),
        id0=rec['a']>>32,id1=rec['a']&0xffffffff,id2=rec['b']>>32,scr0=rec['b']&0xffffffff)
    if trace['revision']=='RAM7':
        assert trace['trial_id']=='8e2d4da7e92f55aa6f8ac0c244353f1b' and trace['dropped']==0
        def one(code):
            event,=[e for e in trace['events'] if e['code']==code]
            return event
        cfg,slots,banks,ctl=map(one,('1A6','1AB','1AC','1AD'))
        assert (cfg['a'],cfg['result'])==(15,4) and slots['clean']==100 and banks['eligible']==0
        assert banks['occupied']+banks['fsr']+banks['actlr']==(v['id1']&255)==71
        assert not actlr and (ctl['b']>>32)==3
        v.update(sampled_idle_actlr=ctl['b']>>32,ram7_exclusions={k:banks[k] for k in ('occupied','fsr','actlr')},
                 trial_id=trace['trial_id'])
    if trace['revision']=='RAM8':
        def one(code):
            event,=[e for e in trace['events'] if e['code']==code]
            return event
        cfg,slots,banks,aux=map(one,('1A6','1AB','1AC','1AE'))
        assert (cfg['a'],cfg['result'])==(15,4) and slots['clean']==100
        assert (banks['occupied'],banks['fsr'],banks['ctl'],banks['eligible'])==(3,4,64,0)
        assert not actlr and aux['aux_three']==64 and aux['aux_other']==aux['aux_zero']==0
        v.update(sampled_idle_actlr=3,ram8_exclusions={k:banks[k] for k in ('occupied','fsr','ctl')},
                 valid_trace_frames=trace['valid_frames'],trace_closed=False,trial_id=trace['trial_id'])
    return v

if __name__=='__main__':print(json.dumps(extract(Path(sys.argv[1])),indent=2))
