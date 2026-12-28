"""Independent folder workspace QA (Chromium, origin-private filesystem fixture).

Run from Studio's root, optional --engine /path/to/fmb, --chromium ..., --screenshots ...
Only the OS picker and explicit authorization responses are simulated: OPFS handles,
files, directory entries, write operations and IndexedDB serialization are real Chromium
APIs in an isolated browser context. A real Windows/Chromium external folder picker,
real permissions to user files, and restart on a different loopback origin require
manual testing. No paid/network AI requests.
"""
from __future__ import annotations

import argparse
import json
import os
import re
from pathlib import Path
import tempfile
import threading
import traceback
import sys

PICKER_FIXTURE = """
(() => {
  window.__pickerCalls=0;
  window.__permissionRequests=0;
  Object.defineProperty(window,"showDirectoryPicker",{configurable:true,value: async (options) => {
    window.__pickerCalls++;
    if (window.__cancelPicker) throw new DOMException("cancel fixture","AbortError");
    if (options.mode !== "readwrite") throw Error("Picker must request read-write mode");
    return (await navigator.storage.getDirectory()).getDirectoryHandle("qa-project");
  }});
  if (sessionStorage.getItem("qaNoNative")==="1") Object.defineProperty(window,"showDirectoryPicker",{configurable:true,value:undefined});
  // Simulate a prompt on reload, then explicit user approval. The actual OPFS
  // handle is NOT replaced; Chromium performs genuine structured cloning to IDB.
  if (sessionStorage.getItem("qaRequirePermission")==="1" && window.FileSystemHandle) {
    Object.defineProperty(FileSystemHandle.prototype,"queryPermission",{configurable:true,value:async function(){
      return sessionStorage.getItem("qaPermission")==="granted" ? "granted" : "prompt";
    }});
    Object.defineProperty(FileSystemHandle.prototype,"requestPermission",{configurable:true,value:async function(){
      window.__permissionRequests++;
      sessionStorage.setItem("qaPermission","granted");
      return "granted";
    }});
  }
})();
"""
SEED = """
async () => {
 const root=await navigator.storage.getDirectory();
 const fixture=await root.getDirectoryHandle("qa-project",{create:true});
 async function write(dir,path,content) {
   const parts=path.split("/");
   for(const part of parts.slice(0,-1)) dir=await dir.getDirectoryHandle(part,{create:true});
   const handle=await dir.getFileHandle(parts.at(-1),{create:true});
   const stream=await handle.createWritable();
   await stream.write(content);
   await stream.close();
 }
 await write(root,"outside-sentinel.txt","outside stays untouched");
 await write(fixture,"src/main.c",'#include <stdio.h>\\nint main(void){printf("SRC42");return 0;}\\n');
 await write(fixture,"app/main.c",'#include <stdio.h>\\nint main(void){printf("APP73");return 0;}\\n');
 await write(fixture,"docs/guide.md","Project guide\\n");
 await write(fixture,"src/prog.py",'print("NESTED PYTHON")\\n');
 await fixture.getDirectoryHandle("empty",{create:true});
 for(let i=0;i<137;i++) await write(fixture,"bulk/f"+String(i).padStart(3,"0")+".c","// "+i+"\\n");
}
"""
READ = """
async (path) => {
 try {
   let dir=await (await navigator.storage.getDirectory()).getDirectoryHandle("qa-project");
   const parts=path.split("/");
   for(const part of parts.slice(0,-1)) dir=await dir.getDirectoryHandle(part);
   return await (await (await dir.getFileHandle(parts.at(-1))).getFile()).text();
 } catch(e) { if(e.name==="NotFoundError") return null; throw e; }
}
"""
PROBE = """
async () => {
 const root=await navigator.storage.getDirectory();
 return await (await (await root.getFileHandle("outside-sentinel.txt")).getFile()).text();
}
"""
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--root",type=Path,default=Path(__file__).resolve().parent)
    p.add_argument("--engine",type=Path)
    p.add_argument("--chromium",default=os.environ.get("CHROMIUM_BINARY"))
    p.add_argument("--screenshots",type=Path,default=Path("qa-workspace"))
    args=p.parse_args()
    args.screenshots.mkdir(parents=True,exist_ok=True)
    sys.path.insert(0,str(args.root.resolve()))
    import studio
    from playwright.sync_api import sync_playwright, expect
    server=studio.StudioServer(("127.0.0.1",0),args.engine)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    results=[]
    errors=[]
    unexpected=[]
    try:
        with sync_playwright() as pw:
            options={"headless":True,"args":["--no-sandbox"]}
            if args.chromium: options["executable_path"]=args.chromium
            browser=pw.chromium.launch(**options)
            ctx=browser.new_context(viewport={"width":1280,"height":800},accept_downloads=True)
            ctx.add_init_script(PICKER_FIXTURE)
            page=ctx.new_page()
            decisions=[]
            dialogs=[]
            def on_dialog(dialog):
                dialogs.append((dialog.type,dialog.message))
                if decisions and not decisions.pop(0): dialog.dismiss()
                else: dialog.accept()
            page.on("dialog",on_dialog)
            page.on("pageerror",lambda e:errors.append(str(e)))
            page.on("response",lambda r:unexpected.append(f"{r.status} {r.url}") if r.status>=400 and "/api/" not in r.url else None)
            def loc(s): return page.locator(s)
            def click(s): loc(s).click()
            def row(path,kind="file"):
                return loc(f'.{kind}-row[data-path={json.dumps(path)}]')
            def tab(path): return loc(f'.tab-open[title={json.dumps(path)}]')
            def ensure_parents(path):
                parts=path.split("/")
                for i in range(1,len(parts)):
                    parent="/".join(parts[:i])
                    child="/".join(parts[:i+1])
                    expect(row(parent,"folder")).to_be_visible()
                    if not (row(child).is_visible() or row(child,"folder").is_visible()):
                        row(parent,"folder").click()
            def open_file(path):
                ensure_parents(path)
                expect(row(path)).to_be_visible()
                row(path).click()
                expect(tab(path)).to_be_visible()
            def entry(control,path,ok=True):
                click("#"+control)
                expect(loc("#entry-dialog")).to_be_visible()
                loc("#entry-name").fill(path)
                click("#entry-submit")
                if ok: expect(loc("#entry-dialog")).not_to_be_visible()
            def run(success=True):
                with page.expect_response(lambda r:"/api/run" in r.url,timeout=55000) as resp:
                    click("#run")
                assert resp.value.ok,resp.value.status
                result=resp.value.json()
                expect(loc("#run")).to_be_enabled(timeout=55000)
                if success:
                    assert result["exit"]==0,result
                    expect(loc("#result")).to_have_text("Passed")
                else:
                    assert result["exit"]!=0,result
                return result
            def read(path): return page.evaluate(READ,path)
            def check(name,func):
                try:
                    func()
                    results.append(("PASS",name))
                    print("PASS",name,flush=True)
                except Exception as exc:
                    results.append(("FAIL",name))
                    print("FAIL",name,repr(exc),flush=True)
                    traceback.print_exc(limit=4)
                    try:
                        page.screenshot(path=str(args.screenshots/f"fail-{len(results)}.png"))
                    except Exception:
                        pass
            page.goto(server.origin)
            expect(loc("#code")).to_be_visible()
            page.evaluate(SEED)
            def native_open():
                click("#open-folder")
                expect(loc("#workspace-name")).to_contain_text("qa-project")
                expect(loc("#workspace-mode")).to_have_text("Folder · disk access")
                expect(row("src","folder")).to_be_visible()
                expect(row("empty","folder")).to_be_visible()
                assert page.evaluate("window.__pickerCalls")==1
                open_file("src/main.c")
                expect(loc("#code")).to_have_value(re.compile("SRC42"))
                expect(loc("#lang")).to_have_value("c")
                assert "SRC42" in run()["output"]
                page.evaluate("window.__cancelPicker=true")
                click("#open-folder")
                page.wait_for_function("window.__pickerCalls===2")
                expect(loc("#workspace-name")).to_contain_text("qa-project")
                expect(loc("#code")).to_have_value(re.compile("SRC42"))
                page.evaluate("window.__cancelPicker=false")
            check("Native API folder selection, empty folder, nested C execution",native_open)
            def duplicates_and_bulk():
                open_file("app/main.c")
                expect(loc("#code")).to_have_value(re.compile("APP73"))
                expect(tab("src/main.c")).to_be_visible()
                expect(tab("app/main.c")).to_be_visible()
                tab("src/main.c").click()
                expect(loc("#code")).to_have_value(re.compile("SRC42"))
                ensure_parents("bulk/f136.c")
                rows=loc('.file-row[data-path^="bulk/f"]')
                expect(rows).to_have_count(137)
                assert set(rows.evaluate_all("rs=>rs.map(r=>r.dataset.path)"))=={
                    f"bulk/f{i:03}.c" for i in range(137)}
                open_file("bulk/f136.c")
                expect(loc("#code")).to_have_value("// 136\n")
                # More than 100 entries are present, not just the first page.
                assert read("bulk/f136.c")=="// 136\n"
            check("137-file folder, duplicate basenames and tab identity",duplicates_and_bulk)
            def native_bulk_import():
                # Explicitly select src/ so additions go there, not the root.
                expect(row("src","folder")).to_be_visible()
                row("src","folder").click()
                with tempfile.TemporaryDirectory(prefix="qa-native-bulk-") as temp:
                    inputs=Path(temp)
                    paths=[]
                    for i in range(45):
                        f=inputs/f"added{i:03}.py"
                        f.write_text(f"print({i})\n")
                        paths.append(str(f))
                    loc("#file").set_input_files(paths)
                    # Wait for completion, independent of the tree's collapsed state.
                    page.wait_for_function(
                        """async()=>{const root=await (await navigator.storage.getDirectory()).getDirectoryHandle("qa-project");const src=await root.getDirectoryHandle("src");try{return (await(await(await src.getFileHandle("added044.py")).getFile()).text())==="print(44)\\n"}catch(e){return false}}""",timeout=30000)
                    ensure_parents("src/added044.py")
                    expect(loc('.file-row[data-path^="src/added"]')).to_have_count(45)
                    assert [read(f"src/added{i:03}.py") for i in range(45)]==[f"print({i})\n" for i in range(45)]
                    # Preflight collisions reject the entire batch before mutation.
                    original=read("src/main.c")
                    conflict=inputs/"main.c"
                    conflict.write_text("// must not overwrite")
                    beside=inputs/"should-not-copy.py"
                    beside.write_text("print(1)\n")
                    row("src","folder").click()
                    loc("#file").set_input_files([str(conflict),str(beside)])
                    expect(loc("#workspace-status")).to_contain_text(re.compile("already exists|conflict|collision",re.I))
                    assert read("src/main.c")==original
                    assert read("src/should-not-copy.py") is None
            check("Actual native bulk add of 45 files and collision-safe batch preflight",native_bulk_import)
            def create_and_save():
                entry("new-folder","src/deep")
                ensure_parents("src/deep/test.txt")
                expect(row("src/deep","folder")).to_be_visible()
                entry("new-folder","src/deep/nested")
                entry("new","src/deep/nested/blank.py")
                expect(tab("src/deep/nested/blank.py")).to_be_visible()
                expect(loc("#code")).to_have_value("")
                expect(loc("#lang")).to_have_value("py")
                assert read("src/deep/nested/blank.py")==""
                loc("#code").fill('print("SAVED NESTED 8")\n')
                loc("#code").press("Control+s")
                page.wait_for_function(
                    """async () => {try{let d=await (await navigator.storage.getDirectory()).getDirectoryHandle("qa-project");d=await d.getDirectoryHandle("src");d=await d.getDirectoryHandle("deep");d=await d.getDirectoryHandle("nested");return (await (await (await d.getFileHandle("blank.py")).getFile()).text())==='print("SAVED NESTED 8")\\n'}catch(e){if(e.name==="NotReadableError") return false; throw e}}""", timeout=10000)
                assert read("app/main.c").find("APP73")>=0
                assert "SAVED NESTED 8" in run()["output"]
                page.screenshot(path=str(args.screenshots/"workspace-native-nested.png"))
            check("New nested folders, genuinely blank file, Ctrl+S real write, Python run",create_and_save)
            def save_isolation_and_path_validation():
                open_file("app/main.c")
                loc("#code").fill('int main(void){return 7;}\n')
                click("#save")
                page.wait_for_function(
                    """async () => {try{const d=await (await navigator.storage.getDirectory()).getDirectoryHandle("qa-project");const a=await d.getDirectoryHandle("app");return (await (await (await a.getFileHandle("main.c")).getFile()).text())==='int main(void){return 7;}\\n'}catch(e){if(e.name==="NotReadableError") return false; throw e}}""", timeout=10000)
                assert "SRC42" in read("src/main.c")
                for path in ["../outside-sentinel.txt","/absolute.txt","src/../../escape.txt","a\\b.txt"]:
                    assert page.evaluate("""path=>{try{FMBWorkspace.normalize(path);return false}catch(e){return true}}""",path),path
                # Dialog must not overwrite an existing file on creation.
                before=read("src/main.c")
                entry("new","src/main.c",ok=False)
                expect(loc("#entry-error")).to_be_visible()
                expect(loc("#entry-dialog")).to_be_visible()
                click("#entry-cancel")
                assert read("src/main.c")==before
                assert page.evaluate(PROBE)=="outside stays untouched"
                open_file("src/main.c")
                entry("rename-entry","app/main.c",ok=False)
                expect(loc("#entry-error")).to_be_visible()
                click("#entry-cancel")
                assert "SRC42" in read("src/main.c") and "return 7" in read("app/main.c")
                # External-disk modification must not be overwritten by a stale editor.
                page.evaluate("""async()=>{let d=await (await navigator.storage.getDirectory()).getDirectoryHandle("qa-project");d=await d.getDirectoryHandle("src");let f=await d.getFileHandle("main.c");let w=await f.createWritable();await w.write("// EXTERNAL EDIT\\nint main(void){return 0;}\\n");await w.close()}""")
                loc("#code").fill("int main(void){return 99;}\n")
                click("#save")
                expect(loc("#workspace-status")).to_contain_text(re.compile("changed|modified|conflict|reload",re.I))
                assert "EXTERNAL EDIT" in read("src/main.c")
                # Restore fixture externally, then close/reopen stale buffer before subsequent tests.
                page.evaluate("""async()=>{let d=await (await navigator.storage.getDirectory()).getDirectoryHandle("qa-project");d=await d.getDirectoryHandle("src");let f=await d.getFileHandle("main.c");let w=await f.createWritable();await w.write(\'#include <stdio.h>\\nint main(void){printf("SRC42");return 0;}\\n\');await w.close()}""")
            check("Save isolation, reject path traversal/mixed separators, no overwrite on New",save_isolation_and_path_validation)
            def reload_and_reconnect():
                page.reload()
                expect(loc("#workspace-name")).to_contain_text("qa-project")
                open_file("src/deep/nested/blank.py")
                expect(loc("#code")).to_have_value('print("SAVED NESTED 8")\n')
                assert page.evaluate("window.__pickerCalls")==0,"Reload reopened picker instead of restoring real IDB handle"
                page.evaluate("""()=>{sessionStorage.setItem("qaRequirePermission","1");sessionStorage.removeItem("qaPermission")}""")
                page.reload()
                expect(loc("#reconnect-workspace")).to_be_visible()
                expect(loc("#workspace-mode")).to_have_text("Folder · permission needed")
                assert page.evaluate("window.__permissionRequests")==0,"Permission requested without a click"
                click("#reconnect-workspace")
                expect(row("src","folder")).to_be_visible()
                assert page.evaluate("window.__permissionRequests")==1
                open_file("src/deep/nested/blank.py")
                expect(loc("#code")).to_have_value('print("SAVED NESTED 8")\n')
            check("Real IndexedDB OPFS handle restore; simulated permission prompt and explicit reconnect",reload_and_reconnect)
            def rename_delete():
                open_file("src/deep/nested/blank.py")
                loc("#code").fill('print("RENAMED DIRTY")\n')
                entry("rename-entry","src/deep/nested/renamed.py")
                expect(tab("src/deep/nested/renamed.py")).to_be_visible()
                expect(tab("src/deep/nested/blank.py")).to_have_count(0)
                expect(loc("#code")).to_have_value('print("RENAMED DIRTY")\n')
                assert read("src/deep/nested/blank.py") is None
                loc("#code").press("Control+s")
                page.wait_for_function(
                    """async () => {try{let d=await (await navigator.storage.getDirectory()).getDirectoryHandle("qa-project");for(const n of ["src","deep","nested"]) d=await d.getDirectoryHandle(n);return (await (await (await d.getFileHandle("renamed.py")).getFile()).text())==='print("RENAMED DIRTY")\\n'}catch(e){if(e.name==="NotReadableError") return false; throw e}}""", timeout=10000)
                loc("#code").fill('print("UNSAVED DELETE")\n')
                before=len(dialogs)
                decisions.append(False)
                click("#delete-entry")
                assert len(dialogs)>before,"Delete lacked confirmation"
                expect(tab("src/deep/nested/renamed.py")).to_be_visible()
                assert read("src/deep/nested/renamed.py") is not None
                decisions.clear()
                click("#delete-entry")
                expect(tab("src/deep/nested/renamed.py")).to_have_count(0)
                assert read("src/deep/nested/renamed.py") is None
                assert "SRC42" in read("src/main.c")
                # Remove the empty nested directory only after confirmation.
                ensure_parents("src/deep")
                row("src/deep","folder").click()
                decisions.append(False)
                click("#delete-entry")
                expect(row("src/deep","folder")).to_be_visible()
                decisions.clear()
                click("#delete-entry")
                expect(row("src/deep","folder")).to_have_count(0)
                assert page.evaluate("""async()=>{try{let d=await (await navigator.storage.getDirectory()).getDirectoryHandle("qa-project");d=await d.getDirectoryHandle("src");await d.getDirectoryHandle("deep");return false}catch(e){return e.name==="NotFoundError"}}""")
            check("Dirty file rename tracks tab; cancel/confirm deletion no orphan tabs",rename_delete)
            def themes_and_short_layout():
                open_file("src/main.c")
                page.set_viewport_size({"width":1366,"height":620})
                for theme in ("neon","professional"):
                    page.evaluate("window.scrollTo(0,0)")
                    loc("#theme-select").scroll_into_view_if_needed()
                    loc("#theme-select").select_option(theme)
                    for control in ("header","#run","#code","#output","#ai-sidebar","#doctor"):
                        expect(loc(control)).to_be_visible()
                        b=loc(control).bounding_box()
                        assert b and b["x"]>=-1 and b["y"]>=-1 and b["x"]+b["width"]<=1367 and b["y"]+b["height"]<=621,(control,b)
                    assert page.evaluate("document.documentElement.scrollHeight <= innerHeight+1 && document.documentElement.scrollWidth <= innerWidth+1")
                    loc("#code").press("Control+Enter")
                    expect(loc("#result")).to_have_text("Passed",timeout=55000)
                    click("#ai-sidebar")
                    expect(loc("#aidialog")).to_be_visible()
                    expect(loc("#chatgpt-model")).to_be_visible()
                    click("#close-ai")
                    page.screenshot(path=str(args.screenshots/f"workspace-{theme}-1366x620.png"))
                page.set_viewport_size({"width":390,"height":844})
                if not loc("#configuration").is_visible(): click(".drawer-label")
                expect(loc("#file-list")).to_be_visible()
                open_file("src/main.c")
                assert "SRC42" in loc("#code").input_value()
                page.screenshot(path=str(args.screenshots/"workspace-mobile.png"))
                page.set_viewport_size({"width":1280,"height":800})
            check("Both themes, short layout, keyboard Run, pinned AI/Doctor and mobile",themes_and_short_layout)
            def native_close():
                click("#close-workspace")
                expect(loc("#workspace-name")).not_to_contain_text("qa-project")
                page.reload()
                expect(loc("#workspace-name")).not_to_contain_text("qa-project")
                assert page.evaluate("window.__pickerCalls")==0
                assert "SRC42" in read("src/main.c")
            check("Close forgets persistent handle, does not change selected directory",native_close)
            # Chromium real webkitdirectory selection, with a temporary fixture on
            # the test runner. Import mode must not write original disk files.
            def fallback_import():
                page.evaluate("""()=>sessionStorage.setItem("qaNoNative","1")""")
                page.reload()
                expect(loc("#workspace-mode")).to_have_text("Scratch · session only")
                assert not page.evaluate("typeof window.showDirectoryPicker === \"function\"")
                with tempfile.TemporaryDirectory(prefix="qa-studio-import-") as temp:
                    project=Path(temp)/"import-project"
                    (project/"one").mkdir(parents=True)
                    (project/"two").mkdir()
                    (project/"one"/"same.py").write_text('print("ONE")\n')
                    (project/"two"/"same.py").write_text('print("TWO")\n')
                    (project/"many").mkdir()
                    for i in range(111):
                        (project/"many"/f"f{i:03}.c").write_text(f"// {i}\n")
                    with page.expect_file_chooser() as chooser:click("#open-folder")
                    chooser.value.set_files(str(project))
                    expect(loc("#workspace-name")).to_contain_text("import-project")
                    expect(loc("#workspace-mode")).to_have_text("Imported copy · session only")
                    open_file("one/same.py")
                    expect(loc("#code")).to_have_value('print("ONE")\n')
                    open_file("two/same.py")
                    expect(loc("#code")).to_have_value('print("TWO")\n')
                    ensure_parents("many/f110.c")
                    expect(loc('.file-row[data-path^="many/f"]')).to_have_count(111)
                    loc("#code").fill('print("COPY ONLY")\n')
                    with page.expect_download() as event:click("#save")
                    assert event.value.suggested_filename=="same.py"
                    assert event.value.path().read_text()=='print("COPY ONLY")\n'
                    assert (project/"two"/"same.py").read_text()=='print("TWO")\n'
                    entry("new-folder","scratch")
                    entry("new","scratch/empty.py")
                    expect(loc("#code")).to_have_value("")
                    assert not (project/"scratch").exists()
                    # Folder rename in imported memory preserves child path and tab.
                    open_file("two/same.py")
                    row("two","folder").click()
                    entry("rename-entry","renamed-two")
                    expect(tab("renamed-two/same.py")).to_be_visible()
                    expect(tab("two/same.py")).to_have_count(0)
                    assert (project/"two"/"same.py").read_text()=='print("TWO")\n'
            check("Directory import 111 files + nested duplicates; download copy, originals untouched",fallback_import)
            def blank_workspace():
                click("#new-workspace")
                expect(loc("#workspace-name")).not_to_contain_text("import-project")
                expect(loc("#file-list")).not_to_contain_text("same.py")
                click("#new")
                expect(loc("#code")).to_have_value("")
            check("New blank workspace and blank scratch buffer",blank_workspace)
            def clean():
                assert not errors,errors
                assert not unexpected,unexpected
            check("No uncaught page errors or missing server assets",clean)
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
    print("\nWORKSPACE QA SUMMARY")
    for status,name in results: print(status,name)
    passed=sum(status=="PASS" for status,_ in results)
    print(f"{passed}/{len(results)} workspace browser groups passed")
    print("Native OS picker and actual external-file permission flows NOT tested; OPFS handle IO and IDB serialization are real.")
    return 0 if passed==len(results) else 1
if __name__=="__main__":
    raise SystemExit(main())

