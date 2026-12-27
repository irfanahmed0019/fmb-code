"use strict";
const $=id=>document.getElementById(id), code=$("code"), output=$("output"), lang=$("lang"), token=document.querySelector('meta[name="studio-token"]').content;
const samples={c:['demo.c','#include <stdio.h>\n\nint main(void) {\n    int age = 20;\n    printf("Age: %d\\n", age);\n    return 0;\n}\n'],py:['demo.py','for i in range(1, 7):\n    print(i)\n'],rs:['demo.rs','fn main() {\n    println!("Hello from Rust!");\n}\n'],java:['Main.java','public class Main {\n    public static void main(String[] args) {\n        System.out.println("Hello from Java!");\n    }\n}\n'],cpp:['demo.cpp','#include <iostream>\nint main() {\n    std::cout << "Hello from C++!" << std::endl;\n    return 0;\n}\n']};
let running=false,lastOutput="",dirty=false;
document.body?.classList.add("js-enabled");
function extensionLanguage(name){const ext=name.split(".").at(-1);return ["cc","cxx","C"].includes(ext)?"cpp":(ext in samples?ext:null);}
function validFilename(name){return /^[A-Za-z0-9_][A-Za-z0-9_.-]{0,94}$/.test(name)&&!!extensionLanguage(name)&&name.includes(".")&&!/^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])$/i.test(name.split(".")[0]);}
function syncFilename(){const key=extensionLanguage($("filename").value);if(key)lang.value=key;syncGcc();}
function syncGcc(){const allowed=extensionLanguage($("filename").value)==="c";$("gcc").disabled=running||!allowed;if(!allowed)$("gcc").checked=false;}
function resultStatus(label,kind="neutral"){$("result").textContent=label;$("result").className="status status-"+kind;}

const escape=s=>s.replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;");
function highlight(){const text=code.value;const large=text.length>40000;code.classList?.toggle("plain-code",large);if(large){$("highlight").innerHTML="";}else{const re=/(\/\/[^\n]*|\/\*[\s\S]*?\*\/|#[^\n]*|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\b(?:int|float|double|char|void|if|else|for|while|return|break|continue|const|class|public|static|fn|let|mut|def|import|from|range|print|include|struct|bool|using|namespace|new|try|except|async|await)\b|\b\d+(?:\.\d+)?\b)/g;let last=0,html="";for(const m of text.matchAll(re)){html+=escape(text.slice(last,m.index));const t=m[0];let cls=t.startsWith("//")||t.startsWith("/*")||t.startsWith("#")?"comment":t.startsWith('"')||t.startsWith("'")?"str":/^[0-9]/.test(t)?"num":"kw";html+='<span class="'+cls+'">'+escape(t)+'</span>';last=m.index+t.length;}html+=escape(text.slice(last))+"\n";$("highlight").innerHTML=html;}$("lines").textContent=Array.from({length:Math.min(20000,text.split("\n").length)},(_,i)=>i+1).join("\n");scroll();cursor();$("tabname").textContent=(dirty?"● ":"")+($("filename").value||"untitled");}
function cursor(){const before=code.value.slice(0,code.selectionStart).split("\n");$("cursor").textContent="Ln "+before.length+" · Col "+(before.at(-1).length+1);}
function scroll(){$("highlight").scrollTop=code.scrollTop;$("highlight").scrollLeft=code.scrollLeft;$("lines").scrollTop=code.scrollTop;}
function fresh(){if(dirty&&!confirm("Replace the current unsaved code?"))return false;const [name,s]=samples[lang.value];$("filename").value=name;code.value=s;dirty=false;lastOutput="";syncGcc();highlight();return true}
function setBusy(b){running=b;for(const id of ["run","check","tokens","doctor","new","open","lang","safe","gcc","filename","distro"])$(id).disabled=b;$("stop").disabled=!b;syncGcc();}
async function api(path,payload={}){
 const assistant=path==="/api/ask"||path==="/api/chatgpt/ask";
 const controller=assistant&&typeof AbortController!=="undefined"?new AbortController():null;
 const timeout=controller?setTimeout(()=>controller.abort(),85000):null;
 try{
  let r=await fetch(path,{method:"POST",headers:{"Content-Type":"application/json","X-Studio-Token":token},body:JSON.stringify(payload),...(controller?{signal:controller.signal}:{})});
  let data;try{data=await r.json();}catch(e){throw Error("Studio request failed (HTTP "+(r.status||"unknown")+") — invalid response. Retry or check the local Studio server.");}
  if(!r.ok)throw Error(typeof data?.error==="string"?data.error:"Studio request failed (HTTP "+(r.status||"unknown")+").");
  return data;
 }catch(e){if(e.name==="AbortError")throw Error("The assistant request timed out. Try again.");if(e instanceof TypeError)throw Error("Could not reach the Studio server. Check the connection and try again.");throw e;}
 finally{if(timeout!==null)clearTimeout(timeout);}
}
function revealOutput(){if($("show-settings"))$("show-settings").checked=false;output.scrollTop=0;output.scrollIntoView?.({block:"nearest",behavior:"auto"});}
async function execute(mode){if(running)return;if(!validFilename($("filename").value)){resultStatus("Invalid file name","error");output.textContent="Use a supported extension and avoid reserved Windows device names.";revealOutput();return;}setBusy(true);resultStatus("Running…");output.textContent="Starting local FMB engine…";revealOutput();try{const r=await api("/api/run",{mode,filename:$("filename").value,code:code.value,stdin:$("stdin").value,safe:$("safe").checked,gcc:mode!=="tokens"&&mode!=="doctor"&&$("gcc").checked,distro:$("distro").value});lastOutput=r.output;output.textContent=(r.output||"(No output)")+"\n\n[Exit "+r.exit+" · "+r.elapsed+"s]";resultStatus(r.status||(r.exit===0?"Passed":r.stopped?"Stopped":"Exit "+r.exit),r.stopped?"neutral":r.status==="Optional tools missing"?"warn":r.exit===0?"success":"error");}catch(e){lastOutput=e.message;output.textContent="Studio: "+e.message;resultStatus("Error","error");}finally{setBusy(false);revealOutput();}}
for(const id of ["run","check","tokens","doctor"])$(id).onclick=()=>execute(id);
$("stop").onclick=async()=>{try{if(!running){resultStatus("No command running");return;}const r=await api("/api/stop");if(running)resultStatus(r.stopped?"Stop requested":"No command running");}catch(e){output.textContent=e.message;resultStatus("Error","error");}};
$("clear").onclick=()=>{output.textContent="";lastOutput=""};
$("new").onclick=()=>fresh();
lang.onchange=()=>{let prev=$("filename").value;if(!fresh()){lang.value=extensionLanguage(prev)||"c";syncGcc();return;}syncGcc();};
$("open").onclick=()=>$("file").click();
$("file").onchange=async e=>{const file=e.target.files[0];e.target.value="";if(!file)return;if(file.size>200000){alert("File exceeds the 200 KB editor limit.");return;}if(dirty&&!confirm("Replace current unsaved code?"))return;const key=extensionLanguage(file.name);if(!validFilename(file.name)){alert("Unsupported source file");return;}lang.value=key;$("filename").value=file.name;code.value=await file.text();dirty=false;$("gcc").checked=false;syncGcc();highlight();};
$("save").onclick=()=>{if(!validFilename($("filename").value)){alert("Enter a valid file name and extension.");return;}const url=URL.createObjectURL(new Blob([code.value],{type:"text/plain"}));const a=document.createElement("a");a.href=url;a.download=$("filename").value;a.click();setTimeout(()=>URL.revokeObjectURL(url),500);dirty=false;highlight();};
$("safe").onchange=()=>{if($("safe").checked)$("gcc").checked=false;};$("gcc").onchange=()=>{if($("gcc").checked){if(lang.value!=="c"){$("gcc").checked=false;alert("GCC compatibility is C-only.");}else $("safe").checked=false;}};
code.oninput=()=>{dirty=true;highlight();};$("filename").oninput=()=>{dirty=true;syncFilename();highlight();};code.onscroll=scroll;code.onkeyup=cursor;code.onclick=cursor;
code.onkeydown=e=>{if(e.key==="Tab"){e.preventDefault();code.setRangeText("    ",code.selectionStart,code.selectionEnd,"end");dirty=true;highlight();}};document.addEventListener("keydown",e=>{if(e.ctrlKey&&e.key==="Enter"){e.preventDefault();execute("run");}if(e.ctrlKey&&e.key.toLowerCase()==="s"){e.preventDefault();$("save").click();}});
$("ai").onclick=()=>{$("copy-status").textContent="";$("prompt").value="I'm learning with FMB (FixMyBug). Explain the problem in simple English, tell me why it occurs, and give a small hint instead of rewriting everything.\n\nFile: "+$("filename").value+"\nCode:\n"+code.value+"\n\nCompiler output:\n"+(lastOutput||"(Not run yet)");$("aidialog").showModal();$("prompt").setSelectionRange?.(0,0);$("prompt").scrollTop=0;};
$("close-ai").onclick=()=>$("aidialog").close();$("copy-ai").onclick=async()=>{try{await navigator.clipboard.writeText($("prompt").value);$("copy-status").textContent="Copied. Paste the prompt into ChatGPT.";window.open("https://chatgpt.com/","_blank","noopener,noreferrer");}catch(e){$("prompt").select();$("copy-status").textContent="Select and copy this prompt manually, then open chatgpt.com.";}};window.addEventListener("beforeunload",e=>{if(dirty){e.preventDefault();e.returnValue="";}});
fresh();

/* Studio workbench enhancements. The core runner is kept independent. */
if (document.querySelectorAll && document.createTextNode) {
  const all=s=>Array.from(document.querySelectorAll(s));
  const files=[]; let current=null, serial=0, activePanel="output", fix=null, checkedSource=null;
  const panelNames=["problems","output","input","tokens-panel"];
  function choosePanel(name){activePanel=name;for(const n of panelNames)$(n).hidden=n!==name;all("[data-panel]").forEach(b=>b.setAttribute("aria-selected",String(b.dataset.panel===name)));}
  function resetProblems(){fix=null;checkedSource=null;$("fix-preview").textContent="";$("problem-count").textContent="0";$("problem-message").textContent="No diagnostics yet. Check or run your code.";$("problem-detail").textContent="";$("apply-fix").hidden=true;}
  function resetOutput(){lastOutput="";output.textContent="Ready. Check or run this file.";$("token-output").textContent="Run token inspection to see the lexer output.";resetProblems();resultStatus("Ready");}
  function remember(){if(!current)return;Object.assign(current,{name:$("filename").value,lang:lang.value,text:code.value,dirty,stdin:$("stdin").value,output:output.textContent,lastOutput,result:$("result").textContent,kind:$("result").className,tokenOutput:$("token-output").textContent,diag:checkedSource,fix,problemMessage:$("problem-message").textContent,problemDetail:$("problem-detail").textContent,problemCount:$("problem-count").textContent});}
  function fileIcon(name){return ({c:"C",cpp:"C++",py:"PY",rs:"RS",java:"JV"})[extensionLanguage(name)]||"•";}
  function renderFiles(){
    $("file-list").replaceChildren();$("tabs").replaceChildren();
    for(const file of files){
      const label=document.createElement("span");label.textContent=file.name+(file.dirty?" •":"");
      const ico=document.createElement("span");ico.className="file-icon";ico.textContent=fileIcon(file.name);
      const row=document.createElement("button");row.type="button";row.className="file-row"+(file===current?" active":"");row.append(ico,label);row.title=file.name;row.disabled=running;row.onclick=()=>activate(file);$("file-list").append(row);
      const tab=document.createElement("div");tab.className="tab"+(file===current?" active":"");
      const open=document.createElement("button");open.type="button";open.className="tab-open";open.append(ico.cloneNode(true),label.cloneNode(true));open.title=file.name;open.disabled=running;open.onclick=()=>activate(file);if(file===current)open.setAttribute("aria-current","page");
      if(file===current){const activeLabel=open.lastElementChild;activeLabel.id="tabname";}
      const close=document.createElement("button");close.type="button";close.className="close-tab";close.textContent="×";close.setAttribute("aria-label","Close "+file.name);close.disabled=running;close.onclick=()=>removeFile(file);tab.append(open,close);$("tabs").append(tab);
    }
    $("crumb").textContent=$("filename").value||"untitled";$("footer-lang").textContent=fileIcon($("filename").value);
  }
  function activate(file){
    if(running)return;remember();current=file;
    $("filename").value=file.name;lang.value=file.lang;code.value=file.text;dirty=file.dirty;$("stdin").value=file.stdin||"";$("gcc").checked=false;syncGcc();
    output.textContent=file.output||"Ready. Check or run this file.";lastOutput=file.lastOutput||"";$("token-output").textContent=file.tokenOutput||"Run token inspection to see the lexer output.";resultStatus(file.result||"Ready");if(file.kind)$("result").className=file.kind;
    resetProblems();if(file.diag){checkedSource=file.diag;fix=file.fix;if(fix)$("fix-preview").textContent="Line "+fix.line+": "+fix.before.trim()+" → "+fix.after.trim();$("problem-message").textContent=file.problemMessage;$("problem-detail").textContent=file.problemDetail;$("problem-count").textContent=file.problemCount;$("apply-fix").hidden=!fix;}
    renderFiles();highlight();choosePanel("output");$("show-settings").checked=false;
  }
  function addFile(name,text,key,unsaved=false){const f={id:++serial,name,lang:key,text,dirty:unsaved,stdin:""};files.push(f);activate(f);}
  function uniqueName(name){const at=name.lastIndexOf(".");let n=1,chosen=name;while(files.some(f=>f.name.toLowerCase()===chosen.toLowerCase()))chosen=name.slice(0,at)+"_"+(++n)+name.slice(at);return chosen;}
  function removeFile(file){if(running)return;remember();if(file.dirty&&!confirm("Close "+file.name+" without saving changes?"))return;const idx=files.indexOf(file);files.splice(idx,1);if(file===current){current=null;if(files.length)activate(files[Math.min(idx,files.length-1)]);else addFile(samples[lang.value][0],samples[lang.value][1],lang.value);}else renderFiles();}
  current={id:++serial,name:$("filename").value,text:code.value,lang:lang.value,dirty:false,stdin:""};files.push(current);renderFiles();
  $("new").onclick=()=>{if(running)return;const key=lang.value;const name=uniqueName(samples[key][0]);addFile(name,"",key,true);code.focus();};
  lang.onchange=()=>{if(running)return;const key=lang.value;if(current&&current.lang===key)return;const existing=files.find(f=>f.lang===key);lang.value=current.lang;if(existing)activate(existing);else addFile(uniqueName(samples[key][0]),samples[key][1],key);};
  $("file").onchange=async e=>{const incoming=Array.from(e.target.files);e.target.value="";if(running)return;for(const file of incoming){if(file.size>200000||!validFilename(file.name)){alert("Unsupported or oversized source file: "+file.name);continue;}const text=await file.text();if(running)return;addFile(uniqueName(file.name),text,extensionLanguage(file.name));}};
  const baseSave=$("save").onclick;$("save").onclick=()=>{if(files.some(f=>f!==current&&f.name.toLowerCase()===$("filename").value.toLowerCase())){alert("Another open file has that name.");return;}baseSave();remember();renderFiles();};
  function updateFile(){dirty=true;remember();if(checkedSource!==null&&(checkedSource!==code.value||fix&&fix.name!==$("filename").value))resetProblems();remember();renderFiles();highlight();}
  code.oninput=updateFile;$("filename").oninput=()=>{syncFilename();updateFile();};
  const baseKey=code.onkeydown;code.onkeydown=e=>{baseKey(e);if(e.key==="Tab")updateFile();};
  window.addEventListener("beforeunload",e=>{remember();if(files.some(f=>f.dirty)){e.preventDefault();e.returnValue="";}});
  all("[data-panel]").forEach(b=>b.onclick=()=>choosePanel(b.dataset.panel));
  /* Only accept native FMB exact replacement suggestions, not arbitrary compiler output.
     Compare the compiler-reported source line and column, old and new identifier, and
     the entire proposed line against our actual source. Reconfirm snapshot on click. */
  function diagnose(raw,source,name){
    resetProblems();if(!raw.includes("FMB ERROR"))return;const message=raw.match(/^\s*Message\s*:\s*(.+)$/m);
    if(!message)return;
    checkedSource=source;$("problem-count").textContent="1";$("problem-message").textContent=message[1];
    $("problem-detail").textContent=raw.trim().slice(0,18000);
    const old=message[1].match(/^Unknown name '([A-Za-z_]\w*)'$/);
    const suggestion=raw.match(/^\s*Suggestion\s*:\s*Did you mean '([A-Za-z_]\w*)'\?\s*$/m);
    const loc=raw.match(/^\s*-->\s*(.+):(\d+):(\d+)\s*$/m);
    if(!old||!suggestion||!loc||loc[1].split(/[\\/]/).at(-1)!==name)return;
    const line=Number(loc[2]),col=Number(loc[3])-1,lines=source.split("\n"),before=lines[line-1],a=old[1],b=suggestion[1];
    if(!before||col<0||before.slice(col,col+a.length)!==a||/\w/.test(before[col-1]||"")||/\w/.test(before[col+a.length]||""))return;
    const after=before.slice(0,col)+b+before.slice(col+a.length);
    const compilerPreview=raw.match(/^\s*Try\s*:\s*(.+)$/m);
    if(compilerPreview?compilerPreview[1].trim()!==after.trim():!raw.split("\n").some(l=>l.trim()===after.trim()))return;
    fix={source,name,line,col,a,b,before,after};$("fix-preview").textContent="Line "+line+": "+before.trim()+" → "+after.trim();$("apply-fix").hidden=false;$("apply-fix").textContent="Apply fix: "+a+" → "+b;
  }
  $("apply-fix").onclick=()=>{if(!fix||running||(fix.source!==code.value||fix.name!==$("filename").value))return;const {line,col,a,b,before,after}=fix;if(!confirm("Apply exactly this change on line "+line+"?\n\n"+before+"\n→ "+after))return;const offset=code.value.split("\n").slice(0,line-1).reduce((n,s)=>n+s.length+1,0)+col;code.setRangeText(b,offset,offset+a.length,"select");updateFile();code.focus();resetProblems();$("problem-message").textContent="Fix applied. Check the file again to verify.";remember();};
  const coreExecute=execute;
  execute=async function(mode){if(running)return;if(files.some(f=>f!==current&&f.name.toLowerCase()===$("filename").value.toLowerCase())){resultStatus("Duplicate filename","error");output.textContent="Rename the active file before building.";choosePanel("output");return;}const src=code.value,name=$("filename").value;choosePanel("output");code.readOnly=true;const task=coreExecute(mode);renderFiles();try{await task;if(mode==="tokens"){ $("token-output").textContent=output.textContent;choosePanel("tokens-panel");}else if((mode==="check"||mode==="run")&&$("result").className.includes("status-error")){if(mode==="check"&&extensionLanguage(name)==="c"&&!$("gcc").checked)diagnose(lastOutput,src,name);else resetProblems();choosePanel(checkedSource?"problems":"output");}else{if(mode==="check"||mode==="run")resetProblems();choosePanel("output");}}finally{code.readOnly=false;remember();renderFiles();}};
  const coreBusy=setBusy;setBusy=b=>{coreBusy(b);renderFiles();};
  $("clear").onclick=()=>{if(activePanel==="tokens-panel")$("token-output").textContent="";else if(activePanel==="problems")resetProblems();else if(activePanel==="input")$("stdin").value="";else{output.textContent="";lastOutput="";}remember();};
  function side(mode){$("show-settings").checked=true;$("explorer-panel").hidden=mode==="search";$("search-panel").hidden=mode!=="search";$("side-title").textContent=mode==="search"?"SEARCH":"EXPLORER";$("explorer-toggle").classList.toggle("active",mode!=="search");$("search-toggle").classList.toggle("active",mode==="search");}
  $("explorer-toggle").onclick=()=>side("explorer");$("search-toggle").onclick=()=>{side("search");$("find").focus();};$("settings").onclick=$("settings-rail").onclick=()=>{side("explorer");$("theme-select").focus();};$("build-toggle").onclick=()=>choosePanel("output");
  $("find-next").onclick=()=>{let q=$("find").value;if(!q)return;let at=code.value.indexOf(q,code.selectionEnd);if(at<0)at=code.value.indexOf(q);$("find-result").textContent=at<0?"No match":"Match found";if(at>=0){code.focus();code.setSelectionRange(at,at+q.length);cursor();}};
  $("find").onkeydown=e=>{if(e.key==="Enter")$("find-next").click();};
  function menuAction(id){if(["problems","output","input","tokens-panel"].includes(id))choosePanel(id);else if(id==="explorer")side("explorer");else if(id==="example")addFile(uniqueName("typo.c"),"#include <stdio.h>\n\nint main(void) {\n    int total = 20;\n    printf(\"Total: %d\\n\", totla);\n    return 0;\n}\n","c");else if(id==="about")$("about-dialog").showModal();else if(id==="selectall")code.select();else if(id==="undo"||id==="redo"){code.focus();document.execCommand(id);updateFile();}else $(id)?.click();}
  all("[data-action]").forEach(b=>b.onclick=()=>{b.closest("details").open=false;menuAction(b.dataset.action);});
  document.addEventListener("click",e=>all(".menu[open]").forEach(d=>{if(!d.contains(e.target))d.open=false;}));
  $("close-about").onclick=()=>$("about-dialog").close();
  $("forget-key").onclick=()=>{$("api-key").value="";$("ai-answer").textContent="API key cleared.";};
  $("send-ai").onclick=async()=>{const api_key=$("api-key").value.trim(),model=$("api-model").value.trim(),prompt=$("prompt").value;if(!api_key||!model||!prompt.trim()){$("ai-answer").textContent="Enter an API key, a model ID and a prompt first.";return;}const btn=$("send-ai");btn.disabled=true;$("ai-answer").textContent="Waiting for API response…";try{const data=await api("/api/ask",{api_key,model,prompt});$("ai-answer").textContent=data.answer||"(No answer)";}catch(e){$("ai-answer").textContent="API request failed: "+e.message;}finally{btn.disabled=false;$("ai-answer").scrollIntoView?.({block:"nearest",behavior:"auto"});}};
}


if (document.querySelectorAll && document.createTextNode) {
  let authTimer=null, authPending=false, authConnected=false, chatBusy=false, authRequest=0, accountInitialized=false;
  function models(list){
    const select=$("chatgpt-model"),previous=select.value;select.replaceChildren();
    const blank=document.createElement("option");blank.value="";blank.textContent=list?.length?"Choose an available model":"No models loaded";select.append(blank);
    for(const m of list||[]){const o=document.createElement("option");o.value=m.slug;o.textContent=m.display_name||m.slug;select.append(o);}
    if(Array.from(select.options).some(o=>o.value===previous))select.value=previous;
    select.disabled=!authConnected||!list?.length;chatButtons();
  }
  function chatButtons(){ $("chatgpt-send").disabled=chatBusy||!authConnected||!$("chatgpt-model").value;$("chatgpt-refresh").disabled=chatBusy||!authConnected;$("chatgpt-disconnect").disabled=!authConnected&&!authPending;$("chatgpt-connect").disabled=authPending;}
  function authState(s){
    const wasConnected=authConnected;authConnected=!!s.connected;$("plan-label").hidden=!authConnected;authPending=s.state==="connecting";
    const note=$("chatgpt-status");note.textContent=s.error?"Connection: "+s.error:authConnected?"Connected"+(s.email?" as "+s.email:""):authPending?"Complete sign-in in your browser…":"Not connected";
    const sel=$("chatgpt-account"),old=sel.value;sel.replaceChildren();const fresh=document.createElement("option");fresh.value="";fresh.textContent="Connect a new account";sel.append(fresh);
    for(const a of s.accounts||[]){const o=document.createElement("option");o.value=a.client_id;o.textContent=a.label||a.email||"Saved registration";sel.append(o);}
    if(!accountInitialized&&s.active_client_id)sel.value=s.active_client_id;else if(Array.from(sel.options).some(o=>o.value===old))sel.value=old;accountInitialized=true;
    if(s.models!==undefined)models(s.models);else if(!authConnected)models([]);
    chatButtons();if(authConnected&&!wasConnected&&!s.models?.length)$("chatgpt-refresh").click();
  }
  async function accountStatus(){if(!$( "aidialog").open)return;const req=++authRequest;try{const s=await api("/api/chatgpt/status",{});if(req===authRequest&&$("aidialog").open)authState(s);}catch(e){if(req===authRequest){$("chatgpt-status").textContent="ChatGPT connection unavailable: "+e.message;authConnected=false;authPending=false;$("plan-label").hidden=true;models([]);chatButtons();}}}
  function stopPolling(){if(authTimer!==null){clearInterval(authTimer);authTimer=null;}authRequest++;}
  const openAI=$("ai").onclick;$("ai").onclick=()=>{openAI();stopPolling();accountStatus();authTimer=setInterval(accountStatus,1500);};
  $("aidialog").addEventListener("close",stopPolling);
  $("chatgpt-connect").onclick=async()=>{stopPolling();authPending=true;chatButtons();$("chatgpt-status").textContent="Opening official sign-in…";const req=++authRequest;try{const id=$("chatgpt-account").value;const s=await api("/api/chatgpt/connect",id?{client_id:id}:{});if(req===authRequest)authState(s);}catch(e){if(req===authRequest){authPending=false;$("chatgpt-status").textContent=e.message;chatButtons();}}finally{if($("aidialog").open)authTimer=setInterval(accountStatus,1500);}};
  $("chatgpt-disconnect").onclick=async()=>{try{authState(await api("/api/chatgpt/disconnect",{}));$("chatgpt-answer").textContent="";}catch(e){$("chatgpt-status").textContent=e.message;}};
  $("chatgpt-refresh").onclick=async()=>{try{const s=await api("/api/chatgpt/models",{});models(s.models||[]);}catch(e){$("chatgpt-answer").textContent="Model catalog: "+e.message;}};
  $("chatgpt-model").onchange=chatButtons;
  $("chatgpt-send").onclick=async()=>{const model=$("chatgpt-model").value,prompt=$("prompt").value;if(!authConnected||!model||!prompt.trim()||chatBusy)return;chatBusy=true;chatButtons();$("chatgpt-answer").textContent="Waiting for ChatGPT…";try{const s=await api("/api/chatgpt/ask",{model,prompt});$("chatgpt-answer").textContent=s.answer||"(No answer)";}catch(e){$("chatgpt-answer").textContent="ChatGPT request failed: "+e.message;}finally{chatBusy=false;chatButtons();$("chatgpt-answer").scrollIntoView?.({block:"nearest",behavior:"auto"});}};
}


/* Secondary entry point; same existing assistant dialog and consent flow. */
$("ai-sidebar")?.addEventListener?.("click",()=> $("ai").click());

/* Only the explicitly allowlisted appearance setting is persisted. No code, prompt, key or account data. */
(function(){
 const select=$("theme-select"),root=document.documentElement;
 if(!select||!root)return;
 const themes=new Set(["professional","neon"]);
 const normalize=value=>themes.has(value)?value:"professional";
 function apply(value){value=normalize(value);root.dataset.theme=value;select.value=value;}
 let initial="professional";
 try{initial=normalize(localStorage.getItem("fmb-studio-theme"));}catch(e){}
 apply(initial);
 select.addEventListener("change",()=>{const value=normalize(select.value);apply(value);try{localStorage.setItem("fmb-studio-theme",value);}catch(e){}});
})();

/* Two clearly named assistant modes, with a shared preview and always-available manual fallback. */
(function(){const plan=$("mode-chatgpt"),key=$("mode-api");if(!plan||!key)return;function choose(isApi){plan.setAttribute?.("aria-selected",String(!isApi));key.setAttribute?.("aria-selected",String(isApi));$("plan-pane").hidden=isApi;$("api-pane").hidden=!isApi;}plan.onclick=()=>choose(false);key.onclick=()=>choose(true);choose(false);})();
