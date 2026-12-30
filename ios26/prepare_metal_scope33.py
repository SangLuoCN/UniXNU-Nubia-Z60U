"""Prepare the unintegrated empty-scope NativeMetal experiment from the verified local baseline."""
from pathlib import Path
import hashlib
import json
import subprocess


def main():
    root = Path(__file__).resolve().parents[3]
    baseline = root / '.local-build/nx26/kernel/native-metal-r3'
    out = root / '.local-build/nx26/p0/scoped-empty/native-metal-r3'
    if not baseline.is_dir() or out.exists():
        raise SystemExit('需要已验证的本地基线及尚不存在的实验输出目录；不会覆盖已有实验。')
    out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(['cp', '-cR', baseline, out], check=True)
    relative = 'rust/backend-xnu-adreno/src/lib.rs'
    path = out / 'src' / relative
    old = path.read_text()
    needle = 'if self.v1_submit_batch && (self.params.flags & (1 << 30)) != 0 && !scoped_imports.is_empty() && imports_all_valid {'
    if old.count(needle) != 1:
        raise SystemExit('基线源码与已审计的准备提交路径不匹配。')
    path.write_text(old.replace(needle, needle.replace(' && !scoped_imports.is_empty()', '')))
    sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
    before = {str(p.relative_to(baseline / 'src')): sha(p)
              for p in (baseline / 'src').rglob('*') if p.is_file()}
    after = {str(p.relative_to(out / 'src')): sha(p)
             for p in (out / 'src').rglob('*') if p.is_file()}
    if before.keys() != after.keys() or [n for n in before if before[n] != after[n]] != [relative]:
        raise SystemExit('实验中存在未授权的额外源码变化。')
    proof = dict(baseline=str(baseline), out=str(out), baseline_source=before,
                 source=after, changed=[relative],
                 native_metal_commit='bb5a94e9436866d5ed7327c5229421c84f547f07',
                 preserves_import_validation=True, preserves_capacity_check=True,
                 preserves_permissions=True, explicit_complete_empty_scope=True,
                 unknown_scope_still_legacy=True, device_validated=False)
    (out.parent / 'source-proof.json').write_text(json.dumps(proof, indent=2) + '\n')
    print('已准备独立实验源码，未集成测试镜像或进行实机操作。')


if __name__ == '__main__':
    main()
