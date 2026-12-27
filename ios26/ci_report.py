"""Collect a bounded CI report. Only export a diagnostic kernel after validation."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys


def inspect(data):
    head = struct.unpack_from('<8I', data)
    if head[:4] != (0xfeedfacf, 0x100000c, 0xc0000002, 2):
        raise ValueError('Expected thin arm64e MH_EXECUTE')
    at = 32
    segments = []
    sections = set()
    entry = undef = None
    for _ in range(head[4]):
        kind, size = struct.unpack_from('<II', data, at)
        if size < 8 or size % 8 or at + size > 32 + head[5]:
            raise ValueError('Bad Mach-O command')
        if kind == 25:
            va, vm, off, n, _, prot, cnt = struct.unpack_from('<QQQQiiI', data, at + 24)
            if size < 72 + 80*cnt or off+n > len(data) or n > vm:
                raise ValueError('Bad segment')
            if vm:
                segments.append((va, vm, n, prot))
            for i in range(cnt):
                section, segment = struct.unpack_from('<16s16s', data, at+72+i*80)
                sections.add((segment.rstrip(b'\0'), section.rstrip(b'\0')))
        elif kind == 5 and size == 288:
            entry = struct.unpack_from('<Q', data, at+272)[0]
        elif kind == 11:
            undef = struct.unpack_from('<I', data, at+28)[0]
        at += size
    if at != 32+head[5] or entry is None or not any(
            va <= entry < va+n and prot & 4 for va, vm, n, prot in segments):
        raise ValueError('Invalid executable entry point')
    base = min(s[0] for s in segments) & ~((32 << 20) - 1)
    return dict(sha256=hashlib.sha256(data).hexdigest(), size=len(data), base=hex(base),
                entry=hex(entry), undefined=undef, segments=len(segments),
                pac_config=(b'__DATA', b'__pac_config') in sections,
                pac_keys_section=(b'__DATA', b'__pac_keys') in sections)


def main(work, out):
    out.mkdir(parents=True, exist_ok=True)
    errors = []
    report = dict(commit=os.environ.get('GITHUB_SHA'), bootable=False)
    for path in sorted(work.glob('build-*/logs/**/*.log')) + sorted(out.glob('*.log')):
        with path.open(errors='replace') as f:
            for line in f:
                if any(t in line for t in ('error:', 'Error:', 'fatal:', 'Undefined symbols', 'ld: ',
                                           '*** [', 'ModuleNotFoundError', 'FAILED ', 'not found')):
                    errors.append(path.name + ' ' + line.strip()[:480])
                    if len(errors) >= 60:
                        break
        if len(errors) >= 60:
            break
    for path in work.glob('build-*/logs/xnu.log'):
        with path.open('rb') as stream:
            stream.seek(max(0, path.stat().st_size - 256*1024))
            (out/'xnu.log').write_bytes(stream.read())
    for path in work.glob('build-*/kernel-report.json'):
        shutil.copyfile(path, out/path.name)
    pid = work/'pid1/pid1-receipt.json'
    if pid.is_file():
        shutil.copyfile(pid, out/pid.name)
    if errors:
        (out/'diagnostics.txt').write_text('\n'.join(errors)+'\n')
        for line in errors[:8]:
            print('::error::'+line.replace('%', '%25'))
    files = sorted(work.glob('build-*/obj26/**/mach.*.unstripped'))
    if not files:
        files = sorted(work.glob('build-*/obj26/**/mach.*.unstripped.noctf'))
    files += sorted(work.glob('build-*/kernel/kernel.macho'))
    report['candidates'] = [p.name for p in files]
    try:
        if not files:
            raise ValueError('No unstripped linked kernel. Inspect build and subsystem logs.')
        p = files[0]
        raw = p.read_bytes()
        if b'DEVELOPMENT_ARM64_NX721J' not in raw or b'Darwin Kernel Version 25.6.0' not in raw:
            raise ValueError('Unexpected diagnostic target or kernel version')
        report.update(inspect(raw))
        print(json.dumps(report, indent=2))
        driver = work/'sources/UniXNU-zorn/patches/ios26-from-scratch/uefi/darwinboot26/DarwinBootPkg/Driver'
        tool = work/'verify-loader'
        subprocess.run(['xcrun', '--sdk', 'macosx', 'clang', '-O2', '-I', str(driver),
                        str(Path(__file__).with_name('verify_loader.c')), '-o', str(tool)], check=True)
        report['loader_status'] = subprocess.run([str(tool), str(p), report['base']]).returncode
        nm = subprocess.check_output(['xcrun', 'nm', str(p)], text=True)
        report['symbols'] = {s: any(line.endswith(' '+s) for line in nm.splitlines()) for s in
                             ('_nx721j_boot_mark', '_nx721j_ufs_handoff', '_arm_init', '__start')}
        if (report['loader_status'] or not all(report['symbols'].values()) or report['undefined'] != 0
                or not report['pac_config'] or not report['pac_keys_section']):
            raise ValueError('Failed NX721J Mach-O / DarwinBoot26 metadata checks')
        if p.stat().st_size > 48 << 20:
            raise ValueError('Kernel exceeds CI diagnostic artifact size budget')
        shutil.copyfile(p, out/'kernel.macho')
    except Exception as e:
        report['failure'] = str(e)
        print('::error::'+str(e)[:450].replace('%', '%25'))
        raise
    finally:
        (out/'ci.json').write_text(json.dumps(report, indent=2)+'\n')


if __name__ == '__main__':
    main(Path(sys.argv[1]), Path(sys.argv[2]))
