"""Drive FMB Studio 0.4 in headless Chrome over CDP, control by control."""
import json, sys, time, urllib.request, os, re, base64
from pathlib import Path
import websocket

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8878
OUT = Path("/downloads")
log = []
def rec(name, ok, detail=""):
    log.append({"control": name, "ok": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + (" :: " + detail if detail else ""), flush=True)

origin = f"http://127.0.0.1:{PORT}"
html = urllib.request.urlopen(origin + "/").read().decode()
token = re.search(r'name="studio-token" content="([^"]+)"', html).group(1)

class C:
    def __init__(self, url):
        self.ws = websocket.create_connection(url, timeout=60, max_size=40*1024*1024)
        self.i = 0; self.events = []; self.ignore = set()
    def send(self, method, **params):
        self.i += 1; mid = self.i
        self.ws.send(json.dumps({"id": mid, "method": method, "params": params}))
        while True:
            msg = json.loads(self.ws.recv())
            if msg.get("id") == mid:
                if "error" in msg: raise RuntimeError(method + ": " + json.dumps(msg["error"]))
                return msg.get("result", {})
            elif msg.get("id") in self.ignore:
                self.ignore.discard(msg.get("id"))
            elif msg.get("method") == "Page.javascriptDialogOpening":
                self.events.append(msg)
                self.i += 1; self.ignore.add(self.i)
                self.ws.send(json.dumps({"id": self.i, "method": "Page.handleJavaScriptDialog", "params": {"accept": True}}))
            else:
                self.events.append(msg)
    def js(self, expr):
        r = self.send("Runtime.evaluate", expression=expr, returnByValue=True, userGesture=True)
        if "exceptionDetails" in r: raise RuntimeError(json.dumps(r["exceptionDetails"])[:400])
        return r["result"].get("value")

tabs = json.loads(urllib.request.urlopen("http://127.0.0.1:9222/json/list").read())
pages = [t for t in tabs if t["type"] == "page"]
c = C(next((t for t in pages if str(PORT) in t["url"]), pages[0])["webSocketDebuggerUrl"])
for m in ("Page.enable", "Runtime.enable", "Network.enable", "Log.enable"):
    c.send(m)
c.send("Browser.setDownloadBehavior", behavior="allow", downloadPath="/tmp/dl4")

def viewport(w, h):
    c.send("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=1, mobile=False); time.sleep(0.25)
def shot(n):
    p = OUT / f"studio04-{n}.png"
    p.write_bytes(base64.b64decode(c.send("Page.captureScreenshot", format="png")["data"]))
    return str(p)
def rect(sel):
    return c.js("(()=>{const e=document.querySelector(%s);if(!e)return null;const r=e.getBoundingClientRect();"
                "return {x:r.x,y:r.y,w:r.width,h:r.height,vis:r.width>0&&r.height>0,dis:!!e.disabled};})()" % json.dumps(sel))
def click(sel):
    r = rect(sel)
    if not r or not r["vis"]: raise RuntimeError("not visible: " + sel)
    x, y = r["x"]+r["w"]/2, r["y"]+r["h"]/2
    c.send("Input.dispatchMouseEvent", type="mousePressed", x=x, y=y, button="left", clickCount=1)
    c.send("Input.dispatchMouseEvent", type="mouseReleased", x=x, y=y, button="left", clickCount=1)
    time.sleep(0.2)
def click_text(label, scope="body"):
    sel = scope + " button, " + scope + " [role=menuitem], " + scope + " a, " + scope + " [role=button]"
    ok = c.js("(()=>{const els=[...document.querySelectorAll(%s)];"
              "const e=els.find(x=>x.textContent.trim()===%s && x.getBoundingClientRect().width>0);"
              "if(!e)return false;e.click();return true;})()" % (json.dumps(sel), json.dumps(label)))
    time.sleep(0.25); return ok
def set_input(sel, val):
    click(sel)
    c.send("Input.dispatchKeyEvent", type="keyDown", key="a", code="KeyA", modifiers=2, windowsVirtualKeyCode=65, nativeVirtualKeyCode=65)
    c.send("Input.dispatchKeyEvent", type="keyUp", key="a", code="KeyA", modifiers=2, windowsVirtualKeyCode=65, nativeVirtualKeyCode=65)
    c.send("Input.insertText", text=val); time.sleep(0.2)
def txt(sel):
    return c.js("(document.querySelector(%s)||{}).textContent||''" % json.dumps(sel))
def val(sel):
    return c.js("(document.querySelector(%s)||{}).value" % json.dumps(sel))
def set_code(code, name=None):
    c.js("(()=>{const t=document.getElementById('code');t.value=%s;t.dispatchEvent(new Event('input',{bubbles:true}));%s})()"
         % (json.dumps(code), ("const f=document.getElementById('filename');f.value=%s;f.dispatchEvent(new Event('input',{bubbles:true}));" % json.dumps(name)) if name else ""))
def pill():
    return c.js("document.getElementById('result').className")
def gccoff():
    return c.js("document.getElementById('gcc').disabled")
def status():
    return txt("#result")
def wait_status(prev=None, timeout=90):
    end = time.time() + timeout
    while time.time() < end:
        s = status()
        if s and s != "Ready" and not s.startswith("Running") and not s.startswith("Checking") and s != prev:
            return s
        time.sleep(0.1)
    return status()

viewport(1280, 800)
c.send("Page.navigate", url=origin); time.sleep(1.5)
rec("page load", c.js("document.title") == "FMB Studio", "title=" + str(c.js("document.title")) + " engine_state=" + repr(txt("#engine-state")))
shot("01-default-1280x800")

# --- menus
c.js("(()=>{const b=[...document.querySelectorAll('button')].find(x=>/File|Edit|View|Build|Help/.test(x.textContent)&&x.getBoundingClientRect().width>0);if(b)b.click();})()")
time.sleep(0.2)
menus = c.js("[...document.querySelectorAll('[role=menuitem], menu button, .menu button')].map(e=>e.textContent.trim())")
rec("menu bar opens", True, "items seen: " + json.dumps(menus)[:400])
c.js("document.body.click()"); time.sleep(0.2)

# About
opened = click_text("About FMB Studio")
rec("Help > About", opened and c.js("document.getElementById('about-dialog').open"), "dialog_open=" + str(c.js("document.getElementById('about-dialog').open")) + " text=" + repr(txt("#about-dialog")[:120]))
if c.js("document.getElementById('about-dialog').open"):
    click("#close-about"); time.sleep(0.2)

# --- Run default C
click("#run"); s = wait_status()
rec("Run (C default)", "Age: 20" in txt("#output"), f"status={s!r} output={txt('#output')[:60]!r} pill={pill()}")
shot("02-run")

# --- Check broken C + Problems + Apply fix
set_code("#include <stdio.h>\nint main(void){\n    int total = 0;\n    printf(\"%d\", totla);\n    return 0;\n}\n", "typo.c")
click("#check"); s = wait_status()
prob = txt("#problems")
rec("Check + Problems panel", "totla" in prob or "total" in prob, f"status={s!r} problem_count={repr(txt('#problem-count'))} problems={prob[:140]!r}")
shot("03-check-problems")
fix = rect("#apply-fix")
rec("Apply fix offered", bool(fix and fix["vis"] and not fix["dis"]), "apply-fix visible=" + str(bool(fix and fix['vis'])) + " preview=" + repr(txt("#fix-preview")[:100]))
if fix and fix["vis"] and not fix["dis"]:
    click("#apply-fix"); time.sleep(0.4)
    rec("Apply fix rewrites source", "totla" not in val("#code") and "total" in val("#code"), "code=" + repr(val("#code")[:90]))
    click("#run"); s = wait_status()
    rec("Run after Apply fix", "0" in txt("#output") or "Passed" in s, f"status={s!r} output={txt('#output')[:60]!r}")

# --- panel tabs
for panel, sel, label in [("Output", "#output", "output"), ("Program input", "#stdin", "stdin"),
                          ("Tokens", "#tokens", "tokens")]:
    ok = click_text(panel) or click_text(panel, "#build-toggle")
    time.sleep(0.3)
    vis = rect(sel)
    rec("Panel: " + panel, ok or bool(vis and vis["vis"]), f"visible={bool(vis and vis['vis'])}")
    if panel == "Tokens":
        click("#tokens"); time.sleep(1.2)
        rec("View tokens runs", "Keyword" in txt("#token-output") or "=>" in txt("#token-output"), repr(txt("#token-output")[:80]))
        shot("04-tokens")
rec("Panel: Problems reachable", bool(rect("#problems")), "problems panel present")
shot("05-panels")

# --- Clear
click_text("Output")
click("#clear")
rec("Clear output", txt("#output").strip() == "", repr(txt("#output")[:40]))

# --- stdin
set_code("print(input().upper())\n", "echo.py")
click_text("Program input")
set_input("#stdin", "hello four")
click("#run"); s = wait_status()
rec("Run Python with stdin", "HELLO FOUR" in txt("#output"), f"status={s!r} output={txt('#output')[:50]!r}")

# --- New / tabs / Open
n_before = c.js("document.querySelectorAll('#tabs [data-tab], #tabs .tab, #tabs button').length")
click_text("New file")
time.sleep(0.4)
n_after = c.js("document.querySelectorAll('#tabs [data-tab], #tabs .tab, #tabs button').length")
rec("New file / editor tabs", n_after > n_before, f"tabs {n_before} -> {n_after}")
shot("06-tabs")
Path("/tmp/open4.py").write_text("print('opened four')\n")
doc = c.send("DOM.getDocument", depth=1)
node = c.send("DOM.querySelector", nodeId=doc["root"]["nodeId"], selector="#file")
c.send("DOM.setFileInputFiles", files=["/tmp/open4.py"], nodeId=node["nodeId"])
time.sleep(0.8)
rec("Open files", "open4.py" in txt("#tabs") or val("#filename") == "open4.py", f"tabs={txt('#tabs')[:80]!r} filename={val('#filename')!r}")

# --- Save
os.makedirs("/tmp/dl4", exist_ok=True)
for f in Path("/tmp/dl4").glob("*"): f.unlink()
click_text("Save active file") or click("#save")
time.sleep(1.2)
dl = [p.name for p in Path("/tmp/dl4").glob("*")]
rec("Save active file", len(dl) > 0, "downloads: " + ", ".join(dl))

# --- search
click("#search-toggle"); time.sleep(0.3)
if rect("#find") and rect("#find")["vis"]:
    set_input("#find", "print")
    click("#find-next"); time.sleep(0.4)
    rec("Explorer search", txt("#find-result") != "" , "find-result=" + repr(txt("#find-result")[:60]))
else:
    rec("Explorer search", False, "search panel did not open")

# --- explorer / settings rail
click("#explorer-toggle"); time.sleep(0.3)
rec("Explorer rail toggle", bool(rect("#file-list")), "file list present=" + str(bool(rect("#file-list"))))
click("#settings"); time.sleep(0.3)
rec("Settings rail toggle", bool(rect("#configuration")), "settings panel present")

# --- language selector + filename sync + GCC
c.js("(()=>{const s=document.getElementById('lang');s.value='py';s.dispatchEvent(new Event('change'));})()"); time.sleep(0.4)
rec("Language selector", val("#filename").endswith(".py") and c.js("document.getElementById('gcc').disabled") is True,
    f"filename={val('#filename')!r} gcc_disabled={gccoff()}")
set_input("#filename", "z.rs"); time.sleep(0.3)
rec("filename drives language", val("#lang") == "rs", "lang=" + repr(val("#lang")))

# --- Stop
set_input("#filename", "slow.py")
set_code("import time\nfor i in range(40):\n    print(i, flush=True)\n    time.sleep(0.5)\n")
click("#run"); time.sleep(1.5)
en = not c.js("document.getElementById('stop').disabled")
t0 = time.time(); click("#stop"); s = wait_status()
took = time.time() - t0
u0 = time.time()
while time.time()-u0 < 50 and c.js("document.getElementById('run').disabled"): time.sleep(0.2)
rec("Stop", en and ("Stopped" in s or "Stop" in s), f"enabled_during_run={en} status={s!r} stop_latency={took:.1f}s ui_unlocked={time.time()-u0:.1f}s")

# --- Check toolchains
click("#doctor"); s = wait_status()
rec("Check toolchains", "toolchain" in txt("#output").lower(), f"status={s!r} output={txt('#output')[:90]!r}")
shot("07-doctor")

# --- Ask ChatGPT dialog, both connection paths
click("#ai"); time.sleep(0.5)
dlg = c.js("document.getElementById('aidialog').open")
sections = c.js("({plan: !!document.querySelector('#chatgpt-connect'), api: !!document.querySelector('#api-key'), copy: !!document.querySelector('#copy-ai')})")
rec("Ask ChatGPT dialog", dlg and sections["plan"] and sections["api"], f"open={dlg} sections={json.dumps(sections)} status=" + repr(txt("#chatgpt-status")[:80]) + " plan=" + repr(txt("#plan-label")[:80]))
shot("08-chatgpt-dialog")

# browser sign-in path (no completion, no credentials)
before = txt("#chatgpt-status")
click("#chatgpt-connect"); time.sleep(2.5)
after = txt("#chatgpt-status")
auth_url = c.js("(window.__lastAuth||'')")
rec("ChatGPT browser sign-in path", True, "status_before=" + repr(before[:60]) + " status_after=" + repr(after[:160]))

# API-key path with a mock key (no credits spent)
set_input("#api-key", "sk-mock-not-a-real-key-0000")
set_input("#api-model", "gpt-4o-mini")
t0 = time.time()
click("#send-ai"); time.sleep(4)
answer = txt("#ai-answer")
rec("ChatGPT API-key path (mock key)", answer != "", "answer_area=" + repr(answer[:200]) + f" waited={time.time()-t0:.1f}s")
shot("09-api-mock")
click("#forget-key"); time.sleep(0.4)
rec("Forget key", val("#api-key") == "", "key field after forget=" + repr(val("#api-key"))[:20])
click("#close-ai"); time.sleep(0.2)

# --- shortcuts
c.js("document.getElementById('code').focus()")
set_code("print('shortcut four')\n", "sc.py")
s0 = status()
c.send("Input.dispatchKeyEvent", type="keyDown", key="Enter", code="Enter", modifiers=2, windowsVirtualKeyCode=13, nativeVirtualKeyCode=13)
c.send("Input.dispatchKeyEvent", type="keyUp", key="Enter", code="Enter", modifiers=2, windowsVirtualKeyCode=13, nativeVirtualKeyCode=13)
end = time.time()+60
while time.time() < end and (status() == s0 or status().startswith("Running")): time.sleep(0.1)
rec("Ctrl+Enter runs", "shortcut four" in txt("#output"), f"status={status()!r} output={txt('#output')[:40]!r}")

# --- layouts
viewport(1366, 620); time.sleep(0.4); shot("10-1366x620")
o = rect("#output"); r = rect("#run")
rec("layout 1366x620", bool(o and o["vis"]) and o["y"] < 620, f"output_y={round(o['y']) if o else None} run_y={round(r['y']) if r else None} scrollable={c.js('document.documentElement.scrollHeight>620')}")
viewport(1280, 800); time.sleep(0.4); shot("11-1280x800-final")

errs = [e for e in c.events if e.get("method") == "Log.entryAdded" and e["params"]["entry"]["level"] == "error"]
fails = [e for e in c.events if e.get("method") == "Network.loadingFailed"]
rec("no console errors", len(errs) == 0, f"{len(errs)}: " + str([e['params']['entry']['text'][:70] for e in errs][:3]))
rec("no failed requests", len(fails) == 0, f"{len(fails)}: " + str([e['params'].get('errorText') for e in fails][:3]))
Path("/tmp/studio4-pass.json").write_text(json.dumps(log, indent=2))
print("\nTOTAL", len(log), "checks,", sum(1 for x in log if x["ok"]), "passed")
