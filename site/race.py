"""Run from a terminal with FMB 0.8.0 and the five toolchains on PATH."""

from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns
import subprocess, shutil, json, statistics

javac = (
    ["javac"]
    if shutil.which("javac")
    else ["java", "-m", "jdk.compiler/com.sun.tools.javac.Main"]
)


def run(commands):
    start = perf_counter_ns()
    for cmd in commands:
        out = subprocess.run(cmd, stdout=subprocess.PIPE, check=True, timeout=30).stdout
    assert out == expected, (cmd, out, expected)
    return round((perf_counter_ns() - start) / 1e6, 3)


results = {}
for n in [10000, 900000]:
    value = 17
    for i in range(n):
        value = (value * 31 + i) % 100003
    expected = f"{value}\n".encode()
    loop = (
        f"int value=17;\n for(int i=0;i<{n};i++){{\n value=(value*31+i)%100003;\n }}\n"
    )
    c = (
        "#include <stdio.h>\nint main(void){\n"
        + loop
        + ' printf("%d\\n",value);\n return 0;\n}\n'
    )
    cases = [
        ("c", c, ["gcc"]),
        (
            "py",
            f"value=17\nfor i in range({n}):\n    value=(value*31+i)%100003\nprint(value)\n",
            ["python3"],
        ),
        (
            "rs",
            f'fn main(){{let mut value=17; for i in 0..{n} {{value=(value*31+i)%100003;}} println!("{{}}",value);}}',
            ["rustc", "--edition=2021"],
        ),
        (
            "java",
            "public class Race {public static void main(String[] args){\n"
            + loop
            + "System.out.println(value);}}",
            javac + ["-proc:none", "-encoding", "UTF-8"],
        ),
        ("cpp", c, ["g++", "-std=c++17", "-Wall", "-Wextra", "-Wpedantic"]),
    ]
    results[n] = {}
    for ext, code, driver in cases:
        pairs = []
        for r in range(11):
            with TemporaryDirectory() as folder:
                src = Path(folder) / ("Race." + ext)
                src.write_text(code)
                exe = Path(folder) / "program"
                direct = (
                    [[driver[0], src]]
                    if ext == "py"
                    else [driver + ["-d", folder, src], ["java", "-cp", folder, "Race"]]
                    if ext == "java"
                    else [driver + [src, "-o", exe], [exe]]
                )
                fmb = [["fmb" + {"py": "p", "rs": "r", "java": "j"}.get(ext, ext), src]]
                pair = [None, None]
                for index in [0, 1] if r % 2 else [1, 0]:
                    pair[index] = run([fmb, direct][index])
                if r:
                    pairs.append(pair)
        results[n][ext] = pairs
        print(n, ext, list(map(statistics.median, zip(*pairs))), flush=True)
        Path("results.json").write_text(json.dumps(results, indent=2))
