"""Execute baseline/fixed production packing and the unchanged kernel scan-lease parser."""
from pathlib import Path
import subprocess,tempfile,sys
base=Path('.local-build/nx26/kernel/native-metal-r3/src/rust/backend-xnu-adreno/src/lib.rs').read_text()
fixed=Path('.local-build/nx26/p0/scoped-empty/native-metal-r3/src/rust/backend-xnu-adreno/src/lib.rs').read_text()
def pack(s):
 a=s.index('        if self.v1_submit_batch &&',s.index('pub fn prepare_submit_ib_segments_with_manifest('))
 b=s.index('        let manifest_seq =',a)
 return s[a:b]
old,new=pack(base),pack(fixed)
assert old.replace(' && !scoped_imports.is_empty()','')==new
code=r"""
#[derive(Clone,Copy,Default)]struct NativeAdrenoAbiSubmitBuffer{handle:u64,iova:u64,bytes:u64}
struct Submit{buffer_count:u32,reserved:u32,buffers:[NativeAdrenoAbiSubmitBuffer;8]}
struct Params{flags:u32}struct Backend{v1_submit_batch:bool,params:Params}
const NATIVE_ADRENO_SUBMIT_SCOPED_IMPORTS:u32=0x80000000;
impl Backend{
fn old(&self,sub:&mut Submit,scoped_imports:&[u8],imports_all_valid:bool,resolved_source:&[(u64,u32,bool,u64)]){
 let resolved_imports=resolved_source.to_vec();
"""+old+r"""
}
fn fixed(&self,sub:&mut Submit,_scoped_imports:&[u8],imports_all_valid:bool,resolved_source:&[(u64,u32,bool,u64)]){
 let resolved_imports=resolved_source.to_vec();
"""+new+r"""
}
}
fn submit(n:u32)->Submit{Submit{buffer_count:n,reserved:0,buffers:[NativeAdrenoAbiSubmitBuffer::default();8]}}
fn main(){
 let b=Backend{v1_submit_batch:true,params:Params{flags:1<<30}};
 let mut old=submit(2);b.old(&mut old,&[],true,&[]);assert_eq!(old.reserved,0);
 let mut fixed=submit(2);b.fixed(&mut fixed,&[],true,&[]);assert_eq!(fixed.reserved,0x80000000);
 for valid in [false,true]{for cap in [false,true]{for v1 in [false,true]{
  let b=Backend{v1_submit_batch:v1,params:Params{flags:if cap{1<<30}else{0}}};
  let mut s=submit(2);b.fixed(&mut s,&[],valid,&[]);assert_eq!(s.reserved!=0,valid&&cap&&v1);
 }}}
 for n in [0,1,2,7,8,9]{
  let mut s=submit(n);b.fixed(&mut s,&[1,2],true,&[(17,1,false,0),(18,1,true,0)]);
  if n<=6{assert_eq!(s.reserved,0x80000002);assert_eq!(s.buffers[n as usize].handle,17);
   assert_eq!(s.buffers[n as usize].iova,0);assert_eq!(s.buffers[n as usize].bytes,1);
   assert_eq!(s.buffers[n as usize+1].bytes,3);}
  else{assert_eq!(s.reserved,0);}
 }
 println!("PASS exact production Rust packing: complete empty, invalid, unnegotiated and insufficient-capacity cases");
}
"""
kernel=r"""
#include <cassert>
#include <cstdio>
#include "ZornScanLease26.h"
struct Entry {uint64_t handle,iova,bytes;};
struct Batch {uint32_t buffer_count=2,reserved=0;Entry buffers[8]{};};
struct Surface {unsigned generation;};
int main(){
 namespace S=ZornScopedImports26;namespace L=ZornScanLease26;
 Batch old;S::Scope a{};auto none=[](uint64_t,bool,void*&){assert(false);return false;};
 assert(S::inspect(old,none,a) && !a.present);
 assert(L::conflictAll(a,[](void*){return true;},[](void*){return 2u;},9u));
 Batch fixed;fixed.reserved=S::Scoped;S::Scope b{};
 assert(S::inspect(fixed,none,b) && b.present && !b.writes);
 assert(!L::conflictAll(b,[](void*){return true;},[](void*){return 2u;},9u));
 Surface shown{9},other{10};
 auto lookup=[&](uint64_t h,bool,void *&out){out=h==17?&shown:h==18?&other:nullptr;return out!=nullptr;};
 auto conflict=[&](const S::Scope &scope){return L::conflictAll(scope,[](void*){return true;},[](void *p){return static_cast<Surface*>(p)->generation;},9u);};
 fixed.reserved=S::Scoped|1;fixed.buffers[2]={17,0,S::Read|S::Write};
 assert(S::inspect(fixed,lookup,b) && conflict(b));
 fixed.buffers[2]={18,0,S::Read|S::Write};assert(S::inspect(fixed,lookup,b) && !conflict(b));
 fixed.buffers[2]={0,0,S::Read|S::Write};assert(!S::inspect(fixed,lookup,b));
 fixed.buffers[2]={18,1,S::Read|S::Write};assert(!S::inspect(fixed,lookup,b));
 fixed.reserved=S::Scoped|9;assert(!S::inspect(fixed,lookup,b));
 puts("PASS unchanged kernel parser and scan-lease guard: explicit empty disjoint, true scan conflict retained, invalid suffix refused");
}
"""
with tempfile.TemporaryDirectory() as tmp:
 p=Path(tmp);(p/'pack.rs').write_text(code);(p/'kernel.cpp').write_text(kernel)
 rust=Path('.local-build/nx26/rustup/toolchains/nightly-2026-11-03-aarch64-apple-darwin/bin/rustc')
 subprocess.run([rust,'--edition=2021','-A','unused_variables',p/'pack.rs','-o',p/'pack'],check=True)
 subprocess.run([p/'pack'],check=True)
 subprocess.run(['xcrun','clang++','-std=c++17','-O1','-fsanitize=address,undefined','-fno-sanitize-recover=all',
  '-iquote','references/UniXNU-zorn/patches/gpu/ios26-perf-dvfs',p/'kernel.cpp','-o',p/'kernel'],check=True)
 subprocess.run([p/'kernel'],check=True)
