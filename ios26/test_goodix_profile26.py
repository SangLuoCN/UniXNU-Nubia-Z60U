"""Run Berlin protocol and display inverse checks with the fixed reference ABI."""
from pathlib import Path
import subprocess
import tempfile

HERE=Path(__file__).resolve().parent
BASE=HERE.parents[2]


def main():
    ref=BASE/'references/UniXNU-zorn'
    nx=BASE/'references/UniXNU-nx769j/package/touch/GoodixTouch.cpp'
    text=nx.read_text()
    assert 'type == 1 || type == 3' in text and 'seen |= (uint16_t)(1u << id)' in text
    with tempfile.TemporaryDirectory() as temp:
        target=Path(temp)/'goodix'
        subprocess.run(['xcrun','clang++','-std=c++17','-Wall','-Wextra','-Werror',
                        '-fsanitize=address,undefined','-iquote',str(ref/'native/ios26/board/include'),
                        '-iquote',str(ref/'native/ios26-ft313'),str(HERE/'test_goodix26.cpp'),
                        '-o',str(target)],check=True)
        subprocess.run([str(target)],check=True)


if __name__=='__main__':main()
