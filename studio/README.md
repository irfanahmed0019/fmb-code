# FMB Studio for Windows — preview 0.5.0

A local browser-based editor for the **actual FMB v0.9.0 compiler**, with one-click Run, Check, syntax highlighting, source files, program input, diagnostics, safe/GCC modes and two opt-in ChatGPT/OpenAI assistant workflows.

## Windows 10/11 x86-64

1. Install [Python 3.10+ for Windows](https://www.python.org/downloads/windows/).
2. In Administrator PowerShell, run `wsl --install -d Debian`, reboot if asked, and launch Debian to finish its first-time user setup.
3. In Debian, install the tools you need:

   ```bash
   sudo apt update
   sudo apt install build-essential binutils python3 default-jdk-headless rustc cargo
   ```

   Use Debian 13 / x86-64 because the bundled FMB binary targets Linux x86-64 (glibc 2.39+). If using another WSL distro, select its exact name in the editor and verify its toolchains first.
4. Extract this entire ZIP to a normal writable folder, double-click **Start-FMB-Studio.cmd**, and leave the terminal window running. The editor opens in your browser.
5. Click **Check toolchains** (the Linux tools inside WSL), then **Run** to try the C example. Close the terminal to stop Studio.

[Official Microsoft WSL installation guide](https://learn.microsoft.com/windows/wsl/install).

## Linux x86-64

Run `python3 studio.py` from this folder. The bundled FMB binary runs directly on compatible Linux, no WSL needed.

## Engine compatibility and alternate builds

If you see GLIBC_2.39 (or another GLIBC version) not found, the bundled Linux binary is incompatible with your distro. Windows must run it in compatible x86-64 WSL; replacing it with a Windows executable will not work. Prefer Debian 13. Alternatively obtain the official FMB v0.9.0 source ZIP, extract it inside the target Linux/WSL distro, and run `cargo build --release --offline` from the source directory. Copy its `target/release/fmb` to a trusted writable location (on Windows, a path such as `/mnt/c/Users/yourname/fmb-custom/fmb`). Then launch Studio using that host path:

- Windows Command Prompt: `py -3 studio.py --engine "C:\Users\yourname\fmb-custom\fmb"`
- Linux: `python3 studio.py --engine /home/yourname/fmb-custom/fmb`

The supplied binary must be a compatible Linux x86-64 FMB engine built on the target distro. Studio does not download or run an alternate engine automatically. On Linux ensure it has executable permission with `chmod +x /path/to/fmb`.

Check toolchains reports optional tools separately from core native C tools (assembler/linker). Install only what your selected language requires. If Rust is unavailable, install Rust and verify `rustc --version` inside the chosen distro. GCC-mode nonzero exit may be a crash or an explicit exit; FMB v0.9.0 can collapse a signal into exit 1, so Studio cannot infer the exact signal.

## What works

Preview 0.5.0 includes a dark IDE workbench with a file explorer, multiple independent editor tabs, search, compact command bar, syntax highlighting, line numbers, and docked Problems, Output, Input and Tokens panels. Run, Check and toolchain checks reveal the console without the open mobile settings drawer covering it.

- Run, Check, Tokens, Stop, toolchain checks, optional standard input.
- New/Open/Save, independent in-memory file tabs, and file search. Save downloads the current source to your normal downloads location. Unsaved tabs are not a persistent project and are lost if the browser is closed.
- Real native C Check diagnostics can offer an Apply fix for an exact, current identifier typo suggestion. Review and confirm the change, then Check again. Other diagnostic text stays advisory.
- Code is compiled from a temporary single-file snapshot, with no overwrite of saved source. It is not a multi-file project IDE.
- Ask ChatGPT supports official browser OAuth sign-in for eligible ChatGPT plan usage, an in-editor OpenAI API-key request, and a manual browser handoff fallback. All require explicit user action; no automatic prompts or uploads.
- Linux compiler output is *not* a native Windows PE executable. Windows runs the Linux-native backend in WSL. Windows host GUI is the local browser editor, not a signed Windows installer.

## Appearance

Open Settings → Theme to choose **Professional** (dark mint) or **Neon / Game** (cyan and violet). Only the chosen theme is stored in browser local storage. The editor and compiler actions are identical in both themes.

## Two connection methods for context-aware AI assistance

### 1. Continue with ChatGPT (browser sign-in, eligible plan usage)

From the extracted Studio folder install optional identity-verification support in the **host Python** environment (Windows, not WSL):

```powershell
py -3 -m pip install -r requirements-chatgpt.txt
```

On Linux use `python3 -m pip install -r requirements-chatgpt.txt` in your Python environment. If your distribution manages Python packages, use a virtual environment. The offline editor and API-key mode do not need these dependencies.

Start Studio, choose Ask ChatGPT and choose the ChatGPT Plan tab. Choose a saved registration or add an account, then click **Continue with ChatGPT**. Your normal system browser opens OpenAI's official sign-in and consent page. Sign in and explicitly approve using your ChatGPT plan. The browser returns to a local callback and you can return to Studio; choose a model from your account's live model list, review/edit the prompt, and explicitly send to get a text response in Studio.

This is the official open-source local-app sign-in preview; eligible accounts/workspaces, supported models, plan limits and availability are controlled by OpenAI. It does not read your ChatGPT conversations, browser cookies or password. [Manage app access and usage in ChatGPT settings](https://chatgpt.com/#settings/Usage). If plan authorization fails, sign in again, use your own API key, or choose the manual **Open ChatGPT** browser fallback. That fallback copies a reviewed prompt for you to paste manually; it is not an in-editor connection.

The Studio process retains OAuth access and refresh credentials **only in memory**. Closing Studio clears credentials locally and requires sign-in again next launch. It does not revoke the remote authorization on process exit; use explicit Disconnect / sign out to attempt revocation, or disconnect the app in ChatGPT settings. Saved registration metadata (a random host ID, issued client ID, account subject and email; no OAuth credentials) persists in the host's FMB Studio configuration directory so a saved account can reuse its existing client. On shared devices use an individual OS account. The local callback uses a fresh state, nonce and PKCE challenge, checks the ID-token signature and claims against OpenAI's JWKS, checks the granted plan scopes, and never sends tokens to the editor.

The plan request uses `https://api.openai.com/v1/responses` with `store:false`, `stream:true`, and requires a completed stream before presenting its text. The account model list is retrieved from the official Models API. No automatic inference runs when connecting or changing settings. Review source for sensitive data before sending it. OpenAI's applicable data controls and terms still apply.

[Official local open-source integration](https://developers.openai.com/siwc/token-sharing-open-source) · [Plan API preview limitations](https://developers.openai.com/siwc/token-sharing-open-source/preview-limitations) · [Accounts and sessions](https://developers.openai.com/siwc/token-sharing-open-source/profiles-and-sessions)

### 2. OpenAI API (bring your own key)

Create a key in your [OpenAI API project](https://platform.openai.com/api-keys), choose the API Key tab and enter it in the masked key field, choose an available model ID, review the prompt, then explicitly send. The answer appears inside Studio. API-key billing is separate from ChatGPT plan usage; see [API billing and limits](https://help.openai.com/en/articles/9039756-managing-billing-for-chatgpt-and-the-api-platform).

The API key stays in memory only for the current request/server processing; Studio does not write it to disk, log it or forward it to a third-party service. The browser key input is never persisted. Studio sends the reviewed prompt directly to `https://api.openai.com/v1/responses` via certificate-verified TLS with `store:false`, not a configurable proxy. The default limit is 1,600 output tokens, prompt limit 240 KB, response cap 512 KB and 30-second socket timeout. [Responses API reference](https://developers.openai.com/api/reference/resources/responses/methods/create).

## Safety & limits

Local server binds to 127.0.0.1 on a random port, and validates the per-session token, HTTP host and origin for program execution. Run only trusted source: this is not a sandbox. Commands run with your user's privileges. Stop terminates the local process; on Windows, a remote WSL process may continue until the inner bounded timeout. After Stop or a host timeout on Windows, Studio refuses new runs for up to 45 seconds to let the remote process end. This is best effort, not a sandbox or guarantee for detached children. Program stdin is supplied before execution; native FMB C does not support scanf/stdin (select GCC compatibility for standard C input). Interactive terminal input and multiple files are not supported. Output is capped at 96 KB; command time is bounded. A source snapshot is temporary, so relative project resources are not assumed to be present.

See [engine/FMB-README.md](engine/FMB-README.md) and [engine/C-GUIDE.md](engine/C-GUIDE.md) for the compiler's real language features and limitations.

This preview is not a native Windows compiler port. Windows/WSL runtime and browser operation need verification on an actual Windows machine.

## Verification in preview 0.4.1 (baseline)

- **71 automated Python tests passed on Linux:** 39 Studio/engine regressions, 8 mocked API-key/provider tests, and 24 official sign-in protocol tests using synthetic tokens, actual loopback callbacks and mocked OpenAI endpoints. The bundled FMB engine is 0.9.0, x86-64 Linux, glibc 2.39+. Rust compilation was not available on our local test host.
- Three Node mock-DOM suites and independent static control/asset validation passed. Real engine Check returned the typo suggestion, and Check passed after that exact correction.
- A real Playwright Chromium test harness covers buttons, browser handoff, both mocked AI connection flows, five language adapters, diagnostics and screenshots. Chromium did not launch on the local authoring host; the verified build is tested by the isolated GitHub Actions job. Live account sign-in, live inference (including API-key billing), and actual Windows/WSL operation are not yet verified.

Run checks from the extracted folder:

```bash
python -m pip install -r requirements-chatgpt.txt
python -m unittest -v test_studio test_ai_api test_siwc
node test_ui.js
node test_workbench.js
node test_theme.js
python static_frontend_check.py web
```

For real browser QA, use Python Playwright and its supported Chromium build:

```bash
python -m pip install playwright
python -m playwright install chromium
python independent_browser.py --screenshots qa-screenshots
```

The browser QA deliberately mocks AI endpoints and never submits live credentials or paid requests. See QA-MATRIX.md and the included test logs for scope and remaining gaps. The bundled 0.9.0 engine contains the targeted runtime-signal and missing-tool diagnostic source patch tested separately by CI. The original compiler version remains 0.9.0. MIT license: [LICENSE](LICENSE).

## 0.4.2 follow-up

- On short desktop displays, the assistant uses a responsive two-column layout with a separately scrolling body and a visible header. On narrow screens, all controls remain reachable through scrolling.
- Check toolchains and Ask ChatGPT are pinned separately from the scrollable explorer.
- The Studio runner retains the FMB engine's specific confirmed signal diagnostic instead of adding a contradictory generic warning. An explicit nonzero program exit is not evidence of a signal.
- The CLI source in the repository now includes the diagnostic fixes for the bundled 0.9.0 engine. Rebuild from this source to reproduce them.
- Linux CI tests the build and real Chromium with mocked AI endpoints. Windows/WSL and live ChatGPT OAuth are still unverified.

## 0.4.3 follow-up

The exact compiler diagnostic source patches are included alongside Studio. A loader incompatibility is reported only for a recognized startup diagnostic from a failing launch; nonfatal linker warnings are preserved in output without overriding successful, failed, or signaled program status.


## 0.4.4 follow-up

Recognizes strong GLIBC version failures even when the loader exits 1, while the exact 'weak version ... not found' warning remains nonfatal and never overrides the runtime status.


## 0.5.0 folder workspaces

- **Open Folder** in a supported Chromium browser (Chrome/Edge on a secure loopback origin) selects a real local folder through the browser's permission picker. Only the folder you choose is accessible. Nested file/folder paths are shown in an expandable Explorer; files are read only when opened. Create blank files and folders, add multiple files, and save edited text directly to the selected folder. Native file rename may require copy/verify/remove; native directory renaming is unavailable when the browser cannot safely move it. Deletion requires confirmation and does not silently overwrite a different file.
- A **New blank workspace** starts an in-memory scratch project. **Import Folder** is the fallback for browsers without native directory access: its hierarchy is imported as an in-memory copy, not linked to the original filesystem. Use downloads to save copies; imported or scratch data will not survive reload. The UI labels the current mode.
- In native mode only the browser-granted directory handle is saved in IndexedDB, never raw source, prompt text or API keys. Refreshing the same running Studio origin restores the directory if permission remains granted; otherwise use Reconnect and explicitly authorize it again. Changing the loopback port changes the origin and requires choosing the folder again. Unsaved edits are held in memory, so save before reload/close. The browser can deny restricted folders or revoke access.
- The folder tree is intentionally bounded to 20,000 entries and 64 levels; any inaccessible or omitted path is reported rather than silently dropped. Text editing is limited to 2 MiB per file. Native Run/Check/Tokens still submit only the active supported source file (maximum 200 KB) and its basename to the local FMB backend. Relative imports/linking across several source files are not yet implemented. Binary files are listed but are not edited as text.
- Keep your files backed up. A real OS folder picker and Windows/WSL are not yet tested; Chromium integration tests use real origin-private filesystem handles returned through a fixture picker, not a user-visible OS folder. Live ChatGPT sign-in remains unverified.
