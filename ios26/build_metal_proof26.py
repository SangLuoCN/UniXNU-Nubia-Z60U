"""Separate host validation and iOS arm64e build. No deployment or private APIs."""
from pathlib import Path
import json, hashlib, sys, subprocess
here=Path(__file__).resolve().parent
shader=here.parents[1]/'UniXNU-zorn/native/ios26/userland/ZornMetalProbe193.metal'
probe=here/'NX721JMetalProof26.mm'


def run(out):
    out.mkdir(parents=True)
    records={}
    for sdk in ('iphoneos','macosx'):
        prefix=['xcrun','--sdk',sdk]
        air=out/(sdk+'.air')
        lib=out/(sdk+'.metallib')
        binary=out/(sdk+'-probe')
        target=['-target','arm64e-apple-ios26.0'] if sdk=='iphoneos' else []
        minimum=['-mios-version-min=26.0'] if sdk=='iphoneos' else []
        subprocess.run(prefix+['metal',*minimum,'-c',shader,'-o',air],check=True)
        subprocess.run(prefix+['metallib',air,'-o',lib],check=True)
        subprocess.run(prefix+['clang++','-std=c++17','-O2','-fobjc-arc','-fblocks',*target,probe,
                     '-framework','Metal','-framework','Foundation','-framework','IOSurface',
                     '-framework','CoreVideo','-o',binary],check=True)
        records[sdk]=dict(executable=hashlib.sha256(binary.read_bytes()).hexdigest(),
                          metallib=hashlib.sha256(lib.read_bytes()).hexdigest(),executed=False)
        if sdk=='macosx':
            r=subprocess.run([binary,lib],capture_output=True,timeout=75,text=True)
            (out/'host.log').write_text(r.stderr+r.stdout)
            if r.returncode or r.stdout.count('matched=1024')!=12:
                raise ValueError('Mac rendering test failed '+r.stderr)
            records[sdk].update(executed=True,matched=12*1024)
    (out/'proof.json').write_text(json.dumps(records,indent=2)+'\n')
    print('PASS Mac only, 12 submits, two queues, three IOSurfaces, 12288 pixels. iOS arm64e compiled only.')


if __name__=='__main__':run(Path(sys.argv[1]).resolve())
