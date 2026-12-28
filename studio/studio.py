"""FMB Studio: local-only editor and runner. Requires Python 3.10+."""
from __future__ import annotations
import argparse, hmac, json, os, re, secrets, shutil, signal, subprocess, sys
import tempfile, threading, time, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from ai_api import ask, AskError
from siwc import SIWCManager, SIWCError

ROOT = Path(__file__).resolve().parent
ENGINE = ROOT / "engine" / "fmb"
EXTENSIONS = {".c", ".py", ".rs", ".java", ".cpp", ".cc", ".cxx", ".C"}
MAX_BODY = 512 * 1024
MAX_OUTPUT = 96 * 1024
MAX_RUN = 45
# Constant shell text only. User-controlled source text and paths are data, not shell code.
BRIDGE = r"""
set -eu
source="$1"; engine="$2"; mode="$3"; safe="$4"; gcc="$5"
d=$(mktemp -d -t fmb-studio.XXXXXXXX)
trap 'rm -rf -- "$d"' EXIT
cp -- "$engine" "$d/fmb"; chmod 700 "$d/fmb"; cd -- "$d"
export NO_COLOR=1
if [ "$mode" = doctor ]; then timeout --kill-after=2s 38s ./fmb --doctor; exit $?; fi
name=$(basename -- "$source")
if [ "$mode" = run ] && [ "${name##*.}" = c ] && [ "$gcc" = 0 ]; then
  missing=""
  for tool in as ld; do command -v "$tool" >/dev/null 2>&1 || missing="$missing $tool"; done
  if [ -n "$missing" ]; then printf 'Studio preflight: missing native C tool(s):%s. Install binutils in WSL.\n' "$missing"; exit 127; fi
fi
cp -- "$source" "$d/$name"
set -- 
if [ "$safe" = 1 ]; then set -- "$@" --safe; fi
if [ "$gcc" = 1 ]; then set -- "$@" --gcc; fi
case "$mode" in
  run) set -- "$@" --run --timeout 15;;
  check) set -- "$@" --check;;
  tokens) set -- "$@" --tokens;;
  *) exit 2;;
esac
# Time-limit the full invocation, including toolchain startup.
timeout --kill-after=2s 38s ./fmb "$@" "$name"
"""
class InputError(ValueError): pass

def is_reserved(filename):
    return bool(re.fullmatch(r"(?i:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])",filename.split(".")[0]))

def validate(payload):
    if not isinstance(payload, dict): raise InputError("Expected a JSON object.")
    mode=payload.get("mode")
    if mode not in ("run","check","tokens","doctor"): raise InputError("Invalid action.")
    filename=payload.get("filename","demo.c")
    if not isinstance(filename,str) or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,94}",filename) or Path(filename).suffix not in EXTENSIONS:
        raise InputError("Use a simple single-file name ending in .c, .py, .rs, .java or .cpp.")
    if is_reserved(filename): raise InputError("Reserved Windows device name. Choose a different file name.")
    source=payload.get("code",""); stdin=payload.get("stdin","")
    if not isinstance(source,str) or len(source.encode())>200_000: raise InputError("Source must be text under 200 KB.")
    if not isinstance(stdin,str) or len(stdin.encode())>64_000: raise InputError("Input must be text under 64 KB.")
    safe=payload.get("safe",False); gcc=payload.get("gcc",False)
    if type(safe) is not bool or type(gcc) is not bool: raise InputError("Invalid compiler flags.")
    if mode in ("tokens","doctor"): gcc=False
    if gcc and (Path(filename).suffix!=".c" or safe): raise InputError("GCC mode is C-only; turn off Safe mode and use Check or Run.")
    distro=payload.get("distro","Debian")
    if not isinstance(distro,str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ._-]{0,63}",distro):
        raise InputError("Enter a valid WSL distribution name.")
    return filename,source,stdin,mode,safe,gcc,distro

def linux_path(win_path, distro):
    try:
        result=subprocess.run(["wsl.exe","--distribution",distro,"--exec","wslpath","-a","-u",str(win_path)],capture_output=True,timeout=30)
    except subprocess.TimeoutExpired:
        raise RuntimeError("WSL startup timed out after 30 seconds. Start your distro manually, then retry. Use 'wsl -l -v' in PowerShell to check the distro name and status.") from None
    path=result.stdout.decode("utf-8-sig",errors="replace").strip()
    if result.returncode or not path.startswith("/"):
        raise RuntimeError("WSL path conversion failed. Run 'wsl -l -v' in PowerShell, select the exact installed distro name, and finish its initial setup.")
    return path

def command(source:Path, mode, safe, gcc, distro, windows=None, engine=None):
    engine=ENGINE if engine is None else engine
    windows = os.name=="nt" if windows is None else windows
    if windows:
        if not shutil.which("wsl.exe"): raise RuntimeError("WSL is missing. In Administrator PowerShell, run: wsl --install -d Debian")
        src=linux_path(source,distro); eng=linux_path(engine,distro)
        return ["wsl.exe","--distribution",distro,"--exec","bash","-c",BRIDGE,"fmb-studio",src,eng,mode,str(int(safe)),str(int(gcc))]
    if mode=="doctor": return [str(engine),"--doctor"]
    if mode=="run" and source.suffix==".c" and not gcc:
        missing=[tool for tool in ("as","ld") if not shutil.which(tool)]
        if missing: raise RuntimeError("Studio preflight: missing native C tool(s): "+", ".join(missing)+". Install binutils.")
    args=[str(engine)]
    if safe: args.append("--safe")
    if gcc: args.append("--gcc")
    args += {"run":["--run","--timeout","15"],"check":["--check"],"tokens":["--tokens"]}[mode]
    if shutil.which("timeout"): args=["timeout","--kill-after=2s","38s",*args]
    return args+[str(source)]

def classify_result(text, code, mode, filename, gcc, stopped=False):
    """Keep the engine exit code, but explain common host and toolchain failures."""
    if stopped: return text,"Stopped"
    if code==124: return text,"Timed out"
    # glibc's "weak version ... not found" is nonfatal; match the strong
    # version diagnostic only. The loader may exit 1 or 127 depending on the
    # host. Do not override successful runs, timeouts or confirmed signals.
    strong_loader = re.search(
        r"(?im)^[^\n:]+:[ \t]*(?:[^\n:]+:[ \t]*)?version[ \t]+[`'\"]GLIBC_[0-9.]+[`'\"][ \t]+not found(?:[ \t]+\(required by [^\n]+\))?[ \t]*$",
        text)
    startup_error = re.search(
        r"(?im)^[^\n]*?(?:cannot execute: required file not found|cannot execute binary file: Exec format error|failed to run command[^\n]*(?:Exec format error|No such file or directory))[ \t]*$",
        text)
    if (0<code<128 and strong_loader) or (code in (1,126,127) and startup_error):
        text+="\n[Studio: incompatible Linux FMB binary. The bundled x86-64 engine requires glibc 2.39+. Use Debian 13 x86-64 (inside WSL on Windows), or build FMB v0.9.0 from source on your target Linux distro and launch Studio with --engine PATH. See README.]"
        return text,"Incompatible engine"
    if "Studio preflight: missing native C tool(s)" in text:return text,"Core tools missing"
    if mode=="doctor":
        rows=re.findall(r"^\s*(OK|--)\s+(\S+)",text,re.M)
        if rows:
            missing=[name for kind,name in rows if kind=="--"]
            essential={"as","ld"}
            if missing and essential.intersection(missing):
                text+="\n[Studio: native C assembler/linker missing. Install binutils. Other languages depend on their own tools.]"
                return text,"Core tools missing"
            if missing:
                text+="\n[Studio: optional tools missing: "+", ".join(missing)+". Install only the tools required by the languages/modes you use. Available modes can still work.]"
                return text,"Optional tools missing"
        return text,"Passed" if code==0 else "Doctor failed"
    if Path(filename).suffix==".rs" and re.search(r"(?:rustc.*(?:missing|not found|No such file|Permission denied)|(?:cannot find|No such file|Permission denied).*rustc|Toolchain missing)",text,re.I):
        missing=bool(re.search(r"Toolchain missing|Cannot find|not found|No such file",text,re.I))
        text+="\n[Studio: rustc "+("is missing" if missing else "is unavailable or not executable")+" in the selected Linux/WSL PATH. Install rustc, verify with rustc --version, and ensure it is executable.]"
        return text,"Rust toolchain missing" if missing else "Rust toolchain unavailable"
    # The patched engine provides a structured signal diagnostic. Preserve it
    # rather than appending a contradictory generic C++ warning.
    if mode=="run" and code>=128:
        reported=re.search(r"(?m)^\s*Message\s*:\s*Program terminated by signal\s*\n\s*Explanation\s*:\s*The operating system reported (SIG[A-Z0-9]+) \(signal (\d+)\)",text)
        if reported and code==128+int(reported.group(2)):
            return text,f"Signal {reported.group(1)}"
    if mode=="run" and Path(filename).suffix in {".cpp",".cc",".cxx",".C"} and code!=0 and (code<0 or code>=128 or not text.strip() or re.search(r"terminate called|uncaught|segmentation fault",text,re.I)):
        text+="\n[Studio: C++ runtime failed. A signal, uncaught exception or explicit nonzero exit is possible. Check exception handling, pointer/array bounds and program output. The exact cause is not confirmed.]"
    if mode=="run" and gcc and code!=0 and (re.search(r"GCC mode runs",text) or code<0 or code>=128):
        text+="\n[Studio: GCC-mode program exited unsuccessfully. A crash/signal or explicit nonzero exit is possible; check runtime output and rerun under a debugger if needed. FMB may collapse a child exit/signal into exit 1; this is not a confirmed signal number.]"
    return text,"Passed" if code==0 else f"Exit {code}"

class Runner:
    def __init__(self,engine=None):
        self.engine=ENGINE if engine is None else Path(engine).resolve()
        self.lock=threading.Lock(); self.proc=None; self.busy=False; self.cancel=False; self.cooldown_until=0
    def stop(self):
        with self.lock:
            if not self.busy: return False
            self.cancel=True
            p=self.proc
            if p and p.poll() is None and os.name=="nt": self.cooldown_until=max(self.cooldown_until,time.monotonic()+45)
        if p and p.poll() is None:self.kill(p)
        return True
    @staticmethod
    def kill(p):
        try:
            if os.name=="nt": p.kill()  # WSL's inner timeout bounds remaining work.
            else: os.killpg(p.pid,signal.SIGKILL)
        except (OSError, ProcessLookupError): pass
    def run(self,payload):
        filename,source,stdin,mode,safe,gcc,distro=validate(payload)
        if not self.engine.is_file(): raise RuntimeError("FMB engine not found. Use --engine PATH to select a compatible FMB binary.")
        with self.lock:
            if self.busy: raise InputError("Another command is running. Stop it or wait.")
            remaining=self.cooldown_until-time.monotonic()
            if remaining>0: raise InputError(f"WSL stop is best effort; wait {int(remaining)+1} seconds for the remote deadline, then retry.")
            self.busy=True; self.cancel=False
        start=time.monotonic(); data=bytearray(); truncated=False
        try:
            with tempfile.TemporaryDirectory(prefix="fmb-studio-") as d:
                path=Path(d)/filename; path.write_text(source,encoding="utf-8")
                cmd=command(path,mode,safe,gcc,distro,engine=self.engine)
                env=os.environ.copy(); env["NO_COLOR"]="1"
                opts={"creationflags":subprocess.CREATE_NO_WINDOW} if os.name=="nt" else {"start_new_session":True}
                with self.lock:
                    if self.cancel: return {"output":"Stopped before launch.","exit":130,"elapsed":0,"stopped":True}
                    p=subprocess.Popen(cmd, cwd=d, stdin=subprocess.PIPE, stdout=subprocess.PIPE,stderr=subprocess.STDOUT,env=env, **opts)
                    self.proc=p
                def drain():
                    nonlocal truncated
                    try:
                        with p.stdout as pipe:
                            while True:
                                chunk=pipe.read(4096)
                                if not chunk: break
                                room=MAX_OUTPUT-len(data); data.extend(chunk[:max(0,room)])
                                if len(chunk)>room: truncated=True
                    except OSError: pass
                def feed():
                    try:
                        with p.stdin as pipe: pipe.write(stdin.encode())
                    except (BrokenPipeError,OSError): pass
                reader=threading.Thread(target=drain,daemon=True);reader.start()
                threading.Thread(target=feed,daemon=True).start()
                try: code=p.wait(timeout=MAX_RUN)
                except subprocess.TimeoutExpired:
                    if os.name=="nt":
                        with self.lock:self.cooldown_until=max(self.cooldown_until,time.monotonic()+45)
                    self.kill(p); p.wait(); code=124
                reader.join(timeout=3)
                with self.lock: stopped=self.cancel
                text=data.decode("utf-8",errors="replace")
                text=re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]","",text).replace(str(path),filename)
                if truncated: text+="\n[Output truncated at 96 KB.]"
                if stopped: text+="\n[Stop requested.]"+(" WSL may still be ending; wait up to 45s before restarting." if os.name=="nt" else "")
                if code==124: text+="\n[Time limit reached.]"
                text,status=classify_result(text,code,mode,filename,gcc,stopped)
                if mode=="run" and Path(filename).suffix==".c" and not gcc and (stdin or re.search(r"\bscanf\s*\(",source)):
                    text+="\n[Studio: native FMB C does not support scanf/stdin; use GCC compatibility for standard C input.]";
                return {"output":text,"status":status,"exit":130 if stopped else code,"elapsed":round(time.monotonic()-start,3),"stopped":stopped}
        finally:
            with self.lock: self.proc=None; self.busy=False; self.cancel=False

class StudioServer(ThreadingHTTPServer):
    daemon_threads=True
    def __init__(self,address,engine=None,siwc=None):
        super().__init__(address,Handler); self.token=secrets.token_urlsafe(32); self.runner=Runner(engine)
        self.siwc=siwc if siwc is not None else SIWCManager()
        self.origin=f"http://127.0.0.1:{self.server_port}"
    def server_close(self):
        self.siwc.close()
        super().server_close()
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*_): pass
    def respond(self,status,data,mime="application/json"):
        if mime=="application/json": data=json.dumps(data).encode()
        self.send_response(status); self.send_header("Content-Type",mime); self.send_header("Content-Length",str(len(data)))
        self.send_header("Cache-Control","no-store");self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Content-Security-Policy","default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        try:
            self.end_headers(); self.wfile.write(data)
        except (BrokenPipeError,ConnectionResetError): pass
    def do_GET(self):
        if self.headers.get("Host")!=f"127.0.0.1:{self.server.server_port}": return self.respond(403,{"error":"Use the exact Studio URL printed in the terminal: "+self.server.origin+". localhost and other host names are not accepted."})
        try:path=urlsplit(self.path).path
        except ValueError:return self.respond(400,{"error":"Invalid request path."})
        if path in ("/","/index.html"):
            html=(ROOT/"web/index.html").read_text().replace("__TOKEN__",self.server.token)
            return self.respond(200,html.encode(),"text/html; charset=utf-8")
        assets={"/style.css":("style.css","text/css"),"/app.js":("app.js","application/javascript"),"/workspace.js":("workspace.js","application/javascript"),"/favicon.svg":("favicon.svg","image/svg+xml"),"/favicon.ico":("favicon.svg","image/svg+xml")}
        if path in assets:
            f,mime=assets[path];return self.respond(200,(ROOT/"web"/f).read_bytes(),mime)
        return self.respond(404,{"error":"Not found."})
    def do_POST(self):
        supplied=self.headers.get("X-Studio-Token","")
        if self.headers.get("Host")!=f"127.0.0.1:{self.server.server_port}" or self.headers.get("Origin")!=self.server.origin or not hmac.compare_digest(supplied.encode("utf-8"),self.server.token.encode("ascii")):
            return self.respond(403,{"error":"Unauthorized local request. Reopen the exact Studio URL from the terminal."})
        try:
            sizes=self.headers.get_all("Content-Length",[])
            if self.headers.get("Transfer-Encoding") or len(sizes)!=1 or not re.fullmatch(r"[0-9]{1,10}",sizes[0]):
                return self.respond(400,{"error":"Invalid request framing."})
            size=int(sizes[0])
            if size>MAX_BODY: return self.respond(413,{"error":"Request too large."})
            self.connection.settimeout(10)
            data=self.rfile.read(size)
            if len(data)!=size: return self.respond(400,{"error":"Invalid request body."})
            try: payload=json.loads(data)
            except (ValueError,UnicodeError): return self.respond(400,{"error":"Malformed JSON request."})
            path=urlsplit(self.path).path
            if path=="/api/ask": return self.respond(200,ask(payload))
            if path.startswith("/api/chatgpt/"):
                if not isinstance(payload,dict): return self.respond(400,{"error":"Expected a JSON object."})
                siwc=self.server.siwc
                if path=="/api/chatgpt/connect": return self.respond(200,siwc.connect(payload.get("client_id")))
                if path=="/api/chatgpt/status": return self.respond(200,siwc.status())
                if path=="/api/chatgpt/models": return self.respond(200,{"models":siwc.models()})
                if path=="/api/chatgpt/disconnect": return self.respond(200,siwc.disconnect())
                if path=="/api/chatgpt/ask": return self.respond(200,{"answer":siwc.ask(payload.get("model"),payload.get("prompt"))})
            if path=="/api/run": return self.respond(200,self.server.runner.run(payload))
            if path=="/api/stop": return self.respond(200,{"stopped":self.server.runner.stop()})
            return self.respond(404,{"error":"Not found."})
        except SIWCError as e: return self.respond(e.status_code,{"error":str(e)})
        except AskError as e: return self.respond(e.status,{"error":str(e)})
        except InputError as e: return self.respond(400,{"error":str(e)})
        except (TimeoutError,ValueError,UnicodeError): return self.respond(400,{"error":"Invalid request."})
        except (OSError,RuntimeError,subprocess.SubprocessError) as e: return self.respond(500,{"error":str(e)})
def main():
    ap=argparse.ArgumentParser();ap.add_argument("--port",type=int,default=0);ap.add_argument("--no-browser",action="store_true");ap.add_argument("--engine",type=Path,default=ENGINE,help="Trusted, compatible Linux FMB executable (host path)");a=ap.parse_args()
    server=StudioServer(("127.0.0.1",a.port),a.engine); print("FMB Studio:",server.origin,flush=True)
    print("Only run trusted source. Press Ctrl+C to stop the server.",flush=True)
    if not a.no_browser: threading.Timer(.2,lambda:webbrowser.open(server.origin)).start()
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally:server.runner.stop();server.server_close()
if __name__=="__main__": main()


