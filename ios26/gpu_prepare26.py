"""Explicit GPU preparation candidate, isolated from legacy storage/CDC startup."""
import hashlib,json,shutil,subprocess,tempfile,runpy
from pathlib import Path
import gpu_sources26,gpu_start26,gpu_topology26,timeout26
from firmware26 import require,sha
HERE=Path(__file__).resolve().parent


def stage_objects(kernel,dest,report,*,ram_trace=False,k80_identity=False):
    base=kernel.parents[2];ref=base/'references/UniXNU-zorn'
    source_dir=report/'gpu-sources';start_dir=report/'gpu-start'
    source_report=gpu_sources26.generate(base,source_dir);gpu_start26.generate(base,start_dir,ram_trace=ram_trace,k80_identity=k80_identity)
    units=json.loads((kernel/'nx-board-compile.json').read_text())['units'];records={}
    import p0_26
    extra=[('Zorn'+unit,source_dir/('NX721J'+unit+'.cpp')) for unit in
           ('Gen7ArcNodes26','Gen7CxGdscNodes26','Gen7DarwinBoardOwner','Gen7StartupOwner26')] if p0_26.arguments() else []
    if p0_26.native():
        import gpu_native26
        power=gpu_native26.generate(base,source_dir)
        (source_dir/'power.json').write_text(json.dumps(power,indent=2)+'\n')
        extra.extend([('ZornGen7HostVoteData26',source_dir/'NX721JGen7HostVoteData26.cpp'),
                      ('ZornGen7AppIo26',source_dir/'NX721JGen7AppIo26.cpp'),
                      ('ZornGen7HostTables26',source_dir/'NX721JGen7HostTables26.cpp'),
                      ('NX721JUfsOwner26',source_dir/'NX721JUfsOwner26.cpp')])
    if p0_26.cp():extra.append(('ZornGen7GmuIrq26',source_dir/'NX721JGen7GmuIrq26.cpp'))
    if p0_26.validation():extra.append(('ZornGen7FirmwareAssets26',source_dir/'NX721JGen7FirmwareAssets26.cpp'))
    if p0_26.rsc_isolation():extra.append(('ZornGen7RscRuntime26',source_dir/'NX721JGen7RscRuntime26.cpp'))
    if p0_26.present() and (not p0_26.snapshot() or p0_26.snapshot_lock()):extra.append(('ZornGen7HostRing26',source_dir/'NX721JGen7HostRing26.cpp'))
    overlay=None
    if p0_26.full_display():
        import native_display28
        overlay=native_display28.prepare_sources(source_dir)
        extra.append(('ZornUiSceneService269',source_dir/'NX721JNativeScene28.cpp'))
    old_object=timeout26.OBJECT
    try:
        for name,changed in [
            ('ZornGen7IccInputs26',source_dir/'NX721JGen7IccInputs26.cpp'),
            ('ZornGen7IccVoter26',source_dir/'NX721JGen7IccVoter26.cpp'),
            ('ZornGen7SmmuDomain26',source_dir/'NX721JGen7SmmuDomain26.cpp'),
            *extra,
            ('ZornGen7ClockNodes26',source_dir/'NX721JGen7ClockNodes26.cpp'),
            ('ZornRootPlatform26',start_dir/'NX721JGpuRootPlatform26.cpp')]:
            unit,=[u for u in units if Path(u['source']).name==('NX721JUiSceneService269.cpp' if name=='ZornUiSceneService269' else name+'.cpp')]
            timeout26.OBJECT=unit['output'];build=timeout26.compiler(ref,kernel)
            baseline=kernel/'board-objs'/unit['output'];target=dest/'board-objs'/unit['output']
            with tempfile.TemporaryDirectory(dir=report) as tmp:
                tmp=Path(tmp)
                original=kernel/('NX721JUiSceneService269.cpp' if name=='ZornUiSceneService269' else name+'.cpp') if name in ('NX721JUfsOwner26','ZornUiSceneService269') else ref/'native/ios26/board'/f'{name}.cpp'
                build(original,tmp/'baseline.o',tmp/'logs')
                require(sha(tmp/'baseline.o')==sha(baseline),'GPU board baseline differs '+name)
                if overlay:
                    build=timeout26.compiler(ref,kernel,('-ivfsoverlay',str(overlay),'-iquote',str(overlay.parent)))
                build(changed,target,tmp/'logs')
            records[name]=dict(slot='board-objs/'+unit['output'],baseline=sha(baseline),source=sha(changed),object=sha(target))
    finally:timeout26.OBJECT=old_object
    recipe,=(kernel/'obj26').rglob('GenericARMPE.cpo.json');r=json.loads(recipe.read_text().strip().rstrip(','))
    source=Path(r['file']);baseline=recipe.with_suffix('');args=list(r['arguments'])
    oi=args.index('-o')+1;si=args.index(str(source));target=dest/'obj26'/baseline.relative_to(kernel/'obj26')
    with tempfile.TemporaryDirectory(dir=report) as tmp:
        tmp=Path(tmp);args[oi]=str(tmp/'baseline.o');subprocess.run(args,cwd=r['directory'],check=True)
        require(sha(tmp/'baseline.o')==sha(baseline),'GPU platform baseline differs')
        args[si]=str(start_dir/'NX721JGpuGenericARMPE.cpp');args[oi]=str(target);args+=['-iquote',str(source.parent)]
        subprocess.run(args,cwd=r['directory'],check=True)
    records['GenericARMPE']=dict(slot=str(target.relative_to(dest)),baseline=sha(baseline),source=sha(start_dir/'NX721JGpuGenericARMPE.cpp'),object=sha(target))
    files={str(p.relative_to(report)):sha(p) for folder in (source_dir,start_dir) for p in folder.iterdir() if p.is_file()}
    receipt=dict(builder=sha(Path(__file__)),generators={n:sha(HERE/n) for n in ['gpu_sources26.py','gpu_arc26.py','gpu_start26.py','gpu_topology26.py','NX721JGpuAdmission26.h']},
        source_fdt_sha256=gpu_topology26.LIVE_SHA,files=files,objects=records,
        selector='nx721j-gpu-prepare=1',preparation_only=True,
        existing_staged_root_owner_reused=True,additional_root_owner_created=False,cdc_not_restarted=True,
        gpu_runtime_enabled=False,metal_support_faked=False,hardware_validated=False,
        preparation_delay_ms=120000,native_interrupt_graph_checked=True)
    if p0_26.arguments():
        receipt['graphics'] = p0_26.receipt()
        receipt['preparation_only'] = False
        if p0_26.native():
            receipt.update(gpu_runtime_enabled=True,preparation_delay_ms=0)
    if overlay:
        receipt['native_display_headers']=native_display28.verify_headers(overlay.parent)
    (report/'gpu-prepare.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print(f'PASS {len(records)} exact GPU/platform baselines; independent NX GPU and CDC',flush=True)


def check_kernel(base,result):
    r=json.loads((result/'gpu-prepare.json').read_text())
    import p0_26
    if p0_26.arguments():
        require(r['graphics']==p0_26.receipt() and not r['preparation_only'],'Graphics inputs drift')
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/'expected'
            gpu_start26.generate(base,out,ram_trace=True,k80_identity=True)
            for path in out.iterdir():
                require(path.read_bytes()==(result/'gpu-start'/path.name).read_bytes(),'Generated GPU drift '+path.name)
    else:
        require('graphics' not in r and r['preparation_only'],'Unexpected GPU profile')
    require(r['builder']==sha(Path(__file__)) and r['source_fdt_sha256']==gpu_topology26.LIVE_SHA,'GPU preparation builder drift')
    require(r['generators']=={n:sha(HERE/n) for n in r['generators']},'GPU source generator drift')
    for n,h in r['files'].items():require(sha(result/n)==h,'GPU retained file drift '+n)
    if p0_26.full_display():
        import native_display28
        require(native_display28.verify_headers(result/'gpu-sources/display-native')==r['native_display_headers'],'Native display header drift')
    require(r['kernel_sha256']==sha(result/'linked/kernel.macho'),'GPU preparation kernel drift')
    require(b'NX721J GPU preparation submitted=' in (result/'linked/kernel.macho').read_bytes(),'Missing GPU-only creator')
    require(r['preparation_delay_ms']==(0 if p0_26.native() else 120000) and r['gpu_runtime_enabled']==p0_26.native() and
            b'NX721J GPU preparation deferred worker queued; actual preparation pending' in
            (result/'linked/kernel.macho').read_bytes(),'Missing deferred preparation entry')
    require(r['native_interrupt_graph_checked'] is True,'Missing native interrupt validation')
    require(r['existing_staged_root_owner_reused'] is True
            and r['additional_root_owner_created'] is False,'Unexpected GPU root owner policy')
    return r


def make_tree(ref,geometry,props):
    import trial26
    base=ref.parents[1]
    plain=trial26.trial_tree(ref,geometry,props)
    return gpu_topology26.project(base,base/'.local-build/nx26/gpu-live-20261230/live.dtb',plain)[0]


def plain_tree(ref,payload,props):
    import trial26
    base=ref.parents[1];api=runpy.run_path(str(ref/'scripts/build-zorn-ios26-adt.py'))
    geometry=json.loads((base/'.local-build/nx26/bound-root/device-geometry.json').read_text())
    plain=trial26.trial_tree(ref,geometry,props);pnode,_=api['parse_adt'](plain);actual,_=api['parse_adt'](payload)
    fields=api['find_node'](pnode,'/chosen')[0];chosen=dict(api['find_node'](actual,'/chosen')[0])
    for key in ('random-seed','houji,pac-entropy'):
        idx,=[i for i,(k,v) in enumerate(fields) if k==key];fields[idx]=(key,chosen[key])
    def encode(n):return api['encode_node'](n[0],[encode(c) for c in n[1]])
    return encode(pnode)


def validate_tree(ref,payload,original,expected,props):
    import trial26
    base=ref.parents[1]
    require(hashlib.sha256(payload).hexdigest()==expected,'GPU ADT digest mismatch')
    plain=plain_tree(ref,payload,props)
    trial26.validate_tree(ref,plain,original,hashlib.sha256(plain).hexdigest(),props)
    projected,_=gpu_topology26.project(base,base/'.local-build/nx26/gpu-live-20261230/live.dtb',plain)
    require(projected==payload,'GPU tree differs from exact measured projection')


def verify_tree(ref,payload,header,props):
    import tree26
    base=ref.parents[1];original=(base/'.local-build/nx26/bound-root/kernel.macho.adt').read_bytes()
    validate_tree(ref,payload,original,hashlib.sha256(payload).hexdigest(),props)
    # Run the unchanged CPU/UFS/direct-GIC verifier on the exactly restored
    # baseline view. Every added GPU byte was separately compared above.
    import k80_identity26 as k80
    aligned=k80.selected(props)
    if aligned:
        header=k80.consumer_header(ref,header)
    return tree26.verify(ref,plain_tree(ref,payload,props),header,k80_identity=aligned)
