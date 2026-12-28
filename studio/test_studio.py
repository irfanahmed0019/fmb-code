import json, threading, unittest, urllib.request, urllib.error, time, tempfile, subprocess, http.client, io
from pathlib import Path
from unittest.mock import patch
import studio

class StudioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s=studio.StudioServer(("127.0.0.1",0))
        cls.thread=threading.Thread(target=cls.s.serve_forever,daemon=True);cls.thread.start()
    @classmethod
    def tearDownClass(cls):
        cls.s.runner.stop();cls.s.shutdown();cls.s.server_close()
    def request(self,path,body=None,auth=True):
        headers={}
        if body is not None: headers={"Content-Type":"application/json","Origin":self.s.origin,"X-Studio-Token":self.s.token if auth else "wrong"}
        req=urllib.request.Request(self.s.origin+path,data=json.dumps(body).encode() if body is not None else None,headers=headers)
        try:
            with urllib.request.urlopen(req,timeout=55) as r:
                content=r.read();return r.status, json.loads(content) if r.headers.get("Content-Type")=="application/json" else content.decode()
        except urllib.error.HTTPError as r:return r.code,json.loads(r.read())
    def payload(self,**kw):return {"mode":"run","filename":"demo.c","code":"#include <stdio.h>\nint main(void){printf(\"Answer: %d\\n\", 2+3*4);return 0;}","stdin":"","safe":False,"gcc":False,"distro":"Debian",**kw}
    def test_main_page(self):
        stat,body=self.request("/");self.assertEqual(stat,200);self.assertIn(self.s.token,body);self.assertIn("Ask ChatGPT",body)
    def test_assets(self):
        self.assertEqual(self.request("/app.js")[0],200);self.assertEqual(self.request("/workspace.js")[0],200);self.assertEqual(self.request("/style.css")[0],200)
    def test_bad_token(self):self.assertEqual(self.request("/api/run",self.payload(),False)[0],403)
    def test_c_run(self):
        status,res=self.request("/api/run",self.payload());self.assertEqual(status,200);self.assertEqual(res["exit"],0);self.assertIn("Answer: 14",res["output"])
    def test_c_check(self):
        status,res=self.request("/api/run",self.payload(mode="check",code="int main(){ int x=2 return 0; }"));self.assertEqual(status,200);self.assertNotEqual(res["exit"],0);self.assertIn("Missing ';'",res["output"])
    def test_tokens(self):
        status,res=self.request("/api/run",self.payload(mode="tokens"));self.assertEqual(res["exit"],0);self.assertIn("Keyword",res["output"])
    def test_python_input(self):
        status,res=self.request("/api/run",self.payload(filename="demo.py",code="print(input().upper())",stdin="hello\n"));self.assertEqual(res["exit"],0);self.assertIn("HELLO",res["output"])
    def test_cpp(self):
        status,res=self.request("/api/run",self.payload(filename="demo.cpp",code="#include <iostream>\nint main(){std::cout<<42;}"));self.assertEqual(res["exit"],0);self.assertIn("42",res["output"])
    def test_java(self):
        status,res=self.request("/api/run",self.payload(filename="Main.java",code="public class Main{public static void main(String[] args){System.out.println(42);}}"));self.assertEqual(res["exit"],0);self.assertIn("42",res["output"])
    def test_gcc(self):
        status,res=self.request("/api/run",self.payload(gcc=True,code="#include <stdio.h>\nint main(){printf(\"%0.1f\\n\",2.5);}"));self.assertEqual(res["exit"],0);self.assertIn("2.5",res["output"])
    def test_invalid_path(self):self.assertEqual(self.request("/api/run",self.payload(filename="../test.c"))[0],400)
    def test_invalid_flags(self):self.assertEqual(self.request("/api/run",self.payload(gcc=True,safe=True))[0],400)
    def test_bad_distro(self):self.assertEqual(self.request("/api/run",self.payload(distro=";rm -rf"))[0],400)
    def test_doctor(self):
        stat,res=self.request("/api/run",self.payload(mode="doctor"));self.assertEqual(stat,200);self.assertIn("FMB 0.9.0",res["output"])
    def test_stop(self):
        t=threading.Thread(target=lambda:self.request("/api/run",self.payload(filename="demo.py",code="import time\ntime.sleep(30)")));t.start()
        for _ in range(100):
            if self.s.runner.proc:break
            time.sleep(.03)
        self.assertTrue(self.request("/api/stop",{})[1]["stopped"]);t.join(timeout=10);self.assertFalse(t.is_alive())
    def test_bridge_script_locally(self):
        with tempfile.TemporaryDirectory(prefix="studio bridge ") as d:
            p=Path(d)/"demo.c";p.write_text("int main(void){return 0;}")
            result=subprocess.run(["bash","-c",studio.BRIDGE,"fmb-studio",str(p),str(studio.ENGINE),"run","0","0"],capture_output=True,timeout=45)
            self.assertEqual(result.returncode,0,result.stderr)
    def test_output_limit(self):
        stat,res=self.request("/api/run",self.payload(filename="demo.py",code="print('a'*200000)"))
        self.assertEqual(res["exit"],0);self.assertIn("[Output truncated",res["output"]);self.assertLess(len(res["output"]),100000)
    def test_wsl_arguments(self):
        with patch("studio.shutil.which",return_value="wsl.exe"),patch("studio.linux_path",side_effect=["/mnt/c/a b/test.c","/mnt/c/fmb/engine/fmb"]):
            cmd=studio.command(Path("test.c"),"run",True,False,"Debian",windows=True)
        self.assertEqual(cmd[:4],["wsl.exe","--distribution","Debian","--exec"]);self.assertEqual(cmd[-4:],["/mnt/c/fmb/engine/fmb","run","1","0"])
        self.assertIn("/mnt/c/a b/test.c",cmd)
    def test_favicon(self):
        self.assertEqual(self.request("/favicon.svg")[0],200)
    def test_loader_error_guidance(self):
        text,status=studio.classify_result("fmb: version `GLIBC_2.39' not found",127,"run","demo.c",False)
        self.assertEqual(status,"Incompatible engine");self.assertIn("--engine PATH",text)
    def test_glibc_warning_does_not_override_exit_or_signal(self):
        warning="/tmp/studio43/windows-studio/engine/fmb: /lib/x86_64-linux-gnu/libc.so.6: weak version 'GLIBC_2.39' not found (required by /tmp/studio43/windows-studio/engine/fmb)"
        text,status=studio.classify_result(warning+"\n42",0,"run","demo.c",False)
        self.assertEqual(status,"Passed");self.assertEqual(text,warning+"\n42")
        text,status=studio.classify_result(warning,1,"run","demo.c",False)
        self.assertEqual(status,"Exit 1");self.assertEqual(text,warning)
        text,status=studio.classify_result(warning+"\n  Message : Program terminated by signal\n  Explanation : The operating system reported SIGSEGV (signal 11).",139,"run","demo.cpp",False)
        self.assertEqual(status,"Signal SIGSEGV");self.assertNotIn("incompatible Linux FMB binary",text)
        text,status=studio.classify_result(warning,127,"run","demo.cpp",False)
        self.assertEqual(status,"Exit 127");self.assertEqual(text,warning)
    def test_strong_and_weak_loader_lines_together(self):
        weak="/tmp/studio43/windows-studio/engine/fmb: /lib/x86_64-linux-gnu/libc.so.6: weak version 'GLIBC_2.39' not found (required by /tmp/studio43/windows-studio/engine/fmb)"
        strong=weak.replace("weak version","version")
        text,status=studio.classify_result(weak+"\n"+strong,1,"run","demo.c",False)
        self.assertEqual(status,"Incompatible engine")
        text,status=studio.classify_result(weak,1,"run","demo.c",False)
        self.assertEqual(status,"Exit 1");self.assertEqual(text,weak)
        text,status=studio.classify_result(strong,0,"run","demo.c",False)
        self.assertEqual(status,"Passed");self.assertEqual(text,strong)
        signaled="  Message : Program terminated by signal\n  Explanation : The operating system reported SIGSEGV (signal 11)."
        text,status=studio.classify_result(strong+"\n"+signaled,139,"run","demo.cpp",False)
        self.assertEqual(status,"Signal SIGSEGV")
    def test_actual_loader_startup_failures(self):
        for diagnostic,code in (
            ("/tmp/fmb: /lib/x86_64-linux-gnu/libc.so.6: version `GLIBC_2.39' not found (required by /tmp/fmb)",127),
            ("/tmp/studio43/windows-studio/engine/fmb: /lib/x86_64-linux-gnu/libc.so.6: version 'GLIBC_2.39' not found (required by /tmp/studio43/windows-studio/engine/fmb)",1),
            ("timeout: failed to run command './fmb': Exec format error",126),
            ("timeout: failed to run command './fmb': No such file or directory",127),
            ("bash: ./fmb: cannot execute: required file not found",127),
            ("bash: ./fmb: cannot execute binary file: Exec format error",126),
        ):
            with self.subTest(diagnostic=diagnostic):
                text,status=studio.classify_result(diagnostic,code,"run","demo.c",False)
                self.assertEqual(status,"Incompatible engine");self.assertIn("--engine PATH",text)
        text,status=studio.classify_result("fmb: version `GLIBC_2.39' not found",0,"run","demo.c",False)
        self.assertEqual(status,"Passed")
    def test_doctor_optional(self):
        text,status=studio.classify_result("  OK  as GNU assembler\n  OK  ld GNU linker\n  --  rustc Install rustc",1,"doctor","demo.c",False)
        self.assertEqual(status,"Optional tools missing");self.assertIn("rustc",text)
    def test_doctor_core(self):
        _,status=studio.classify_result("  -- as Missing\n  OK ld Found",1,"doctor","demo.c",False)
        self.assertEqual(status,"Core tools missing")
    def test_rust_missing_explanation(self):
        text,status=studio.classify_result("Cannot find rustc in PATH.",1,"check","demo.rs",False)
        self.assertEqual(status,"Rust toolchain missing");self.assertIn("rustc --version",text)
    def test_gcc_failure_explanation(self):
        text,status=studio.classify_result("GCC mode runs without FMB loop and arithmetic guards.",1,"run","demo.c",True)
        self.assertEqual(status,"Exit 1");self.assertIn("not a confirmed signal number",text)
    def test_alternate_engine(self):
        cmd=studio.command(Path("test.c"),"doctor",False,False,"Debian",windows=False,engine=Path("/custom/fmb"))
        self.assertEqual(cmd,["/custom/fmb","--doctor"])
    def test_native_stdin_warning(self):
        stat,res=self.request("/api/run",self.payload(stdin="1\n"))
        self.assertEqual(stat,200);self.assertIn("does not support scanf/stdin",res["output"])
    def test_engine_signal_diagnostic_is_preserved(self):
        report="  Message    : Program terminated by signal\n  Explanation : The operating system reported SIGSEGV (signal 11)."
        text,status=studio.classify_result(report,139,"run","main.cpp",False)
        self.assertEqual(text,report)
        self.assertEqual(status,"Signal SIGSEGV")
        _,status=studio.classify_result(report,1,"run","main.cpp",False)
        self.assertEqual(status,"Exit 1")
        text,status=studio.classify_result("",139,"run","main.cpp",False)
        self.assertEqual(status,"Exit 139")
        self.assertNotIn("SIGSEGV",text)
    def test_cpp_runtime_failure(self):
        text,status=studio.classify_result("",139,"run","main.cpp",False)
        self.assertIn("C++ runtime failed",text)
        self.assertEqual(status,"Exit 139")
    def test_preflight_names(self):
        with patch("studio.shutil.which",return_value=None):
            with self.assertRaisesRegex(RuntimeError,"as, ld"):
                studio.command(Path("demo.c"),"run",False,False,"Debian",windows=False)
    def test_reserved_names(self):
        for filename in ["CON.c","NUL.py","lpt1.rs","Aux.java"]:
            self.assertEqual(self.request("/api/run",self.payload(filename=filename))[0],400)
    def test_tokens_ignore_gcc(self):
        stat,res=self.request("/api/run",self.payload(mode="tokens",gcc=True))
        self.assertEqual(stat,200);self.assertIn("Keyword",res["output"])
    def test_stop_idle(self):
        self.assertFalse(self.request("/api/stop",{})[1]["stopped"])
    def test_query_routes(self):
        self.assertEqual(self.request("/index.html?x=1")[0],200)
        self.assertEqual(self.request("/style.css?v=3")[0],200)
        self.assertEqual(self.request("/api/stop?x=1",{})[0],200)
    def raw(self,body,headers,path="/api/stop"):
        conn=http.client.HTTPConnection("127.0.0.1",self.s.server_port,timeout=12)
        try:
            conn.request("POST",path,body=body,headers={"Origin":self.s.origin,"X-Studio-Token":self.s.token,**headers})
            response=conn.getresponse();return response.status,json.loads(response.read())
        finally:conn.close()
    def test_non_ascii_token(self):
        self.assertEqual(self.raw("{}",{"X-Studio-Token":"é"})[0],403)
    def test_bad_json(self):
        status,body=self.raw("[",{});self.assertEqual(status,400);self.assertEqual(body["error"],"Malformed JSON request.")
    def test_bad_content_length(self):
        self.assertEqual(self.raw("",{"Content-Length":"oops"})[0],400)
    def test_chunked_rejected(self):
        self.assertEqual(self.raw("{}",{"Transfer-Encoding":"chunked"})[0],400)
    def test_wsl_timeout_and_distro(self):
        with patch("studio.subprocess.run",side_effect=subprocess.TimeoutExpired("wsl",30)):
            with self.assertRaisesRegex(RuntimeError,"wsl -l -v"):
                studio.linux_path("C:/demo.c","Debian")
        with patch("studio.subprocess.run",return_value=subprocess.CompletedProcess([],1,b"",b"Error")):
            with self.assertRaisesRegex(RuntimeError,"wsl -l -v"):
                studio.linux_path("C:/demo.c","Wrong")
    def test_remote_cooldown(self):
        runner=studio.Runner();runner.cooldown_until=time.monotonic()+30
        with self.assertRaisesRegex(studio.InputError,"WSL stop is best effort"):
            runner.run(self.payload())
    def test_disconnect(self):
        handler=object.__new__(studio.Handler)
        handler.send_response=lambda *args:None;handler.send_header=lambda *args:None
        handler.end_headers=lambda:None
        class Broken:
            def write(self,_):raise BrokenPipeError()
        handler.wfile=Broken()
        handler.respond(200,{"ok":True})
if __name__=="__main__":unittest.main(verbosity=2)


