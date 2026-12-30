"""Compile the original and observed predicates together. Exercise every true/false combination."""
import re,sys,subprocess,tempfile
from pathlib import Path
from gpu_gx26 import CONDITIONS,trace_guard


def check(base,current,conditions=CONDITIONS,transform=trace_guard,site='acquireExclusiveGpuRegisterConfiguration'):
    old=base.read_text()
    instrumented=transform(old)
    def predicate(source,record):
        at=source.index('nativeAuthority.'+site+'=[]')
        begin=source.index('            uint32_t evaluated=0' if record else '            const bool ready=',at)
        end=source.index('            IORecursiveLockUnlock(state.gates.startup);',begin)
        code=source[begin:end]
        for i in sorted(range(len(conditions)),key=lambda j:-len(conditions[j])):
            condition=conditions[i]
            code,n=re.subn(r'\s*'.join(map(re.escape,condition)),f'condition({i})',code)
            assert n==1,condition
        return code
    assert 0<len(conditions)<20
    test='''#include <cstdint>
#include <cstdio>
#include <cassert>
static uint32_t bits=0,readCount=0;
static bool condition(unsigned i){assert(readCount++==i);return bits&(1u<<i);}
static bool original(){
'''+predicate(old,False)+'''
    return ready;
}
static bool observed(){
'''+predicate(instrumented,True)+'''
    assert(evaluated==((1u<<readCount)-1u));
    assert(passed==(bits&evaluated));
    return ready;
}
int main(){
    for(bits=0;bits<(1u<<COUNTS);++bits){
        readCount=0;
        const bool a=original();const auto before=readCount;
        readCount=0;
        const bool b=observed();
        assert(before==readCount && a==b && b==(bits==((1u<<COUNTS)-1)));
    }
    puts("PASS CASES input combinations: identical outcome, identical read order, identical short-circuit count");
}
'''
    test=test.replace('COUNTS',str(len(conditions))).replace('CASES',str(1<<len(conditions)))
    assert predicate(instrumented,True)==predicate(current.read_text(),True)
    with tempfile.TemporaryDirectory() as tmp:
        src=Path(tmp)/'gx.cpp'
        src.write_text(test)
        subprocess.run(['xcrun','clang++','-std=c++17','-fsanitize=address,undefined','-fno-sanitize-recover=all',src,'-o',src.with_suffix('')],check=True)
        subprocess.run([src.with_suffix('')],check=True)


if __name__=='__main__':check(*map(Path,sys.argv[1:]))
