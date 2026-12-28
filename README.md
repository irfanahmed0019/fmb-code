# FixMyBug · FMB 0.9.0 with Studio 0.5.0

**A Rust-powered teaching compiler that turns confusing errors into clear next steps, with a local editor.**

FMB answers three questions for a beginner: **What went wrong? Why did it happen? How can I fix it?** The native C backend emits x86-64 assembly and explains its own diagnostics; one command-line workflow also runs single-file Python, Rust, Java and C++ through their normal toolchains. Studio is a local browser editor that drives the same engine.

This repository holds the 0.9.0 compiler source and the Studio 0.5.0 editor. The original development history is at [irfanahmed0019/fix-my-bug](https://github.com/irfanahmed0019/fix-my-bug).

## Quick start: the command line

Needs Rust and Cargo (1.75 or newer, edition 2021, no external crates), `build-essential`/`binutils` for `as` and `ld`, Python 3.10+ for the Python adapter and the lab, and a JDK for the Java adapter.

```sh
cargo build --release --offline
cargo test --release --offline
./target/release/fmb examples/demo.c          # native C, prints 6! = 720
./target/release/fmb examples/demo.py         # picks the language from the extension
```

The five launchers are `Fmbc`, `Fmbp`, `Fmbr`, `Fmbj` and `Fmbcpp`, with lowercase aliases. `fmb` chooses from the file extension.

### Faster repeat runs

`--fast` reuses a successful analysis or build and still starts the program every time. It applies to Python, Rust, Java and C++.

```sh
./target/release/fmb --fast examples/demo.py
./target/release/fmb --fast examples/demo.rs
```

Set `FMB_CACHE_TRACE=1` to see a hit or a miss. Entries live under `/tmp/fmb-<uid>-0.9.0`, are private, and are pruned to 32 builds. Omit `--fast` for `--safe`, `--check`, `--time`, `--timeout`, `--loop-limit`, saved outputs or native C.

### Corrected code in diagnostics

A recognised typo prints a `Suggestion :` line and then a `Try :` line with the corrected source line, in all five languages:

```text
  Suggestion : Did you mean 'total'?
  Try        : printf("%d",total);
```

FMB never edits your source. Studio offers an explicit Apply fix for an exact, current native C identifier typo.

## Quick start: Studio

Studio is a local-only editor: it binds `127.0.0.1` on a random port, checks a per-session token, HTTP host and origin, and runs the same FMB engine you built.

```sh
cd studio
python3 studio.py --engine ../target/release/fmb
```

Open the printed `http://127.0.0.1:<port>/` URL. On Windows the Studio README explains the WSL setup and the bundled launcher; the bundled `studio/engine/fmb` is a Linux x86-64 build that needs glibc 2.39 or later, so on an older glibc point `--engine` at a binary you built locally.

What Studio 0.5.0 provides:

- Local folder workspace (supported Chromium browsers): expandable nested explorer, create files/folders, multi-file import, path-aware tabs and native save. The Open Folder permission is user-selected; fallback import is a session-only copy. Run still builds only the active source file.

- File explorer, independent in-memory editor tabs, search, syntax highlighting and line numbers.
- Run, Check, Stop, Check toolchains, Safe mode and GCC compatibility for C.
- Problems, Output, Program input and Tokens panels, plus Clear.
- Apply fix for an exact native C typo, with a preview before it changes anything.
- Two optional assistant paths, both user-initiated: Continue with ChatGPT (browser sign-in through the official OpenAI flow, needs `pip install -r studio/requirements-chatgpt.txt`), or your own OpenAI API key, which stays in memory and can be forgotten on demand. Nothing is sent until you press send.

Read `studio/README.md` for the Windows steps, the security model and the known limits.

## Tests

```sh
cargo test --release --offline                    # 28 tests across 6 integration targets
python3 tests/fast.py ./target/release/fmb        # cache, edits, diagnostics, stdin, exit status
python3 bench_fast.py --binary ./target/release/fmb --repeat 7
python3 lab/test.py --verify-pack                 # 30/30 planted-bug checks
cd studio && python3 test_studio.py && node test_ui.js && node test_workbench.js
```

`rustc` must be on `PATH` for the Rust parts of `tests/fast.py`.

## Measurements

`BENCHMARK.md` and `timings.json` hold the 0.9.0 five-language measurements: seven trials of a 900,000-iteration loop per language, raw samples included. Reusing a build is the gain, not compiling faster: a repeated `--fast` run costs about the same as launching the program alone. Expect different absolute numbers on other hardware.

## Layout

```
src/          compiler, diagnostics, safety, memory, logic, language adapters, fast cache
launchers/    the ten launcher entry points
tests/        cargo integration suites and fast.py
examples/     demo and teaching programs, including deliberate errors
lab/          planted-bug exercises, grader and timer
studio/       Studio 0.5.0: Python server, web assets, tests, bundled engine
BENCHMARK.md  how the 0.9.0 numbers were measured
```

## License

MIT. See [LICENSE](LICENSE).
