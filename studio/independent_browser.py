"""Independent real Playwright test for Studio 0.4.1. No paid AI calls.
Usage: python independent_browser.py --root /path/to/windows-studio
       [--chromium /usr/bin/chromium] [--screenshots ./qa-screenshots]
Install playwright and a Chromium browser first if unavailable.
"""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import re
import sys
import threading
import time
from unittest.mock import Mock, patch
import traceback

class SkipActual(RuntimeError): pass

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--root",type=Path,default=Path(__file__).resolve().parent)
    parser.add_argument("--chromium",default=os.environ.get("CHROMIUM_BINARY"))
    parser.add_argument("--engine",type=Path)
    parser.add_argument("--screenshots",type=Path,default=Path("qa-screenshots"))
    args=parser.parse_args()
    sys.path.insert(0,str(args.root.resolve()))
    import studio
    import ai_api
    from playwright.sync_api import sync_playwright, expect
    args.screenshots.mkdir(parents=True,exist_ok=True)
    server=studio.StudioServer(("127.0.0.1",0),args.engine)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    checks=[]
    KEY="sk-test-only-dummy-secret-000123"
    GOOD='#include <stdio.h>\nint main(void){printf("Answer: %d\\n", 2+3*4);return 0;}\n'
    TYPO='#include <stdio.h>\n\nint main(void) {\n    int total = 20;\n    printf("Total: %d\\n", totla);\n    return 0;\n}\n'
    try:
        with sync_playwright() as p:
            options={"headless":True,"args":["--no-sandbox"]}
            if args.chromium:options["executable_path"]=args.chromium
            browser=p.chromium.launch(**options)
            ctx=browser.new_context(viewport={"width":1280,"height":800},accept_downloads=True, permissions=["clipboard-read","clipboard-write"])
            browser_visits=[]
            def external(route):
                browser_visits.append(route.request.url)
                route.fulfill(status=200,content_type="text/html",body="<h1>ChatGPT navigation fixture only; no real login</h1>")
            # Browser handoff demonstrates actual popup navigation without sending user code
            # or a login/credential request to ChatGPT.
            ctx.route("https://chatgpt.com/**",external)
            page=ctx.new_page()
            errors=[]
            page.on("pageerror",lambda e:errors.append(str(e)))
            unexpected_http=[]
            page.on("response",lambda r:unexpected_http.append(f"{r.status} {r.url}") if r.status>=400 and "/api/" not in r.url else None)
            page.on("dialog",lambda d:d.accept())
            def loc(s):return page.locator(s)
            def click(s):loc(s).click()
            def panel(name):click(f'[data-panel="{name}"]')
            def fresh():
                page.goto(server.origin)
                expect(loc("#code")).to_be_visible()
                expect(loc("#run")).to_be_enabled()
            def load(name,source):
                loc("#file").set_input_files({"name":name,"mimeType":"text/plain","buffer":source.encode()})
                expect(loc("#filename")).to_have_value(name)
                expect(loc("#code")).to_have_value(source)
            def execute(control="run",success=True):
                with page.expect_response(lambda r:"/api/run" in r.url,timeout=55000) as response:
                    click("#"+control)
                assert response.value.ok, response.value.status
                result=response.value.json()
                expect(loc("#run")).to_be_enabled(timeout=55000)
                if success:
                    assert result["exit"]==0,result
                    expect(loc("#result")).to_have_text("Passed")
                elif success is False:
                    assert result["exit"]!=0,result
                return result
            def test(name,fn,reset=True):
                try:
                    if reset:fresh()
                    fn()
                    checks.append(("PASS",name))
                    print("PASS",name,flush=True)
                except SkipActual as e:
                    checks.append(("SKIP",name))
                    print("SKIP",name,str(e),flush=True)
                except Exception as e:
                    checks.append(("FAIL",name))
                    print("FAIL",name,repr(e),flush=True)
                    traceback.print_exc(limit=2)
                    try:page.screenshot(path=str(args.screenshots/("fail-"+re.sub(r"[^a-z0-9]+","-",name.lower())[:70]+".png")))
                    except Exception:pass
            def desktop():
                load("qa.c",GOOD)
                execute()
                panel("output")
                for width,height in [(1280,800),(1366,620)]:
                    page.set_viewport_size({"width":width,"height":height})
                    page.evaluate("window.scrollTo(0,0)")
                    for s in ("header","#run","#check","#code","#output","footer","#ai"):
                        el=loc(s);expect(el).to_be_visible()
                        b=el.bounding_box()
                        assert b is not None and b["x"]>=-1 and b["y"]>=-1 and b["x"]+b["width"]<=width+1 and b["y"]+b["height"]<=height+1,(s,width,height,b)
                    assert page.evaluate("document.documentElement.scrollHeight <= innerHeight+1 && document.documentElement.scrollWidth <= innerWidth+1")
                    page.screenshot(path=str(args.screenshots/f"studio-{width}x{height}-run.png"))
                page.set_viewport_size({"width":1280,"height":800})
            test("desktop layout and native C run",desktop)
            def file_tabs():
                load("qa_a.c",GOOD)
                loc("#code").fill(GOOD+"// unsaved A\n")
                load("qa_b.py","print('B')\n")
                expect(loc("#file-list")).to_contain_text("qa_a.c")
                expect(loc("#file-list")).to_contain_text("qa_b.py")
                loc("#file-list .file-row[title=\"qa_a.c\"]").click()
                expect(loc("#code")).to_have_value(GOOD+"// unsaved A\n")
                expect(loc("#lang")).to_have_value("c")
                loc("#tabs .tab-open[title=\"qa_b.py\"]").click()
                expect(loc("#code")).to_have_value("print('B')\n")
                expect(loc("#lang")).to_have_value("py")
                with page.expect_download() as event:click("#save")
                assert event.value.suggested_filename=="qa_b.py"
                assert event.value.path().read_text()=="print('B')\n"
            test("explorer, active tabs, unsaved buffers and downloaded Save",file_tabs)
            def menus():
                load("qa_menu.c",GOOD)
                # Open via menu; new creates an empty separate buffer.
                page.get_by_text("File",exact=True).click()
                click('[data-action="new"]')
                expect(loc("#code")).to_have_value("")
                newname=loc("#filename").input_value()
                assert newname!="qa_menu.c"
                expect(loc("#file-list")).to_contain_text("qa_menu.c")
                click(f'[aria-label="Close {newname}"]')
                assert loc(f'.tab-open[title="{newname}"]').count()==0
                loc('#tabs .tab-open[title="qa_menu.c"]').click()
                # Search selects exact source occurrence.
                click("#search-toggle");loc("#find").fill("Answer");click("#find-next")
                expect(loc("#find-result")).to_contain_text("Match found")
                assert loc("#code").evaluate("e=>e.value.slice(e.selectionStart,e.selectionEnd)")=="Answer"
                page.get_by_text("Edit",exact=True).click();click('[data-action="selectall"]')
                assert loc("#code").evaluate("e=>e.selectionEnd-e.selectionStart")==len(GOOD)
                page.get_by_text("View",exact=True).click();click('[data-action="input"]')
                expect(loc("#stdin")).to_be_visible()
                page.get_by_text("Build",exact=True).click()
                with page.expect_response(lambda r:"/api/run" in r.url) as response:click('[data-action="check"]')
                assert response.value.json()["exit"]==0
                expect(loc("#result")).to_have_text("Passed")
                page.get_by_text("Help",exact=True).click();click('[data-action="about"]')
                expect(loc("#about-dialog")).to_be_visible();click("#close-about")
                expect(loc("#about-dialog")).not_to_be_visible()
                click("#settings")
                expect(loc("#distro")).to_be_visible()
            test("menus, new/close tabs, Search, Select all, panel, Help and Settings",menus)
            def open_new_shortcuts():
                # Both actual Open button and file chooser must dispatch.
                with page.expect_file_chooser() as chooser:click("#open")
                chooser.value.set_files({"name":"qa_open.c","mimeType":"text/plain","buffer":GOOD.encode()})
                expect(loc("#filename")).to_have_value("qa_open.c")
                expect(loc("#code")).to_have_value(GOOD)
                with page.expect_response(lambda r:"/api/run" in r.url) as response:
                    loc("#code").press("Control+Enter")
                assert response.value.json()["exit"]==0
                expect(loc("#result")).to_have_text("Passed")
                expect(loc("#result")).to_have_class(re.compile("status-success"))
                with page.expect_download() as dl:loc("#code").press("Control+s")
                assert dl.value.suggested_filename=="qa_open.c"
                click("#new")
                expect(loc("#code")).to_have_value("")
                assert loc("#filename").input_value()!="qa_open.c"
                expect(loc("#file-list")).to_contain_text("qa_open.c")
            test("direct Open and New, Ctrl+Enter run and Ctrl+S save",open_new_shortcuts)
            def diagnostics():
                load("qa_typo.c",TYPO)
                result=execute("check",success=False)
                assert "Unknown name 'totla'" in result["output"] and "Did you mean 'total'?" in result["output"],result
                panel("problems")
                expect(loc("#result")).to_have_class(re.compile("status-error"))
                expect(loc("#problem-message")).to_contain_text("totla")
                expect(loc("#apply-fix")).to_be_visible()
                page.screenshot(path=str(args.screenshots/"studio-problem-before.png"))
                click("#apply-fix")
                expect(loc("#code")).to_have_value(TYPO.replace("totla","total"))
                result=execute()
                assert "Total: 20" in result["output"],result
                panel("output")
                expect(loc("#output")).to_contain_text("Total: 20")
            test("real diagnostic + exact Apply fix + corrected run",diagnostics)
            def stale():
                load("qa_typo.c",TYPO)
                execute("check",success=False)
                panel("problems")
                changed=TYPO.replace("totla","other")
                loc("#code").fill(changed)
                if loc("#apply-fix").is_visible() and loc("#apply-fix").is_enabled():
                    click("#apply-fix")
                expect(loc("#code")).to_have_value(changed)
            test("stale diagnostic cannot modify edited source",stale)
            def flags_tokens():
                load("qa.c",GOOD)
                loc("#gcc").check()
                loc("#safe").check()
                expect(loc("#gcc")).not_to_be_checked()
                loc("#gcc").check()
                expect(loc("#safe")).not_to_be_checked()
                panel("tokens-panel")
                result=execute("tokens")
                assert "Keyword" in result["output"],result
                expect(loc("#token-output")).to_contain_text("Keyword")
                load("qa.py","print(42)\n")
                expect(loc("#lang")).to_have_value("py")
                expect(loc("#gcc")).to_be_disabled()
                expect(loc("#gcc")).not_to_be_checked()
            test("language and flags synchronization + native tokens",flags_tokens)
            def python_input():
                load("qa.py","print(input().upper())\n")
                panel("input");loc("#stdin").fill("hello\n")
                result=execute();assert "HELLO" in result["output"],result
                panel("output");expect(loc("#output")).to_contain_text("HELLO")
                click("#clear")
                assert "HELLO" not in loc("#output").inner_text()
                expect(loc("#code")).to_have_value("print(input().upper())\n")
            test("input, output and Clear preserve source",python_input)
            for name,source,answer in [
                ("qa.cpp","#include <iostream>\nint main(){std::cout<<42;}","42"),
                ("Main.java",'public class Main{public static void main(String[] args){System.out.println(42);}}',"42"),
                ("qa.rs",'fn main(){println!("42");}',"42")]:
                def language(name=name,source=source,answer=answer):
                    load(name,source);result=execute(success=None)
                    if result["exit"]==0:
                        assert answer in result["output"],result
                    else:
                        # Missing tools are SKIP for actual execution, and useful
                        # diagnostic is asserted separately. Other failures fail.
                        text=result["output"]
                        if re.search(r"toolchain missing|cannot find|not found|is missing|install rustc",text,re.I):
                            raise SkipActual(f"Actual {name} program: unavailable toolchain; diagnostic observed")
                        raise AssertionError(result)
                test("adapter "+name,language)
            def stop():
                load("qa.py","import time\ntime.sleep(30)\nprint('too late')\n")
                click("#run");expect(loc("#stop")).to_be_enabled()
                # Wait for backend process rather than racing request delivery.
                for _ in range(100):
                    if server.runner.proc:break
                    page.wait_for_timeout(20)
                assert server.runner.proc
                t=time.monotonic();click("#stop")
                expect(loc("#run")).to_be_enabled(timeout=12000)
                elapsed=time.monotonic()-t
                expect(loc("#result")).to_have_text(re.compile("Stopped|Stop requested"))
                print(f"Stop UI re-enabled after {elapsed:.2f}s",flush=True)
            test("Stop actual sleeping Python process",stop)
            # Browser-only mock for subscription OAuth routes. Actual PKCE/callback,
            # validation and token handling must also be covered by backend tests.
            # It deliberately never requests a real sign-in, account, or token.
            siwc={"state":"disconnected","connected":False,"models":[]}
            siwc_calls=[]
            def siwc_route(route):
                endpoint=route.request.url.rsplit("/",1)[-1]
                payload=route.request.post_data_json or {}
                siwc_calls.append((endpoint,payload))
                model={"slug":"mock-subscription-model","display_name":"Mock subscription model"}
                account={"client_id":"mock-registration","email":"qa@example.invalid","label":"Fixture"}
                if endpoint=="connect":
                    siwc.update(state="connecting",connected=False,models=[])
                elif endpoint=="status" and siwc["state"]=="connecting":
                    siwc.update(state="connected",connected=True,models=[model],accounts=[account],active_client_id="mock-registration",email="qa@example.invalid")
                elif endpoint=="models":
                    return route.fulfill(status=200,json={"models":[model]})
                elif endpoint=="disconnect":
                    siwc.clear();siwc.update(state="disconnected",connected=False,models=[],accounts=[])
                elif endpoint=="ask":
                    assert siwc["connected"] and payload["model"]==model["slug"]
                    return route.fulfill(status=200,json={"answer":"Mock subscription answer."})
                return route.fulfill(status=200,json=dict(siwc))
            ctx.route(server.origin+"/api/chatgpt/**",siwc_route)
            def assistant():
                load("qa.c",GOOD)
                execute()
                con=Mock();con.sock=None
                provider=Mock(status=200)
                provider.read1.side_effect=[
                    json.dumps({"output":[{"type":"message","content":[{"type":"output_text","text":"Mock lesson: <img src=x onerror=alert(1)>"}]}]}).encode(),b""]
                con.getresponse.return_value=provider
                with patch("ai_api.http.client.HTTPSConnection",return_value=con) as ctor:
                    click("#ai");expect(loc("#aidialog")).to_be_visible()
                    click("#mode-api");expect(loc("#api-pane")).to_be_visible()
                    expect(loc("#prompt")).to_have_value(re.compile("qa.c"))
                    assert ctor.call_count==0
                    expect(loc("#api-key")).to_have_attribute("type","password")
                    loc("#api-key").fill(KEY);loc("#api-model").fill("gpt-4.1-mini")
                    loc("#prompt").fill("Reviewed mock prompt.")
                    assert ctor.call_count==0
                    with page.expect_response(lambda r:"/api/ask" in r.url) as event:click("#send-ai")
                    assert event.value.ok,event.value.status
                    expect(loc("#ai-answer")).to_contain_text("Mock lesson")
                    assert ctor.call_count==1
                    req=con.request.call_args.kwargs
                    assert json.loads(req["body"])["input"]=="Reviewed mock prompt."
                    assert KEY not in str(req["body"])
                    assert req["headers"]["Authorization"]=="Bearer "+KEY
                    assert loc("#ai-answer img").count()==0
                    stores=page.evaluate("()=>JSON.stringify([Object.entries(localStorage),Object.entries(sessionStorage)])")
                    assert KEY not in stores
                    click("#forget-key")
                    expect(loc("#api-key")).to_have_value("")
                    assert ctor.call_count==1
                    # Browser mode opens only ChatGPT. Fixture intercepts navigation, not login.
                    loc("#prompt").fill("Reviewed handoff prompt.")
                    link=loc('#aidialog a[href="https://chatgpt.com/"]')
                    expect(link).to_be_visible()
                    expect(link).to_have_attribute("target","_blank")
                    with ctx.expect_page() as popup:link.click()
                    popup.value.wait_for_load_state()
                    assert popup.value.url.startswith("https://chatgpt.com/")
                    popup.value.close()
                    assert ctor.call_count==1
                    click("#copy-ai")
                    expect(loc("#copy-status")).to_contain_text(re.compile("copied|paste",re.I),timeout=5000)
                    for other in list(ctx.pages):
                        if other!=page:other.close()
                    page.bring_to_front()
                    assert page.evaluate("navigator.clipboard.readText()")=="Reviewed handoff prompt."
                    assert ctor.call_count==1
                    click("#close-ai");expect(loc("#aidialog")).not_to_be_visible()
                for other in list(ctx.pages):
                    if other!=page:other.close()
            test("AI privacy, actual local API route with mocked provider, browser handoff",assistant)
            def subscription_mode():
                siwc.clear();siwc.update(state="disconnected",connected=False,models=[],accounts=[])
                siwc_calls.clear()
                click("#ai");expect(loc("#aidialog")).to_be_visible()
                click("#mode-chatgpt");expect(loc("#plan-pane")).to_be_visible()
                expect(loc("#chatgpt-status")).to_contain_text("Not connected")
                expect(loc("#chatgpt-send")).to_be_disabled()
                assert not any(ep=="ask" for ep,_ in siwc_calls)
                click("#chatgpt-connect")
                expect(loc("#chatgpt-status")).to_contain_text("Connected",timeout=8000)
                expect(loc("#chatgpt-model")).to_be_enabled()
                loc("#chatgpt-model").select_option("mock-subscription-model")
                expect(loc("#chatgpt-send")).to_be_enabled()
                click("#chatgpt-refresh")
                expect(loc("#chatgpt-model")).to_have_value("mock-subscription-model")
                loc("#prompt").fill("Subscription QA prompt")
                assert not any(ep=="ask" for ep,_ in siwc_calls)
                click("#chatgpt-send")
                expect(loc("#chatgpt-answer")).to_have_text("Mock subscription answer.")
                assert [payload for endpoint,payload in siwc_calls if endpoint=="ask"]==[{"model":"mock-subscription-model","prompt":"Subscription QA prompt"}]
                click("#chatgpt-disconnect")
                expect(loc("#chatgpt-status")).to_contain_text("Not connected")
                expect(loc("#chatgpt-send")).to_be_disabled()
                click("#close-ai")
            test("subscription OAuth UI with mocked connect, poll, refresh, send and disconnect",subscription_mode)
            def doctor():
                result=execute("doctor",success=None)
                assert "toolchain" in result["output"].lower(),result
                assert result["status"] in {"Passed","Optional tools missing","Core tools missing"},result
                expect(loc("#result")).to_have_text(result["status"])
            test("actual toolchain Doctor",doctor)
            def mobile():
                page.set_viewport_size({"width":390,"height":844})
                expect(loc("#code")).to_be_visible()
                expect(loc("#run")).to_be_visible()
                # Mobile layout can expose sidebar via activity rail or drawer label.
                if not loc("#configuration").is_visible():
                    if loc(".drawer-label").is_visible():click(".drawer-label")
                    else:click("#explorer-toggle")
                expect(loc("#configuration")).to_be_visible()
                page.screenshot(path=str(args.screenshots/"studio-mobile.png"))
                page.set_viewport_size({"width":1280,"height":800})
            test("mobile drawer",mobile)
            def assistant_error_modes():
                click("#ai");expect(loc("#aidialog")).to_be_visible()
                for width,height in [(1280,800),(1366,620)]:
                    page.set_viewport_size({"width":width,"height":height})
                    loc("#aidialog").evaluate("e=>e.scrollTop=0")
                    for selector,name in (("#mode-chatgpt","ChatGPT Plan"),("#mode-api","API Key")):
                        node=loc(selector);expect(node).to_have_accessible_name(name)
                        assert node.evaluate("""e=>{
                          const b=e.getBoundingClientRect(),d=e.closest('dialog').getBoundingClientRect();
                          return b.left>=d.left&&b.right<=d.right&&b.top>=d.top&&b.bottom<=d.bottom&&
                            e.contains(document.elementFromPoint(b.left+b.width/2,b.top+b.height/2))
                        }"""),(selector,width,height,"mode tab clipped")
                    click("#mode-chatgpt")
                    expect(loc("#plan-pane")).to_be_visible();expect(loc("#api-pane")).not_to_be_visible()
                    expect(loc("#mode-chatgpt")).to_have_attribute("aria-selected","true")
                    page.screenshot(path=str(args.screenshots/f"studio-assistant-plan-{width}x{height}.png"))
                    click("#mode-api")
                    expect(loc("#api-pane")).to_be_visible();expect(loc("#plan-pane")).not_to_be_visible()
                    expect(loc("#mode-api")).to_have_attribute("aria-selected","true")
                    page.screenshot(path=str(args.screenshots/f"studio-assistant-api-{width}x{height}.png"))
                loc("#api-key").fill(KEY);loc("#api-model").fill("gpt-4.1-mini");loc("#prompt").fill("QA error prompt")
                # Actual HTTP route with mocked provider auth rejection; no paid call.
                connection=Mock();connection.sock=None;connection.getresponse.return_value=Mock(status=401)
                with patch("ai_api.http.client.HTTPSConnection",return_value=connection) as ctor:
                    with page.expect_response(lambda r:"/api/ask" in r.url) as ev:click("#send-ai")
                    assert ev.value.status==502,ev.value.status
                    expect(loc("#ai-answer")).to_contain_text(re.compile("API request failed.*credentials|API request failed.*permissions",re.I))
                    expect(loc("#send-ai")).to_be_enabled()
                    assert ctor.call_count==1
                    assert KEY not in loc("#ai-answer").inner_text()
                # JSON gateway failure and HTML/non-JSON 502 must remain visible.
                url=server.origin+"/api/ask"
                for status,body,mime in [(503,json.dumps({"error":"Service unavailable; please retry."}),"application/json"),
                                         (502,"<html>Bad gateway</html>","text/html")]:
                    def gateway(route):
                        route.fulfill(status=status,body=body,content_type=mime)
                    page.route(url,gateway)
                    try:
                        with page.expect_response(lambda r:"/api/ask" in r.url) as ev:click("#send-ai")
                        assert ev.value.status==status
                        expect(loc("#send-ai")).to_be_enabled()
                        expect(loc("#ai-answer")).to_be_visible()
                        text=loc("#ai-answer").inner_text()
                        assert re.search(r"API request failed",text,re.I),text
                        assert re.search(r"503|unavailable|retry",text,re.I) if status==503 else re.search(r"502|gateway|non.JSON|unexpected|invalid|server",text,re.I),text
                        assert KEY not in text and "<html>" not in text,text
                        # The app scrolls the dialog to show the error; test actual
                        # hit-test rather than DOM visibility alone.
                        assert loc("#ai-answer").evaluate("""e=>{
                          const b=e.getBoundingClientRect(),d=e.closest('dialog').getBoundingClientRect();
                          return b.top>=d.top-1&&b.bottom<=d.bottom+1&&e.contains(document.elementFromPoint(b.left+b.width/2,b.top+b.height/2))
                        }"""),(status,"error clipped")
                        page.screenshot(path=str(args.screenshots/f"studio-assistant-error-{status}.png"))
                    finally:page.unroute(url,gateway)
                click("#close-ai")
                page.set_viewport_size({"width":1280,"height":800})
            test("compact assistant mode tabs and visible 401 provider / 503 JSON / 502 HTML errors",assistant_error_modes)
            THEME_KEY="fmb-studio-theme"
            themes=("professional","neon")
            def set_theme(name):
                # Select through the actual settings UI rather than modifying classes.
                click("#settings")
                expect(loc("#theme-select")).to_be_visible()
                loc("#theme-select").select_option(name)
                expect(loc("html")).to_have_attribute("data-theme",name)
                assert page.evaluate("(key)=>localStorage.getItem(key)",THEME_KEY)==name
            def persisted_theme():
                page.evaluate("()=>{localStorage.clear();sessionStorage.clear()}")
                page.reload()
                expect(loc("html")).to_have_attribute("data-theme","professional")
                expect(loc("#theme-select")).to_have_value("professional")
                set_theme("neon")
                # Neither user source nor the preview/account/key may be persisted.
                load("qa_private.c",GOOD+"// transient private fixture\n")
                click("#ai")
                expect(loc("#aidialog")).to_be_visible()
                click("#mode-api")
                loc("#prompt").fill("qa transient prompt marker")
                loc("#api-key").fill(KEY)
                click("#close-ai")
                stores=page.evaluate("()=>[Object.fromEntries(Object.entries(localStorage)),Object.fromEntries(Object.entries(sessionStorage))]")
                assert stores==[{THEME_KEY:"neon"},{}],stores
                page.reload()
                expect(loc("html")).to_have_attribute("data-theme","neon")
                expect(loc("#theme-select")).to_have_value("neon")
                expect(loc("#code")).not_to_have_value(re.compile("transient private fixture"))
                click("#ai");expect(loc("#aidialog")).to_be_visible()
                click("#mode-api");expect(loc("#api-key")).to_have_value("")
                expect(loc("#prompt")).not_to_have_value(re.compile("qa transient prompt marker"))
                click("#close-ai")
                set_theme("professional")
                page.reload()
                expect(loc("html")).to_have_attribute("data-theme","professional")
                expect(loc("#theme-select")).to_have_value("professional")
                # A corrupt preference must never become a data-theme.
                page.evaluate("(key)=>localStorage.setItem(key,'<invalid-theme>')",THEME_KEY)
                page.reload()
                expect(loc("html")).to_have_attribute("data-theme","professional")
                expect(loc("#theme-select")).to_have_value("professional")
                # Inject an option only as a test of the application allowlist; the
                # public selector never offers this value. Handler must normalize it.
                page.evaluate("""()=>{const s=document.querySelector('#theme-select');
                  const o=document.createElement('option');o.value='invalid-test';o.textContent='Invalid fixture';s.append(o);
                  s.value=o.value;s.dispatchEvent(new Event('change',{bubbles:true}));o.remove()}""")
                expect(loc("html")).to_have_attribute("data-theme","professional")
                assert page.evaluate("(key)=>localStorage.getItem(key)",THEME_KEY)=="professional"
                assert page.evaluate("()=>Object.keys(localStorage)") == [THEME_KEY]
            test("theme preference allowlist, reload persistence, and no code/key persistence",persisted_theme)

            # WCAG relative luminance against the computed background beneath each
            # label. Alpha backgrounds and Chromium RGB gradient stop colors are
            # composited through ancestors; report the lowest measured candidate.
            # This is a targeted check, not a full WCAG or pixel-level visual audit.
            contrast_js=r"""(node)=>{
              const rgb=s=>{
                if(s==='transparent') return [0,0,0,0];
                if(!/^rgba?\(/i.test(s)) return null;
                const a=s.match(/[\d.]+/g)?.map(Number);
                return a?.length===3?[...a,1]:a?.length===4?a:null;
              };
              const over=(f,b)=>[...f.slice(0,3).map((v,i)=>v*f[3]+b[i]*(1-f[3])),1];
              const lum=c=>c.slice(0,3).map(v=>v/255).map(v=>v<=0.04045?v/12.92:Math.pow((v+0.055)/1.055,2.4)).reduce((sum,v,i)=>sum+v*[0.2126,0.7152,0.0722][i],0);
              const ratio=(a,b)=>{const x=lum(a),y=lum(b);return (Math.max(x,y)+0.05)/(Math.min(x,y)+0.05)};
              const chain=[]; for(let el=node;el;el=el.parentElement)chain.unshift(el);
              let backgrounds=[[255,255,255,1]],unsupported=[];
              for(const el of chain){
                const style=getComputedStyle(el),base=rgb(style.backgroundColor);
                if(!base){unsupported.push(style.backgroundColor);continue;}
                backgrounds=backgrounds.map(b=>over(base,b));
                const image=style.backgroundImage;
                if(image!=='none'){
                  if(image.includes('gradient(')){
                    const stops=[...image.matchAll(/rgba?\([^)]*\)/g)].map(m=>rgb(m[0])).filter(Boolean);
                    if(!stops.length)unsupported.push(image);
                    else backgrounds=[...backgrounds,...backgrounds.flatMap(b=>stops.map(c=>over(c,b)))];
                  }else unsupported.push(image);
                }
              }
              const fg=rgb(getComputedStyle(node).color);
              if(!fg)return {ratio:null,unsupported:[...unsupported,'foreground']};
              return {ratio:Math.min(...backgrounds.map(b=>ratio(over(fg,b),b))),
                fg:getComputedStyle(node).color,bg:backgrounds[0].slice(0,3).map(Math.round),unsupported};
            }"""
            def contrast(selector,minimum=4.5):
                node=loc(selector).first
                expect(node).to_be_visible()
                result=node.evaluate(contrast_js)
                assert result["ratio"] is not None and not result["unsupported"],(selector,result)
                print(f"  contrast {selector}: {result['ratio']:.2f}:1 (min {minimum}:1)",flush=True)
                assert result["ratio"]>=minimum,(selector,result["ratio"],result)
            def geometry(width,height):
                page.set_viewport_size({"width":width,"height":height})
                page.evaluate("()=>{window.scrollTo(0,0);document.querySelector('#configuration').scrollTop=0;const scroll=document.querySelector('.sidebar-scroll');if(scroll)scroll.scrollTop=0}")
                for selector in ("header","#run","#check","#code","#output","footer","#ai","#ai-sidebar"):
                    el=loc(selector);expect(el).to_be_visible()
                    b=el.bounding_box()
                    assert b is not None and b["x"]>=-1 and b["y"]>=-1 and b["x"]+b["width"]<=width+1 and b["y"]+b["height"]<=height+1,(selector,width,height,b)
                # A browser locator can be "visible" even if a scroll container clips
                # it. Check the secondary assistant button against its scrollport and
                # actual hit-test center, not merely the document dimensions.
                assert loc("#ai-sidebar").evaluate("""e=>{
                    const b=e.getBoundingClientRect(),p=document.querySelector('#configuration').getBoundingClientRect();
                    return b.top>=p.top-1&&b.bottom<=p.bottom+1&&
                        e.contains(document.elementFromPoint(b.left+b.width/2,b.top+b.height/2))
                }"""),("Ask ChatGPT clipped or covered",width,height)
                expect(loc("#ai-sidebar")).to_contain_text("Ask ChatGPT")
                expect(loc("#ai-sidebar")).to_have_accessible_name(re.compile("Ask ChatGPT"))
                # Regression for explorer's helper text overlapping the filename
                # label at short height: its rect must remain inside its own section.
                assert page.evaluate("""()=>{
                    const note=document.querySelector('#explorer-panel .sidebar-note').getBoundingClientRect();
                    const explorer=document.querySelector('#explorer-panel').getBoundingClientRect();
                    const fileLabel=document.querySelector('.file-settings label').getBoundingClientRect();
                    return note.bottom<=explorer.bottom+1&&note.bottom<=fileLabel.top+1
                }"""),("explorer note overlaps active filename",width,height)
                assert page.evaluate("document.documentElement.scrollHeight <= innerHeight+1 && document.documentElement.scrollWidth <= innerWidth+1"),(width,height)
            theme_palettes={}
            def themed_editor(name):
                set_theme(name)
                # Real compiler failure + validated exact correction, no mocked diagnostic.
                load("qa_theme.c",TYPO)
                result=execute("check",success=False)
                assert "Unknown name 'totla'" in result["output"],result
                panel("problems")
                expect(loc("#apply-fix")).to_be_visible()
                expect(loc("#problem-message")).to_contain_text("totla")
                for selector in ("#problem-message","#result","#apply-fix",".kw"):
                    contrast(selector)
                page.screenshot(path=str(args.screenshots/f"studio-{name}-problem.png"))
                click("#apply-fix")
                expect(loc("#code")).to_have_value(TYPO.replace("totla","total"))
                result=execute()
                assert "Total: 20" in result["output"],result
                panel("output")
                for selector in ("#run","#check","#ai-sidebar",".file-settings label","#explorer-panel .sidebar-note",".file-row.active",".kw","#result"):
                    contrast(selector)
                theme_palettes[name]=page.evaluate("""()=>[
                    getComputedStyle(document.querySelector('#run')).backgroundColor,
                    getComputedStyle(document.querySelector('.editor')).backgroundColor,
                    getComputedStyle(document.querySelector('#ai-sidebar')).color
                ]""")
                for width,height in [(1280,800),(1366,620)]:
                    geometry(width,height)
                    page.screenshot(path=str(args.screenshots/f"studio-{name}-{width}x{height}-run.png"))
                # Ensure the visible labelled CTA opens the same assistant flow.
                click("#ai-sidebar")
                expect(loc("#aidialog")).to_be_visible()
                expect(loc("#prompt")).to_have_value(re.compile("qa_theme.c"))
                click("#close-ai")
                page.set_viewport_size({"width":1280,"height":800})
                if name=="neon" and "professional" in theme_palettes:
                    assert theme_palettes["neon"]!=theme_palettes["professional"],theme_palettes
            for theme in themes:
                test(f"{theme} theme: real diagnostic/run, contrast, labelled assistant and two layouts",lambda t=theme:themed_editor(t))
            def hit_full(selector):
                node=loc(selector)
                expect(node).to_be_visible()
                result=node.evaluate('''e=>{
                    const r=e.getBoundingClientRect();
                    if(r.left<0||r.top<0||r.right>innerWidth+1||r.bottom>innerHeight+1) return {ok:false,rect:r.toJSON()};
                    const x=r.left+r.width/2;
                    const hits=[r.top+2,r.top+r.height/2,r.bottom-2].map(y=>document.elementFromPoint(x,y));
                    return {ok:hits.every(h=>e.contains(h)),rect:r.toJSON(),hits:hits.map(h=>h?.id||h?.className||h?.tagName||null),scroll:e.closest('.sidebar-scroll,.assistant-body')?.getBoundingClientRect().toJSON()};
                }''')
                assert result['ok'],(selector,'clipped/covered',result)
            def short_layout(theme):
                try:
                    page.set_viewport_size({'width':1366,'height':620})
                    set_theme(theme)
                    loc('#file').set_input_files([{'name':f'layout_{i}.c','mimeType':'text/plain','buffer':GOOD.encode()} for i in range(12)])
                    expect(loc('#file-list')).to_contain_text('layout_11.c')
                    loc('.sidebar-scroll').evaluate('e=>e.scrollTop=0')
                    for selector in ('#doctor','#ai-sidebar'): hit_full(selector)
                    assert page.evaluate('''()=>{
                        const s=document.querySelector('.sidebar-scroll'),d=document.querySelector('#doctor').getBoundingClientRect(),a=document.querySelector('#ai-sidebar').getBoundingClientRect();
                        return s.scrollHeight>s.clientHeight&&s.getBoundingClientRect().bottom<=d.top+1&&d.bottom<=a.top+1;
                    }''')
                    loc('#distro').evaluate("e=>e.scrollIntoView({block:'center',inline:'nearest'})");hit_full('#distro')
                    for selector in ('#doctor','#ai-sidebar'): hit_full(selector)
                    siwc.clear();siwc.update(state='connected',connected=True,models=[{'slug':'mock-subscription-model','display_name':'Mock subscription model'}],accounts=[{'client_id':'mock-registration','email':'qa@example.invalid','label':'Fixture'}],active_client_id='mock-registration',email='qa@example.invalid')
                    click('#ai-sidebar');expect(loc('#chatgpt-status')).to_contain_text('Connected')
                    loc('.assistant-body').evaluate('e=>e.scrollTop=0')
                    for selector in ('#close-ai','#mode-chatgpt','#mode-api','#prompt','#copy-ai','#chatgpt-account','#chatgpt-connect','#chatgpt-disconnect','#chatgpt-model','#chatgpt-refresh','#chatgpt-send'): hit_full(selector)
                    loc('#chatgpt-model').select_option('mock-subscription-model');expect(loc('#chatgpt-send')).to_be_enabled()
                    loc('#chatgpt-model').focus();page.keyboard.press('Tab');expect(loc('#chatgpt-refresh')).to_be_focused();page.keyboard.press('Tab');expect(loc('#chatgpt-send')).to_be_focused()
                    page.screenshot(path=str(args.screenshots/f'studio-{theme}-short-plan.png'))
                    click('#mode-api');loc('.assistant-body').evaluate('e=>e.scrollTop=0')
                    for selector in ('#close-ai','#mode-chatgpt','#mode-api','#prompt','#api-key','#api-model','#forget-key','#send-ai'): hit_full(selector)
                    loc('#api-key').focus();page.keyboard.press('Tab');expect(loc('#api-model')).to_be_focused();page.keyboard.press('Tab');expect(loc('#forget-key')).to_be_focused();page.keyboard.press('Tab');expect(loc('#send-ai')).to_be_focused()
                    page.screenshot(path=str(args.screenshots/f'studio-{theme}-short-api.png'))
                    click('#close-ai')
                    page.set_viewport_size({'width':390,'height':620})
                    if not loc('#configuration').is_visible(): click('.drawer-label')
                    for selector in ('#doctor','#ai-sidebar'): hit_full(selector)
                    loc('#distro').evaluate("e=>e.scrollIntoView({block:'center',inline:'nearest'})");hit_full('#distro')
                    for selector in ('#doctor','#ai-sidebar'): hit_full(selector)
                    click('#ai-sidebar');expect(loc('#aidialog')).to_be_visible()
                    click('#mode-chatgpt');expect(loc('#chatgpt-status')).to_contain_text('Connected')
                    loc('#chatgpt-model').select_option('mock-subscription-model');loc('#chatgpt-model').focus();loc('#chatgpt-model').scroll_into_view_if_needed();hit_full('#chatgpt-model')
                    page.keyboard.press('Tab');expect(loc('#chatgpt-refresh')).to_be_focused();loc('#chatgpt-refresh').scroll_into_view_if_needed();hit_full('#chatgpt-refresh')
                    page.keyboard.press('Tab');expect(loc('#chatgpt-send')).to_be_focused();loc('#chatgpt-send').scroll_into_view_if_needed();hit_full('#chatgpt-send')
                    click('#close-ai')
                finally:
                    siwc.clear();siwc.update(state='disconnected',connected=False,models=[],accounts=[])
                    if loc('#aidialog').is_visible():click('#close-ai')
                    page.set_viewport_size({'width':1280,'height':800})
            for theme in themes:
                test(f'{theme}: short-height controls fully reachable, keyboard and mobile scroll',lambda t=theme:short_layout(t))
            def hygiene():
                assert not errors,errors
                assert not unexpected_http,unexpected_http
            test("no uncaught browser errors / missing assets",hygiene,reset=False)
            browser.close()
    finally:
        server.runner.stop();server.shutdown();server.server_close()
    print("\n".join(f"{status:4} {name}" for status,name in checks))
    return int(any(status=="FAIL" for status,_ in checks))
if __name__=="__main__":
    raise SystemExit(main())

