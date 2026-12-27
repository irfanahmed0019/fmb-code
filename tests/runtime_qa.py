"""Regression checks for the FMB 0.9.0 diagnostic patch.

Default: run the changed adapter directly, no Rust rebuild.
For complete CLI/fast-path and native tool errors:
    cargo build --release --offline --bin fmb
    python3 tests/runtime_qa.py --binary target/release/fmb
"""
import argparse
import os
from pathlib import Path
import resource
import shutil
import signal
import subprocess
import sys
import tempfile

parser=argparse.ArgumentParser()
parser.add_argument("--binary",type=Path)
args=parser.parse_args()
binary=args.binary.resolve() if args.binary else None
if binary and not binary.is_file():
    parser.error("--binary must be the newly rebuilt fmb binary")
adapter=Path(__file__).resolve().parents[1]/"src/runner.py"
resource.setrlimit(resource.RLIMIT_CORE,(0,0))

def run(path, tool, flags=(),env=None):
    if binary:
        command=[str(binary),*flags,str(path)]
    else:
        command=[sys.executable,"-I","-S","-B",str(adapter),tool,"run",str(path),*flags]
    return subprocess.run(command,capture_output=True,text=True,env=env or dict(os.environ,NO_COLOR="1"),timeout=30)

def check(result,code,needle=None,absent=None):
    assert result.returncode==code,(result.returncode,result.stderr)
    if needle: assert needle in result.stderr,result.stderr
    if absent: assert absent not in result.stderr,result.stderr

with tempfile.TemporaryDirectory(prefix="fmb runtime QA ") as tmp:
    root=Path(tmp)
    cases=[
        ("crash.cpp","fmbcpp",'#include <csignal>\nint main(){std::raise(SIGSEGV);}',128+signal.SIGSEGV,"SIGSEGV"),
        ("throw.cpp","fmbcpp","int main(){throw 7;}",128+signal.SIGABRT,"SIGABRT"),
        ("normal.cpp","fmbcpp","int main(){return 139;}",139,None),
        ("normal23.cpp","fmbcpp","int main(){return 23;}",23,None),
        ("crash.py","fmbp","import os, signal\nos.kill(os.getpid(), signal.SIGSEGV)\n",128+signal.SIGSEGV,"SIGSEGV"),
        ("normal.py","fmbp","raise SystemExit(139)\n",139,None),
    ]
    for filename,tool,source,code,needle in cases:
        path=root/filename;path.write_text(source)
        result=run(path,tool,("--timeout=8",) if not binary else ("--timeout","8"))
        check(result,code,needle,"Program terminated by signal" if needle is None else None)
        if binary:
            check(run(path,tool,("--fast",)),code,needle,"Program terminated by signal" if needle is None else None)
            check(run(path,tool,("--fast",)),code,needle,"Program terminated by signal" if needle is None else None)
        print(f"PASS: {filename} code {code} signal diagnostic {needle or 'not emitted'}",flush=True)
    # Direct invocation of the runtime reporter used by --fast; actual Rust
    # invocation is checked by --binary after rebuilding.
    path=root/"crash.cpp"
    command=[sys.executable,"-I","-S","-B",str(adapter),"fmbcpp","runtime",str(path),"--status=139"]
    check(subprocess.run(command+["--signal=11"],input="",capture_output=True,text=True,timeout=10),139,"SIGSEGV")
    check(subprocess.run(command,input="",capture_output=True,text=True,timeout=10),139,absent="Program terminated by signal")
    print("PASS: fast runtime reporter distinguishes signal from explicit exit")
    # Ensure a recognized Python error still has the original, more useful hint.
    path=root/"error.py";path.write_text("print(1/0)\n")
    check(run(path,"fmbp",("--timeout=8",) if not binary else ("--timeout","8")),1,"Division by zero")
    print("PASS: existing runtime diagnostic retained")
    if binary:
        # Native FMB uses GNU as/ld directly on Debian x86-64. Isolate PATH
        # via a local empty folder; don't rename or uninstall system tools.
        startup=Path("/usr/lib/x86_64-linux-gnu/Scrt1.o")
        if startup.is_file() and Path("/lib64/ld-linux-x86-64.so.2").is_file():
            path=root/"native.c";path.write_text("int main(){return 0;}")
            tools=root/"tools";tools.mkdir()
            env=dict(os.environ,PATH=str(tools),NO_COLOR="1")
            result=run(path,"fmbc",env=env)
            check(result,1,"Cannot start 'as'","Check the output path")
            assert "binutils" in result.stderr
            asm=shutil.which("as")
            assert asm,"Install binutils on the CI host"
            (tools/"as").symlink_to(asm)
            result=run(path,"fmbc",env=env)
            check(result,1,"Cannot start 'ld'","Check the output path")
            assert "binutils" in result.stderr
            print("PASS: isolated PATH identifies missing assembler and missing linker separately")
        else:
            print("SKIP: direct GNU as/ld regression requires Debian-style startup files")
    else:
        print("NOTE: Rust launcher/fast path and missing as/ld tests require --binary; not run")
