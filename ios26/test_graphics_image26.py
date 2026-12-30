"""Compare re-extracted boot images. This checks packaging, not device behavior."""
from pathlib import Path
import json, os, sys
from test_k80_identity26 import BASE, REF, read_image, check_interrupts
from p0_26 import build_profile, strip_verified, receipt
from firmware26 import sha


def audit(path):
    os.environ['PATH']=str(BASE/'.local-build/mtools-4.0.49')+os.pathsep+os.environ['PATH']
    ram10,m0,fd0=read_image(BASE/'RAM10-测试包')
    pkg,m,fd=read_image(path)
    assert m0['boot_sha256']=='7b3b60feb71cbaf962861ef6585aa35404f1fca4c78cf1d09f130500c5421f88'
    g=json.loads((path/'checks/graphics.json').read_text())
    assert all(g[k]==v for k,v in receipt().items())
    assert strip_verified(m['args'])==m0['args']
    assert m['trace']['trial_id']!=m0['trace']['trial_id']
    assert g['trial_id']==m['trace']['trial_id'] and g['boot_sha256']==m['boot_sha256']
    assert m['trace']['absolute_lba']==m0['trace']['absolute_lba']+512
    assert m['populated_cow']['driver']==m0['populated_cow']['driver']
    assert all(m[k]==m0[k] for k in ('root_sha256','root_uuid','trust','components'))
    assert fd==fd0 and ram10['kernel.macho.trustcache']==pkg['kernel.macho.trustcache']
    assert 'NX11'.encode()+g['trial_id'].upper().encode() in pkg['kernel.macho']
    assert all(sha(path/'source'/n)==v for n,v in g['sources'].items())
    def table(blob):
        d=check_interrupts.nodes(blob['kernel.macho.adt'],REF)
        for key in ('random-seed','houji,pac-entropy'):d['/chosen'].pop(key)
        return {(name,k):v for name,props in d.items() for k,v in props.items()}
    a,b=table(ram10),table(pkg)
    diff=sorted(k for k in set(a)|set(b) if a.get(k)!=b.get(k))
    assert len(diff)==4 and all(n.startswith('/soc/rsc/drv/rpmh-regulator-') and
           k in ('vin-supply','pm_v8_s1_level-parent-supply') for n,k in diff),diff
    assert b['/chosen','zorn,ddr-device-type']==bytes([8,0,0,0])
    for n,k in diff:
        if k=='vin-supply':
            assert sum(v==b[n,k] for (p,key),v in b.items() if key=='phandle')==1
    return dict(boot_sha256=m['boot_sha256'],trial=g['trial_id'],ram10_sha256=m0['boot_sha256'],
                root_same=True,trust_same=True,firmware_same=True,cow_driver_same=True,
                adt_differences_excluding_entropy=diff,device_tested=False)


if __name__=='__main__':
    with build_profile('RAM11'):
        print(json.dumps(audit(Path(sys.argv[1]).resolve()),indent=2))
