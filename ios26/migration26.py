"""K80 post-install migration preferences, bounded to the retained 23G90 Data."""
import hashlib
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import capture10
import timeout26
from firmware26 import require, sha

HERE = Path(__file__).resolve().parent
HEADERS = ('NX721JMigrationPolicy26.h', 'NX721JMigration26.inc')


def arrays(source):
    result = {}
    for name in ('dm_bytes', 'mig_bytes'):
        anchor = 'static const unsigned char ' + name + '[] = {'
        require(source.count(anchor) == 1, 'K80 migration baseline array drift')
        body = source.split(anchor)[1].split('};', 1)[0]
        result[name] = bytes(int(x, 16) for x in re.findall('0x([0-9a-f]{2})', body))
    return result


def check_reference(ref):
    upstream = ref / 'patches/storage/ios26-unixnu-ramblock/build-writable.py'
    expected = arrays(upstream.read_text())
    actual = arrays((HERE / HEADERS[0]).read_text().replace('nx26_dm_bytes[]={', 'dm_bytes[] = {')
                    .replace('nx26_mig_bytes[]={', 'mig_bytes[] = {'))
    require(actual == expected, 'Migration data differs from pinned K80')
    require([len(expected[n]) for n in ('dm_bytes', 'mig_bytes')] == [138, 295], 'Baseline sizes')
    return {n: hashlib.sha256(b).hexdigest() for n, b in expected.items()}


def change(text):
    text = capture10.insert(text, 'static int\nexec_activate_image(struct image_params *imgp)',
                            '#include "NX721JMigration26.inc"')
    return capture10.swap(text, '\t\tzorn26_hide_placeholders_reset_once(p);',
        '\t\terror = nx26_resume_migration(p);\n'
        '\t\tif (error == EAGAIN) zorn26_hide_placeholders_reset_once(p);\n'
        '\t\telse if (error) goto bad_notrans;')


def compile_trace(kernel, dest, report):
    """Use R10's exact baseline check and original compiler recipe in one staging directory."""
    ref = kernel.parents[2] / 'references/UniXNU-zorn'
    baseline_data = check_reference(ref)
    original_headers, original_change = capture10.headers, capture10.change
    def headers(directory):
        original_headers(directory)
        for name in HEADERS:shutil.copyfile(HERE/name,directory/name)
    def changed(name, text):
        text = original_change(name,text)
        return change(text) if name == 'kern_exec' else text
    capture10.headers, capture10.change = headers, changed
    try:
        capture10.compile_trace(kernel,dest,report)
    finally:
        capture10.headers, capture10.change = original_headers, original_change
    units = json.loads((report/'objects.json').read_text())
    unit = units['kern_exec']
    for name in HEADERS:shutil.copyfile(HERE/name,report/name)
    record = dict(builder=sha(Path(__file__)), headers={n:sha(HERE/n) for n in HEADERS},
                  baseline_object=unit['baseline'],baseline_source=unit['source'],recipe=unit['recipe'],
                  edited_source=unit['edited_source'],object=unit['diagnostic'],reference_data=baseline_data,
                  profile='K80-23G90-post-SystemAppMigrator',preserves_first_install=True,
                  skips_remaining_hardware_migrations=True,does_not_qualify_hardware_services=True,
                  original_exec_baseline_recompiled_byte_exact=True)
    (report/'migration-resume.json').write_text(json.dumps(record,indent=2)+chr(10))
    print('PASS original exec baseline byte-exact; compiled migration handoff through R10 recipe',flush=True)


def check_kernel(base, result):
    record = json.loads((result/'migration-resume.json').read_text())
    require(record['builder']==sha(Path(__file__)) and record['headers']=={n:sha(HERE/n) for n in HEADERS}
            and record['reference_data']==check_reference(base/'references/UniXNU-zorn')
            and record['kernel_sha256']==sha(result/'linked/kernel.macho')
            and record['baseline_object'] != record['object']
            and record['object']==json.loads((result/'objects.json').read_text())['kern_exec']['diagnostic'], 'Migration receipt drift')
    for name in HEADERS:require(sha(result/name)==sha(HERE/name),'Retained migration source drift')
    raw=(result/'linked/kernel.macho').read_bytes()
    require(b'.nx26-resume' in raw and b'K80 23G90 Data v1' in raw, 'Missing migration implementation')
    return record
