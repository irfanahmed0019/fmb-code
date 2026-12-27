# FMB Studio 0.4 independent acceptance checklist

Record build ZIP SHA-256, backend/engine version and OS, browser/version, viewport and installed toolchains. Do not mark unavailable toolchains, Windows, API billing, or actual ChatGPT account access as tested. Desktop screenshots requested at **1366×620** and **1280×800**, plus mobile drawer at 390×844.

## Automated acceptance (run the included independent_browser.py against an extracted ZIP)

| Control / surface | Expected observed result |
|---|---|
| Start launcher / Linux entry | Exact printed 127.0.0.1 URL opens; scripts/styles/icon load; current engine version truthful. |
| Viewport 1366×620, 1280×800 | No page-level clipping or horizontal scrolling; file explorer, editor, output, status and Run/Check/ChatGPT remain reachable. Save screenshots; inspect reference fidelity manually. |
| Explorer, file tabs | Open two local files, both listed; switch tabs and verify independent code; edit one, switch away/back and verify change persists; close a tab safely (dirty tab requires confirmation). |
| New and Open | New creates a distinct editable file; opening another file doesn't silently replace unsaved work. Unsupported extension, oversize file and duplicate policy handled safely. |
| Save / Ctrl+S | Downloads the active file with exact filename and text (not a promise to overwrite local disk). |
| File/Edit/View/Build/Help menus | Each visible item dispatches same work as its direct control; select all, undo/redo, find, panel switching, toolchains and About actually work. |
| Filename + language selector + GCC | Extension follows selected file/language; reserved names rejected; GCC C-only and mutually exclusive with Safe mode. |
| Check / Run / Ctrl+Enter | Real C program checks/executes, output and status agree. Invalid code fails and shows error status; repeated run clears stale diagnostics. |
| Problems / safe Apply fix | Known native C typo `totla` → `total` produces actual FMB diagnostic with location, explanation and suggestion. Explicit Apply changes **only** the exact real source span, then Run prints expected result. Editing before Apply must invalidate stale fix. Unknown/ambiguous diagnostic must not offer an unsafe edit. |
| Output / Input / Tokens / Clear | Correct pane shows result, input reaches Python/GCC C checks, token inspection stays native even with GCC selected; Clear clears output without deleting source. |
| All five languages | Run/check native C, Python, C++, Java and Rust when installed; verify actual output. For missing adapters validate actionable toolchain message, not a fabricated success. |
| Stop | Start a 30s Python sleep, Stop becomes enabled, click it, command ends and UI returns to ready state; measure stop delay. WSL may need documented cooldown (not independently verified by Linux). |
| Doctor / settings | Real installed/missing tools displayed with readable status; WSL distro configurable; wrong distro handled without arbitrary shell execution. |
| Assistant browser path | Preview opens with current file and last diagnostics, no request sent automatically; edit prompt, copy, and open ChatGPT HTTPS URL in browser. Paste manually in normal signed-in session. No cookies, token extraction, hidden automation or claimed in-editor ChatGPT subscription sign-in. |
| Assistant OpenAI API path | User enters own masked API key + permitted model, explicitly submits exact preview. Mock HTTPS provider through actual local backend (no external paid request), verify answer, loading and error states, no key included in model input/output or persisted in local/session storage; Forget key invalidates it. |
| Error recovery | Invalid API key/model and provider quota/timeout return useful non-secret errors; API dialog can close/reopen; failed compiler status visibly differs from Passed. |
| Offline local runner | No dependency on any external JS/CSS or ChatGPT for local file operations. |
| Mobile drawer | Access explorer/settings and code/output at 390×844; no document overflow or trapped controls. |

## Manual checks beyond local automation

- On Windows launch the provided .cmd with installed Python/WSL Debian and compatible x86-64 FMB. Capture toolchain doctor and successful run; repeat Stop and verify WSL cleanup/cooldown. Linux execution is not evidence of this.
- If a user voluntarily provides a real API key **in the running app**, explicit submit can verify their paid model entitlement. Do not paste the key in Slack, commit it, copy it into screenshots, or use it for any other request.
- Browser mode can be verified with the user's existing ChatGPT sign-in by clicking the link and manually pasting the reviewed prompt. Sign-in is not an API token and does not connect a subscription to an in-editor API session.
- Inspect the two requested screenshot sizes for alignment, open-file tabs, diagnostic visibility, scroll areas and contrast. Interactive controls must have visible, accessible names.
- Record PASS/FAIL/SKIP per test, with reproduction, observed output and screenshots; do not call a mocked provider or missing toolchain a live pass.

### Subscription connection (if enabled in this build)

Official connected-app sign-in uses its own supported account-registration flow, not browser cookies. The browser harness mocks all local `/api/chatgpt/*` routes and exercises Connect, connecting → connected status polling, registration selection/model list, Refresh, explicit Send with exact preview, answer and Disconnect. Backend tests should separately cover actual local HTTP, mocked OAuth/provider responses, PKCE/state, token handling and errors. No live sign-in, real account email, token, or subscription request is tested by the fixture. Live authentication/eligibility requires an actual supported account and legitimate provider flow.

## Studio 0.4.1 theme regression

- Appearance: Settings → Theme switches between Professional (default mint) and Neon / Game (cyan-purple). Only `fmb-studio-theme` with an allowed value is written to local storage; no source, account details, API key or prompt survives reload. A malformed saved value falls back to Professional; an injected invalid selector value is normalized.
- Both themes run a real native C check with a typo, correctly expose and apply the safe fix, and print `Total: 20`. Neither theme changes engine behavior. Four run screenshots (both themes at 1366×620 and 1280×800) plus two diagnostic screenshots must be inspected visually.
- At each desktop size check document overflow, editor/output geometry, footer, rail and titled Ask ChatGPT sidebar CTA. Browser hit test and scrollport bounds catch a clipped assistant button even if Playwright reports it visible. Explorer helper text must stay within its own section and must not overlap active filename label.
- Targeted **computed-color contrast** checks (4.5:1 minimum) cover primary Run/Check, visible assistant button, active file row, muted filename label and helper note, keyword syntax, Passed/Error statuses and Apply fix. Alpha and computed gradient stop colors are conservatively composited against ancestor background. This is not a complete accessibility audit.

- Assistant now has visible ChatGPT Plan and API Key tabs at both requested desktop sizes; switching hides the other pane but keeps the common preview. A mocked provider 401 via actual local HTTP (mapped to 502), mocked JSON 503 and mocked HTML/non-JSON 502 must display explanatory error text, never echo the API key/raw HTML, re-enable Send, and keep the message inside the dialog scrollport. No live paid request or actual login is made.
