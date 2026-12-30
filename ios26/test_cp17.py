from pathlib import Path
import tempfile,sys,subprocess,json
from gpu_cp26 import CP,cp_guard,row_for
from test_gx16 import check
from test_k80_identity26 import BASE,LAB,REF


def verify(work):
    here=Path(__file__).resolve().parent
    old=(BASE/'RAM16-测试包/source/gpu-sources/NX721JGen7DarwinBoardOwner.cpp')
    target=work/'progress/gpu-sources'
    new=target/old.name
    orig,cur=old.read_text(),new.read_text()
    key='nativeAuthority.acquireExclusiveCpInitialization=[]'
    def predicate(s):
        i=s.index(key);j=s.index('    // The caller owns one recursive startup hold.',i)
        return s[i:j]
    assert predicate(cp_guard(orig))==predicate(cur)
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp)
        check(old,new,CP,cp_guard,'acquireExclusiveCpInitialization')
        code=(here/'test_native_power26.cpp').read_text()
        code=code.replace('cfg.initial+1==cfg.count','cfg.initial==(k?3:6)').replace('320000000:231000000','575000000:578000000').replace('cfg.bus==(k?4:1)','cfg.bus==(k?6:5)')
        (d/'power.cpp').write_text(code)
        subprocess.run(['xcrun','clang++','-std=c++17','-fsanitize=address,undefined','-fno-sanitize-recover=all',
                        '-iquote',target,'-iquote',LAB/'kernel/nx-board-include',d/'power.cpp','-o',d/'power'],check=True)
        subprocess.run([d/'power'],check=True)
    data=json.loads((target/'power.json').read_bytes())
    assert [row_for(b) for b in data['bins']]==[6,3]
    gmu=(target/'NX721JGen7GmuIrq26.cpp').read_text()
    assert gmu.count('nxRecordStop(source,')==8
    assert gmu.count('stopAndMask();')==(REF/'native/ios26/board/ZornGen7GmuIrq26.cpp').read_text().count('stopAndMask();')
    print('PASS all original GMU stops retained; nominal clocks follow the measured 12- and 5-row power tables')


if __name__=='__main__':verify(Path(sys.argv[1]))
