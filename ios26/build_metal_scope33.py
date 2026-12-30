from pathlib import Path
import os,sys,runpy,subprocess,json,hashlib
root=Path(__file__).resolve().parents[3]
out=root/'.local-build/nx26/p0/scoped-empty/native-metal-r3'
baseline=root/'.local-build/nx26/kernel/native-metal-r3'
ref=root/'references/UniXNU-zorn'
rust=root/'.local-build/nx26/rustup/toolchains/nightly-2026-11-03-aarch64-apple-darwin/bin'
os.environ.update(ZORN_METAL_OUT=str(out),ZORN_RUST_BIN=str(rust),
 UNIXNU_WORKSPACE=str(root),UNIXNU_UPSTREAM=str(root/'.local-build/nx26/UniXNU'),
 ZORN_METAL_SCOPED_V1='1',ZORN_METAL_GMEM5_FB='1',ZORN_METAL_CA_TRIPLE='1',
 ZORN_METAL_CA_FREE_WAKEUP='1',ZORN_METAL_TILE64K='1',ZORN_METAL_GMEM5_FB_MULTI='0',ZORN_METAL_CA_LOWLAT_OFF='0',ZORN_METAL_MAINLINE_IR3='0',ZORN_METAL_TILE64K_FBADAPT='0',CARGO_HOME=str(root/'.local-build/nx26/cargo'),
 CARGO_NET_OFFLINE='true',RUSTUP_HOME=str(root/'.local-build/nx26/rustup'))
sys.path.insert(0,str(ref/'scripts'))
api=runpy.run_path(str(ref/'scripts/build-zorn-native-metal-r3.py'))
g=api['build_bundle'].__globals__
g['stage_and_patch_source']=lambda:out/'src'
# Only Rust changed. Existing C++/ObjC sources and their objects are exact
# copies of the verified baseline, including compiler assembly used for PAC.
proof=json.loads(out.parent.joinpath('source-proof.json').read_text())
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
for n,h in proof['source'].items():assert sha(out/'src'/n)==h,n
assert sha(baseline/'obj/NativeAdrenoMetalV2.s')==json.loads((baseline/'trust.json').read_text())['pac']['sha256']
for p in (baseline/'obj').rglob('*'):
 if p.is_file():assert sha(out/'obj'/p.relative_to(baseline/'obj'))==sha(p)
g['compile_parallel']=lambda jobs:None
original_run=subprocess.run
def run(args,*a,**kw):
 args=list(args)
 if '-S' in args and any(str(v).endswith('NativeAdrenoMetalV2.mm') for v in args):
  target=Path(args[args.index('-o')+1])
  assert target==out/'obj/NativeAdrenoMetalV2.s'
  assert sha(target)==proof.get('assembly_sha256',sha(baseline/'obj/NativeAdrenoMetalV2.s'))
  return subprocess.CompletedProcess(args,0)
 return original_run(args,*a,**kw)
subprocess.run=run
g['build_bundle'](root/'.local-build/nx26/mesa')
