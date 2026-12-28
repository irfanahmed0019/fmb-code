"""Run in a fresh directory with FMB 0.9.0 and GCC on PATH."""
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory
from time import perf_counter_ns
import json

c = """#include <stdio.h>
int main(void){
 int value=17;
 for(int i=0;i<900000;i++){
 value=(value*31+i)%100003;
 }
 printf("%d\\n",value);
 return 0;
}
"""
times = dict(normal=[],direct=[],direct_run=[])
for trial in range(7):
    with TemporaryDirectory() as folder:
        src=Path(folder)/"Race.c"
        src.write_text(c)
        exe=Path(folder)/"race"
        tests=dict(normal=[["fmbc",src]],direct=[["gcc",src,"-o",exe],[exe]])
        for name in list(tests)[::-1 if trial%2 else 1]+["direct_run"]:
            start=perf_counter_ns()
            for cmd in tests.get(name,[[exe]]):
                result=run(cmd,capture_output=True,check=True,timeout=30)
            elapsed=perf_counter_ns()-start
            if result.stdout!=b"54283\n":
                raise RuntimeError(result.stdout)
            times[name].append(round(elapsed/1e6,3))
print(times)
Path("c-results.json").write_text(json.dumps(times,indent=2))
