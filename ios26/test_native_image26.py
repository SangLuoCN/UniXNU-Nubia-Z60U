"""Independent on-disk verification of the NX721J runtime trial and GPU table pins."""
from pathlib import Path
import os,sys,json,struct
import p0_26,gpu_power26
from test_k80_identity26 import read_image,BASE,LAB,REF,check_interrupts
from test_rsc12 import check
from firmware26 import sha
from gpu_topology26 import parse_fdt,LIVE_SHA

def verify(path):
    os.environ['PATH']=str(BASE/'.local-build/mtools-4.0.49')+os.pathsep+os.environ['PATH']
    img,v,fd=read_image(path)
    a,prev,fd0=read_image(BASE/'RAM11-测试包')
    assert prev['boot_sha256']=='f0c4d2955729124823f2f93faa57b4703fc786ca90ee934330f8858c122ce40f'
    cache_eviction=v['ram_trace']['profile'] in ('RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32')
    def previous_components(c):
        if not cache_eviction:return c
        assert c.keys()==v['components'].keys()
        return dict(c,poster_init=v['components']['poster_init'])
    staged=v['ram_trace']['profile'] in ('RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32')
    handoff=v['ram_trace']['profile'] in ('RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32')
    def previous_args(old):
        if not staged:return old
        key=' exec_env=backboardd:CA_DISABLE_ASYNCHRONOUS=1'
        assert old.count(key)==1
        return old.replace(key,'')
    if handoff:
        import scanout_handoff26 as sh
        fw=json.loads((path/'checks/firmware.json').read_bytes())['display_handoff']
        assert fd==sha(path/'firmware/SILICIUM_UEFI.fd') and fd!=fd0
        assert fw['efi_sha256']==sha(path/'firmware/DarwinBoot26.efi')
        assert fw['header_sha256']==__import__('hashlib').sha256(sh.generate(LAB/'gpu-live-20261230/live.dtb').encode()).hexdigest()
        assert sh.PROPERTY.encode()+b'\0' in img['kernel.macho']
    else:assert fd==fd0
    assert all(v[k]==prev[k] for k in ('root_sha256','root_uuid','trust'))
    stock=v['ram_trace']['profile']=='RAM21' or handoff
    if stock:
        import desktop10,tempfile
        assert {k for k in v['components'] if v['components'][k]!=prev['components'][k]}=={'poster_init'}
        assert v['components'].keys()==prev['components'].keys()
        audit=json.loads((path/'checks/desktop10.json').read_bytes())
        assert audit['stock_poster_views'] and audit['cdhash']==v['components']['poster_init']
        assert audit['source_sha256']==sha(Path(__file__).parent/('NX721JStock27.m' if v['ram_trace']['profile'] in ('RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32') else 'NX721JStock26.m' if cache_eviction else 'NX721JStock21.m'))
        assert not v['populated_cow']['home_snapshot_conditional_pages']
        assert v['populated_cow']['driver']!=prev['populated_cow']['driver']
        with tempfile.TemporaryDirectory() as tmp:
            report=path.parent/(('build-checkpoint-budget-' if v['ram_trace']['profile']=='RAM32' else 'build-retained-gate-' if v['ram_trace']['profile']=='RAM31' else 'build-native-scan-' if v['ram_trace']['profile']=='RAM30' else 'build-native-handoff-' if v['ram_trace']['profile']=='RAM29' else 'build-full-p0-' if v['ram_trace']['profile']=='RAM28' else 'build-poster-deferred-' if v['ram_trace']['profile']=='RAM27' else 'build-poster-cache-' if cache_eviction else 'build-snapshot-lock-' if v['ram_trace']['profile']=='RAM25' else 'build-pipeline-' if v['ram_trace']['profile']=='RAM24' else 'build-snapshot-' if staged else 'build-handoff-' if handoff else 'build-present-')+path.name.split('-')[-1])/'progress'
            assert img['kernel.macho.trustcache']==desktop10.cache(report,v['components'],Path(tmp)/'expected.trustcache')
    else:
        assert img['kernel.macho.trustcache']==a['kernel.macho.trustcache']
        assert v['components']==prev['components'] and v['populated_cow']['driver']==prev['populated_cow']['driver']
    assert v['populated_cow']['volatile_writes'] and v['populated_cow']['read_only_base']
    assert v['trace']['trial_id']!=prev['trace']['trial_id']
    profile=v['ram_trace']['profile']
    assert profile in ('RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32')
    assert v['trace']['absolute_lba']==prev['trace']['absolute_lba']+(int(profile[3:])-11)*512
    if profile=='RAM13':
        older=json.loads((BASE/'RAM12-测试包/boot/verified.json').read_text())
        assert older['boot_sha256']=='b738b2285f8ddbd5e603c1c93402af6ca6fcb38a629a3be36a27628b3eff5fc7'
        assert v['trace']['absolute_lba']==older['trace']['absolute_lba']+512==122176256
        assert v['trace']['trial_id']!=older['trace']['trial_id']
        assert v['args']==older['args']
        assert v['components']==older['components']
        assert (path/'source/emitted/NX721JTraceStore26.inc').read_text().count('if(nxRamSelected())nx13MountedGpu();')==1
    if profile in ('RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
        prior,meta,_=read_image(BASE/'RAM13-测试包')
        assert meta['boot_sha256']=='422321bf3fc93b10506d0ad541024e7d4524888b7c664556b7155c64360f7a1b'
        assert v['args']==previous_args(meta['args']) and v['trace']['absolute_lba']=={'RAM14':122176768,'RAM15':122177280,'RAM16':122177792,'RAM17':122178304,'RAM18':122178816,'RAM19':122179328,'RAM20':122179840,'RAM21':122180352,'RAM22':122180864,'RAM23':122181376,'RAM24':122181888,'RAM25':122182400,'RAM26':122182912,'RAM27':122183424,'RAM28':122183936,'RAM29':122184448,'RAM30':122184960,'RAM31':122185472,'RAM32':122185984}[profile]
        assert v['trace']['trial_id']!=meta['trace']['trial_id']
    with p0_26.build_profile('RAM11'): args=p0_26.strip_verified(prev['args'])
    with p0_26.build_profile(profile):
        assert p0_26.strip_verified(v['args'])==previous_args(args)
        g=json.loads((path/'checks/graphics.json').read_text())
        assert all(g[k]==value for k,value in p0_26.receipt().items())
    assert 'zorn26_gpu_cpu_memory_prep' not in v['args'] and 'zorn26_gpu_cdc' not in v['args']
    assert 'zorn26_data_write' not in v['args'] and len(v['args'].encode())<1024
    assert g['profile']==v['ram_trace']['profile']==profile
    assert g['boot_sha256']==v['boot_sha256'] and g['trial_id']==v['trace']['trial_id']
    assert all(sha(path/'source'/k)==h for k,h in g['sources'].items())
    assert ('NX'+profile[3:]).encode()+v['trace']['trial_id'].upper().encode()+b'\0' in img['kernel.macho']
    check(a['kernel.macho.adt'],img['kernel.macho.adt'])
    def normalize(blob):
        data=check_interrupts.nodes(blob,REF)
        for k in ('random-seed','houji,pac-entropy'):data['/chosen'].pop(k)
        return data
    original=normalize(a['kernel.macho.adt'])
    current=normalize(img['kernel.macho.adt'])
    if handoff:
        assert current['/chosen'].pop(sh.PROPERTY)==bytes(44)
        old,m21,_=read_image(BASE/'RAM21-测试包')
        assert m21['boot_sha256']=='cad3e1cb992109b3b3083738aafafb3b177fb058359273bc4574f7937f599b3d'
        assert normalize(old['kernel.macho.adt'])==current
        assert v['args']==previous_args(m21['args']) and v['components']==previous_components(m21['components'])
        assert cache_eviction or img['kernel.macho.trustcache']==old['kernel.macho.trustcache']
        assert v['populated_cow']['driver']==m21['populated_cow']['driver']
    assert not {'#address-cells','#size-cells'}&set(original['/soc'])
    original['/soc'].update({'#address-cells':struct.pack('<I',2),'#size-cells':struct.pack('<I',2)})
    if profile in ('RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
        from media_dt26 import props
        from gpu_topology26 import ARM_BASE
        assert original==normalize(prior['kernel.macho.adt'])
        for dev in ('gpu','gmu'):
            node='/arm-io/'+dev
            expected=props(dev,ARM_BASE)
            assert current[node]['reg']==expected['reg']
            assert original[node]['reg-names']!=current[node]['reg-names']==expected['reg-names']
            original[node]['reg-names']=expected['reg-names']
    if profile in ('RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
        import runpy
        ram14,m14,_=read_image(BASE/'RAM14-测试包')
        assert m14['boot_sha256']=='9896f73f01f1d4d1d6be361277fdefb1bbc8a5424d66a8494622d15d7326457a'
        assert v['trace']['trial_id']!=m14['trace']['trial_id']
        assert original==normalize(ram14['kernel.macho.adt'])
        parent='/arm-io/gpu-smmu'
        qtb=parent+'/gpu-qtb'
        assert original[parent].pop('ranges')==b''
        original[parent]['#address-cells']=struct.pack('<I',2)
        assert original[parent]['#size-cells']==struct.pack('<I',1)
        k80=runpy.run_path(str(REF/'scripts/zorn_ios26_gpu_qtb_adt.py'))['PROPERTIES']
        assert all(current[qtb][k]==v for k,v in k80.items())
        for key in ('reg','reg-names','k80,source-icc-route'):original[qtb][key]=k80[key]
    if profile in ('RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
        old,m15,_=read_image(BASE/'RAM15-测试包')
        assert m15['boot_sha256']=='5cb4f648d13dd88663b4d89e0f8622da2eb7ad5be5d3fb81531c32ecaae77c1a'
        assert v['args']==previous_args(m15['args']) and v['trace']['trial_id']!=m15['trace']['trial_id']
        assert normalize(old['kernel.macho.adt'])==current
    if profile in ('RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
        old,m16,_=read_image(BASE/'RAM16-测试包')
        assert m16['boot_sha256']=='e253a49b9d313812447729d74a80020f3ac4211ada4657ae80b0f601d4f6b8c6'
        assert v['args']==previous_args(m16['args']) and v['trace']['trial_id']!=m16['trace']['trial_id']
        assert normalize(old['kernel.macho.adt'])==current
    if profile in ('RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
        old,m17,_=read_image(BASE/'RAM17-测试包')
        assert m17['boot_sha256']=='ae3a4c3e6434818e1199e0ecc7de4d0e58705ac736b56781a5e4d447872bac5a'
        assert v['args']==previous_args(m17['args']) and v['trace']['trial_id']!=m17['trace']['trial_id']
        assert normalize(old['kernel.macho.adt'])==current
    if profile in ('RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
        old,m18,_=read_image(BASE/'RAM18-测试包')
        assert m18['boot_sha256']=='1058001eebc7bdc7063a16e6f2d11109e70ebdd99fa3a5d17997fbe634f7f20a'
        assert v['args']==previous_args(m18['args']) and v['trace']['trial_id']!=m18['trace']['trial_id']
        assert normalize(old['kernel.macho.adt'])==current
        for name in ('gen70900_sqe.fw','gen70900_aqe.fw'):
            payload=(LAB/'firmware/gpu'/name).read_bytes()
            assert payload in img['kernel.macho'] and payload in old['kernel.macho']
    if profile in ('RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
        old,m19,_=read_image(BASE/'RAM19-测试包')
        assert m19['boot_sha256']=='0712e6e96042ebde43d48ba793458c4e9b9cb1a7d4f465b1aca6acb7d1f64622'
        assert v['args']==previous_args(m19['args']) and v['trace']['trial_id']!=m19['trace']['trial_id']
        assert normalize(old['kernel.macho.adt'])==current
        assert b'zorn-wifi26' in old['kernel.macho'] and b'zorn-wifi26' in img['kernel.macho']
    if profile in ('RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
        old,m20,_=read_image(BASE/'RAM20-测试包')
        assert m20['boot_sha256']=='9728183412abee3c0880c45f141424e6020ec22f6e2311eaa5982a3b767f346e'
        assert v['args']==previous_args(m20['args']) and v['trace']['trial_id']!=m20['trace']['trial_id']
        assert normalize(old['kernel.macho.adt'])==current
    if staged:
        old,m22,fd22=read_image(BASE/'RAM22-测试包')
        assert m22['boot_sha256']=='7621ff4a1785c0d0e6146581ec13bfbd8432cfdd23dff93e6ea76bba4c4a0a32'
        assert fd==fd22 and not v.get('surface_sync') and v['args']==previous_args(m22['args'])
        assert 'exec_env=' not in v['args'] and b'CA_DISABLE_ASYNCHRONOUS=1' not in img['kernel.macho']
        assert normalize(old['kernel.macho.adt'])==normalize(img['kernel.macho.adt'])
    if profile in ('RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
        old,m23,fd23=read_image(BASE/'RAM23-测试包')
        assert m23['boot_sha256']=='eac28c8f60e7526e848ecfb7e9087b81eb4630bb84a2503a16bf0731029d3a04'
        assert fd==fd23 and v['args']==m23['args'] and v['components']==previous_components(m23['components'])
        assert normalize(old['kernel.macho.adt'])==normalize(img['kernel.macho.adt'])
        assert cache_eviction or img['kernel.macho.trustcache']==old['kernel.macho.trustcache']
    if profile=='RAM25':
        old,m24,fd24=read_image(BASE/'RAM24-测试包')
        assert m24['boot_sha256']=='61f76df0c41b36c89252a5c1ca10fa5e883de96105d0761dcbfb44ddf23627a6'
        assert fd==fd24 and v['args']==m24['args'] and v['components']==previous_components(m24['components'])
        assert normalize(old['kernel.macho.adt'])==normalize(img['kernel.macho.adt'])
        assert cache_eviction or img['kernel.macho.trustcache']==old['kernel.macho.trustcache']
    if cache_eviction:
        old,m25,fd25=read_image(BASE/'RAM25-测试包')
        assert m25['boot_sha256']=='827f6ee8d19d5a2cf48c3dbcc877ad37b5f30ee786da8c1083de889ba4280517'
        assert fd==fd25 and v['args']==m25['args']
        assert {k for k in v['components'] if v['components'][k]!=m25['components'][k]}=={'poster_init'}
        assert normalize(old['kernel.macho.adt'])==normalize(img['kernel.macho.adt'])
        assert json.loads((path/'checks/desktop10.json').read_bytes())['verified_bad_cache_eviction']
    assert original==current
    live=LAB/'gpu-live-20261230/live.dtb'
    assert sha(live)==LIVE_SHA
    data=gpu_power26.inventory(parse_fdt(live.read_bytes()))
    for b in data['bins']:
        for r in b['rows']:
            assert struct.pack('<7I',*r) in img['kernel.macho'],r
    return dict(profile=profile,boot=v['boot_sha256'],trial=v['trace']['trial_id'],firmware_and_root_unchanged=not handoff,display_firmware=handoff,root_unchanged=True,
        trust_unchanged=not stock,stock_poster_views=stock,volatile_data=True,verified_power_rows=17,boot_arguments=len(v['args']),rsc_reg_count=3,device_verified=False)
if __name__=='__main__':
    path=Path(sys.argv[1]).resolve()
    result=verify(path)
    (path/'checks/runtime-readback.json').write_text(json.dumps(result,indent=2)+'\n')
    print(result)
