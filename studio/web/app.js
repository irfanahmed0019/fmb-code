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
async function execute(mode){if(running)return;if(mode!=="doctor"&&typeof TextEncoder!=="undefined"&&new TextEncoder().encode(code.value).length>200000){resultStatus("File too large to build","error");output.textContent="The editor allows up to 2 MiB; build accepts at most 200 KB.";revealOutput();return;}if(mode!=="doctor"&&!validFilename($("filename").value)){resultStatus("Invalid file name","error");output.textContent="Use a supported extension and avoid reserved Windows device names.";revealOutput();return;}setBusy(true);resultStatus("Running…");output.textContent="Starting local FMB engine…";revealOutput();try{const r=await api("/api/run",{mode,filename:mode==="doctor"&&!validFilename($("filename").value)?"demo.c":$("filename").value,code:code.value,stdin:$("stdin").value,safe:$("safe").checked,gcc:mode!=="tokens"&&mode!=="doctor"&&$("gcc").checked,distro:$("distro").value});lastOutput=r.output;output.textContent=(r.output||"(No output)")+"\n\n[Exit "+r.exit+" · "+r.elapsed+"s]";resultStatus(r.status||(r.exit===0?"Passed":r.stopped?"Stopped":"Exit "+r.exit),r.stopped?"neutral":r.status==="Optional tools missing"?"warn":r.exit===0?"success":"error");}catch(e){lastOutput=e.message;output.textContent="Studio: "+e.message;resultStatus("Error","error");}finally{setBusy(false);revealOutput();}}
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
code.onkeydown=e=>{if(e.key==="Tab"){e.preventDefault();code.setRangeText("    ",code.selectionStart,code.selectionEnd,"end");dirty=true;highlight();}};document.addEventListener("keydown",e=>{if($("entry-dialog")?.open||$("aidialog")?.open||$("about-dialog")?.open)return;if(e.ctrlKey&&e.key==="Enter"){e.preventDefault();execute("run");}if(e.ctrlKey&&e.key.toLowerCase()==="s"){e.preventDefault();$("save").click();}});
$("ai").onclick=()=>{$("copy-status").textContent="";$("prompt").value="I'm learning with FMB (FixMyBug). Explain the problem in simple English, tell me why it occurs, and give a small hint instead of rewriting everything.\n\nFile: "+$("filename").value+"\nCode:\n"+code.value+"\n\nCompiler output:\n"+(lastOutput||"(Not run yet)");$("aidialog").showModal();$("prompt").setSelectionRange?.(0,0);$("prompt").scrollTop=0;};
$("close-ai").onclick=()=>$("aidialog").close();$("copy-ai").onclick=async()=>{try{await navigator.clipboard.writeText($("prompt").value);$("copy-status").textContent="Copied. Paste the prompt into ChatGPT.";window.open("https://chatgpt.com/","_blank","noopener,noreferrer");}catch(e){$("prompt").select();$("copy-status").textContent="Select and copy this prompt manually, then open chatgpt.com.";}};window.addEventListener("beforeunload",e=>{if(dirty){e.preventDefault();e.returnValue="";}});
fresh();

/* Studio workbench enhancements. The core runner is kept independent. */
if (document.querySelectorAll && document.createTextNode) {
  const all=s=>Array.from(document.querySelectorAll(s));
  const files=[], scratchFiles=new Map(),scratchDirs=new Set();
  const ws=typeof FMBWorkspace==='function'?new FMBWorkspace():null;
  let current=null, serial=0, activePanel='output', fix=null, checkedSource=null, selectedPath='', preferred=lang.value||'c', workspaceBusy=false, entryOperation=null;
  let expanded=new Set(['']); const rowByPath=new Map();
  const panelNames=['problems','output','input','tokens-panel'];
  const scratch=()=>!ws||ws.mode==='scratch';
  const baseName=path=>path.split('/').at(-1), parentPath=path=>path.split('/').slice(0,-1).join('/');
  const inPath=(path,root)=>path===root||path.startsWith(root+'/');
  const join=(parent,name)=>parent?parent+'/'+name:name;
  function normalize(path){if(ws)return FMBWorkspace.normalize(path);if(!path||path.split('/').some(p=>!p||p==='.'||p==='..'))throw Error('Invalid relative path.');return path;}
  function safeNewPath(path){path=normalize(path);if(!path)throw Error('Enter a non-empty relative path.');const name=baseName(path);if(/[<>:"\\|?*\x00-\x1f]/.test(name)||/[. ]$/.test(name)||/^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])$/i.test(name.split('.')[0]))throw Error('Use a safe filename without reserved Windows names or characters.');return path;}
  function entries(){return scratch()?[...scratchDirs].map(path=>({path,name:baseName(path),kind:'directory',editable:false})).concat([...scratchFiles.values()].map(f=>({path:f.path,name:f.name,kind:'file',editable:true}))):ws.entries;}
  const entryAt=path=>entries().find(e=>e.path===path);
  const selectedFolder=()=>{const e=entryAt(selectedPath);return e?.kind==='directory'?e.path:parentPath(e?.path||'');};
  function expandTo(path){let parent=parentPath(path);while(parent){expanded.add(parent);parent=parentPath(parent);}expanded.add('');}
  function choosePanel(name){activePanel=name;for(const n of panelNames)$(n).hidden=n!==name;all('[data-panel]').forEach(b=>b.setAttribute('aria-selected',String(b.dataset.panel===name)));}
  function resetProblems(){fix=null;checkedSource=null;$('fix-preview').textContent='';$('problem-count').textContent='0';$('problem-message').textContent='No diagnostics yet. Check or run your code.';$('problem-detail').textContent='';$('apply-fix').hidden=true;}
  function resetOutput(){lastOutput='';output.textContent='Ready. Check or run this file.';$('token-output').textContent='Run token inspection to see the lexer output.';resetProblems();resultStatus('Ready');}
  function remember(){if(!current)return;Object.assign(current,{text:code.value,dirty,stdin:$('stdin').value,output:output.textContent,lastOutput,result:$('result').textContent,kind:$('result').className,tokenOutput:$('token-output').textContent,diag:checkedSource,fix,problemMessage:$('problem-message').textContent,problemDetail:$('problem-detail').textContent,problemCount:$('problem-count').textContent});}
  function fileIcon(name){return ({c:'C',cpp:'C++',py:'PY',rs:'RS',java:'JV'})[extensionLanguage(name)]||({md:'MD',json:'JSN',txt:'TXT',html:'HTM',css:'CSS',js:'JS'})[name.split('.').at(-1)]||'•';}
  function notice(message='',bad=false){const e=$('workspace-status');if(!e)return;e.hidden=!message;e.textContent=message;e.className='workspace-status'+(bad?' error':'');}
  function treeControls(){
    const b=running||workspaceBusy, inaccessible=!scratch()&&ws.needsPermission, sel=entryAt(selectedPath), filenameOK=!!current&&$('filename').value===current.name;
    $('workspace-name').textContent=(ws?.needsPermission&&scratch()?ws.pendingName:scratch()?'WORKSPACE':ws.name)||'WORKSPACE';$('workspace-name').title=$('workspace-name').textContent;
    $('workspace-mode').textContent=ws?.needsPermission?'Folder · permission needed':scratch()?'Scratch · session only':ws.mode==='native'?'Folder · disk access':'Imported copy · session only';
    $('close-workspace').hidden=scratch();$('reconnect-workspace').hidden=!ws?.needsPermission;
    const warn=ws?.warnings||[];$('workspace-warnings').hidden=!warn.length;$('workspace-warnings').textContent=warn.length?warn.length+' workspace notice'+(warn.length===1?'':'s')+': '+warn.slice(0,2).map(w=>typeof w==='string'?w:w.message||w.path||String(w)).join(' · ')+(warn.length>2?' · More entries omitted or inaccessible.':''):'';
    for(const id of ['open-folder','import-folder','new-workspace','close-workspace','reconnect-workspace','refresh-workspace'])$(id).disabled=b;
    for(const id of ['new','open','new-folder'])$(id).disabled=b||inaccessible;
    $('open').title=scratch()?'Open files':'Add files to selected folder';$('open').setAttribute('aria-label',$('open').title);
    const menuOpen=document.querySelector('[data-action="open"]');if(menuOpen&&'textContent' in menuOpen)menuOpen.textContent=scratch()?'Open files…':'Add files to folder…';
    $('rename-entry').title=!scratch()&&ws.mode==='native'&&sel?.kind==='directory'?'Rename this folder in the system file manager, then Refresh':'Rename selected file or folder';
    $('rename-entry').disabled=b||inaccessible||!sel||(!scratch()&&ws.mode==='native'&&sel.kind==='directory');
    $('delete-entry').disabled=b||inaccessible||!sel;
    $('save').disabled=b||inaccessible||!filenameOK;$('save-label').textContent=scratch()?'Save file':ws.mode==='native'?'Save to folder':'Download copy';
    $('filename').readOnly=!scratch();$('filename').disabled=b||!current;
    code.readOnly=b||!current;
    $('lang').disabled=b;for(const id of ['run','check','tokens'])$(id).disabled=b||!filenameOK||!validFilename($('filename').value);
    $('doctor').disabled=b;
  }
  function renderFiles(){
    $('file-list').replaceChildren();$('tabs').replaceChildren();rowByPath.clear();
    const allEntries=entries(), groups=new Map(), openFiles=new Map(files.map(f=>[f.path,f]));
    for(const entry of allEntries){const parent=parentPath(entry.path);if(!groups.has(parent))groups.set(parent,[]);groups.get(parent).push(entry);}
    const compare=(a,b)=>(a.kind==='directory'?0:1)-(b.kind==='directory'?0:1)||(scratch()?0:a.name.localeCompare(b.name,undefined,{numeric:true,sensitivity:'base'}));
    function tree(parent,depth){for(const e of (groups.get(parent)||[]).sort(compare)){
      const row=document.createElement('button');row.type='button';row.title=e.path;row.dataset.path=e.path;row.style.setProperty?.('--depth',String(depth));row.disabled=running||workspaceBusy;rowByPath.set(e.path,row);
      if(e.kind==='directory'){
        let open=expanded.has(e.path);row.className='folder-row'+(e.path===selectedPath?' selected':'');row.setAttribute('aria-expanded',String(open));
        const caret=document.createElement('span');caret.className='tree-chevron';caret.textContent=open?'▾':'▸';const ico=document.createElement('span');ico.className='tree-folder';ico.textContent='▱';const n=document.createElement('span');n.textContent=e.name;row.append(caret,ico,n);row.onclick=()=>{selectedPath=e.path;if(expanded.has(e.path))expanded.delete(e.path);else expanded.add(e.path);renderFiles();rowByPath.get(e.path)?.focus();};
        $('file-list').append(row);if(open)tree(e.path,depth+1);
      }else{
        const f=openFiles.get(e.path),ico=document.createElement('span'),label=document.createElement('span');ico.className='file-icon';ico.textContent=fileIcon(e.name);label.textContent=e.name+(f?.dirty?' •':'');
        row.className='file-row'+(current?.path===e.path||selectedPath===e.path?' active':'')+(!e.editable?' is-unsupported':'');row.append(ico,label);row.onclick=()=>openEntry(e);$('file-list').append(row);
      }
    }}
    tree('',0);if(!allEntries.length){const empty=document.createElement('p');empty.className='tree-empty';empty.textContent=ws?.needsPermission?'Reconnect this folder to see files.':'Empty workspace. Create a file or folder.';$('file-list').append(empty);}
    for(const file of files){const tab=document.createElement('div');tab.className='tab'+(file===current?' active':'');const ico=document.createElement('span');ico.className='file-icon';ico.textContent=fileIcon(file.name);const label=document.createElement('span');label.textContent=file.name+(file.dirty?' •':'');const open=document.createElement('button');open.type='button';open.className='tab-open';open.append(ico,label);open.title=file.path;open.disabled=running||workspaceBusy;open.onclick=()=>activate(file);if(file===current){open.setAttribute('aria-current','page');label.id='tabname';}const close=document.createElement('button');close.type='button';close.className='close-tab';close.textContent='×';close.setAttribute('aria-label','Close '+file.path);close.disabled=running||workspaceBusy;close.onclick=()=>closeTab(file);tab.append(open,close);$('tabs').append(tab);}
    if(!current){const tab=document.createElement('div');tab.className='tab initial';const label=document.createElement('span');label.id='tabname';label.textContent='No file open';tab.append(label);$('tabs').append(tab);}
    $('crumb').textContent=current?.path||'No file open';$('crumb').title=$('crumb').textContent;$('footer-lang').textContent=current?fileIcon(current.name):'—';treeControls();
  }
  function activate(file,force=false){
    if((running||workspaceBusy)&&!force)return;remember();current=file;selectedPath=file.path;expandTo(file.path);
    $('filename').value=file.name;lang.value=file.lang||'';if(file.lang)preferred=file.lang;code.value=file.text;dirty=file.dirty;$('stdin').value=file.stdin||'';$('gcc').checked=false;syncGcc();
    output.textContent=file.output||'Ready. Check or run this file.';lastOutput=file.lastOutput||'';$('token-output').textContent=file.tokenOutput||'Run token inspection to see the lexer output.';resultStatus(file.result||'Ready');if(file.kind)$('result').className=file.kind;
    resetProblems();if(file.diag){checkedSource=file.diag;fix=file.fix;if(fix)$('fix-preview').textContent='Line '+fix.line+': '+fix.before.trim()+' → '+fix.after.trim();$('problem-message').textContent=file.problemMessage;$('problem-detail').textContent=file.problemDetail;$('problem-count').textContent=file.problemCount;$('apply-fix').hidden=!fix;}
    renderFiles();highlight();choosePanel('output');$('show-settings').checked=false;
  }
  function blankEditor(){current=null;selectedPath='';dirty=false;code.value='';$('filename').value='';$('stdin').value='';resetOutput();renderFiles();highlight();$('tabname').textContent='No file open';}
  function makeFile(path,text,key=extensionLanguage(baseName(path)),unsaved=false){return {id:++serial,path,name:baseName(path),lang:key,text,baseline:text,dirty:unsaved,stdin:''};}
  function addFile(path,text,key,unsaved=false,open=true){const f=makeFile(path,text,key,unsaved);scratchFiles.set(path,f);files.push(f);if(open)activate(f,true);return f;}
  function uniqueName(path){const parent=parentPath(path),name=baseName(path),at=name.lastIndexOf('.'),stem=at>0?name.slice(0,at):name,ext=at>0?name.slice(at):'';let n=1,chosen=path;const known=new Set(entries().map(e=>e.path.toLowerCase()));while(known.has(chosen.toLowerCase()))chosen=join(parent,stem+'_'+(++n)+ext);return chosen;}
  async function task(fn,entry=false){if(running||workspaceBusy)return false;workspaceBusy=true;treeControls();if(entry){$('entry-submit').disabled=true;$('entry-cancel').disabled=true;$('entry-name').disabled=true;}try{await fn();return true;}catch(e){if(e?.name!=='AbortError'){const message=e?.message||String(e);if(entry){$('entry-error').textContent=message;$('entry-error').hidden=false;}else notice(message,true);}return false;}finally{workspaceBusy=false;if(entry){$('entry-submit').disabled=false;$('entry-cancel').disabled=false;$('entry-name').disabled=false;}renderFiles();}}
  async function openEntry(e){if(running||workspaceBusy)return;selectedPath=e.path;const found=files.find(f=>f.path===e.path);if(found){activate(found);return;}
    if(!e.editable){notice('This file is listed but is not supported by the text editor.');renderFiles();return;}
    if(scratch()){const f=scratchFiles.get(e.path);if(f){files.push(f);activate(f);}return;}
    await task(async()=>{const f=makeFile(e.path,await ws.read(e.path));files.push(f);activate(f,true);notice('');});
  }
  function closeTab(file){if(running||workspaceBusy)return;remember();if(file.dirty&&!confirm('Close '+file.path+' without saving changes?'))return;const i=files.indexOf(file);files.splice(i,1);if(scratch()&&file.dirty){file.text=file.baseline;file.dirty=false;file.diag=null;file.fix=null;file.output='';file.lastOutput='';}
    if(current===file){current=null;if(files.length)activate(files[Math.min(i,files.length-1)]);else blankEditor();}else renderFiles();}
  function switchAllowed(){remember();if(files.some(f=>f.dirty)&&!confirm('Leave this workspace and discard unsaved changes?'))return false;if((scratch()&&scratchFiles.size>1||!scratch()&&ws.mode==='import')&&!confirm('Close this temporary workspace? Files in this session will not be retained. Download any copies you need first.'))return false;return true;}
  function resetWorkspace(){files.length=0;scratchFiles.clear();scratchDirs.clear();expanded=new Set(['']);blankEditor();}
  function download(file){const url=URL.createObjectURL(new Blob([file.text],{type:'text/plain'}));const a=document.createElement('a');a.href=url;a.download=baseName(file.path);a.click();setTimeout(()=>URL.revokeObjectURL(url),500);}
  function openDialog(kind){if(running||workspaceBusy)return;const sel=entryAt(selectedPath);if(kind==='rename'&&!sel)return;entryOperation={kind,old:sel?.path};$('entry-title').textContent=kind==='rename'?'Rename entry':kind==='folder'?'New folder':'New blank file';$('entry-help').textContent=kind==='rename'?'Enter the new path relative to the workspace. Existing files are not overwritten.':'Enter a relative path. Its parent folder must exist.';$('entry-name').value=kind==='rename'?sel.path:kind==='folder'?join(selectedFolder(),'new-folder'):uniqueName(join(selectedFolder(),samples[preferred][0]));$('entry-error').hidden=true;$('entry-submit').textContent=kind==='rename'?'Rename':'Create';$('entry-dialog').showModal();$('entry-name').focus();$('entry-name').select();}
  function ensureParent(path){const parent=parentPath(path);if(parent&&entryAt(parent)?.kind!=='directory')throw Error('Create the parent folder first: '+parent);}
  function moveScratch(old,path){for(const f of [...scratchFiles.values()])if(inPath(f.path,old)){scratchFiles.delete(f.path);f.path=path+f.path.slice(old.length);f.name=baseName(f.path);f.lang=extensionLanguage(f.name);f.dirty=true;f.diag=null;f.fix=null;scratchFiles.set(f.path,f);}for(const dir of [...scratchDirs])if(inPath(dir,old)){scratchDirs.delete(dir);scratchDirs.add(path+dir.slice(old.length));}}
  function moveTabs(old,path){if(scratch())return;for(const f of files)if(inPath(f.path,old)){f.path=path+f.path.slice(old.length);f.name=baseName(f.path);f.lang=extensionLanguage(f.name);f.diag=null;f.fix=null;}}
  async function submitEntry(){const op=entryOperation;if(!op)return;const ok=await task(async()=>{remember();const path=safeNewPath($('entry-name').value.trim());ensureParent(path);const old=op.old;if(entries().some(e=>e.path.toLowerCase()===path.toLowerCase()&&e.path!==old))throw Error('A file or folder already has this name.');
    if(op.kind==='rename'){if(path===old)return;if(inPath(path,old))throw Error('Cannot move a folder into itself.');if(!confirm('Rename '+old+' to '+path+'? Unsaved editor changes remain unsaved.'))throw Object.assign(Error('Rename cancelled.'),{name:'AbortError'});
      if(scratch())moveScratch(old,path);else{await ws.rename(old,path);moveTabs(old,path);}expanded=new Set([...expanded].map(p=>inPath(p,old)?path+p.slice(old.length):p));selectedPath=path;expandTo(path);if(current){$('filename').value=current.name;lang.value=current.lang||'';dirty=current.dirty;resetProblems();remember();}notice('Renamed '+path);}
    else if(op.kind==='folder'){if(scratch())scratchDirs.add(path);else await ws.createFolder(path);selectedPath=path;expandTo(path);expanded.add(path);notice('Created folder '+path);}
    else{if(scratch())addFile(path,'',extensionLanguage(baseName(path)),true);else{await ws.createFile(path,'');const f=makeFile(path,'');files.push(f);activate(f,true);}notice('Created blank file '+path);code.focus();}
  },true);if(ok){$('entry-dialog').close();entryOperation=null;if(op.kind==='file')code.focus();}}
  const initial=makeFile($('filename').value,code.value,lang.value);current=initial;scratchFiles.set(initial.path,initial);files.push(initial);selectedPath=initial.path;renderFiles();
  $('new').onclick=()=>{if(running||workspaceBusy)return;if(scratch()&&!selectedFolder()){addFile(uniqueName(samples[preferred][0]),'',preferred,true);code.focus();}else openDialog('file');};
  $('new-folder').onclick=()=>openDialog('folder');$('rename-entry').onclick=()=>openDialog('rename');$('entry-submit').onclick=submitEntry;$('entry-cancel').onclick=()=>{if(!workspaceBusy)$('entry-dialog').close();};$('entry-name').onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();submitEntry();}};$('entry-dialog').addEventListener?.('cancel',e=>{if(workspaceBusy)e.preventDefault();});
  $('new-workspace').onclick=()=>{if(running||workspaceBusy||!switchAllowed())return;return task(async()=>{if(ws)await ws.close();resetWorkspace();addFile('untitled.c','','c',true);notice('Blank scratch workspace. Use Open folder for disk-backed editing.');});};
  $('open-folder').onclick=()=>{if(!ws||running||workspaceBusy||!switchAllowed())return;if(!FMBWorkspace.supportsNative()){$('folder-file').click();return;}return task(async()=>{if(await ws.openNative()){resetWorkspace();notice('Folder opened. Select a file in Explorer.');}else if(ws.needsPermission)notice('Reconnect saved folder '+(ws.pendingName||'')+' to continue.');});};
  $('import-folder').onclick=()=>{if(!running&&!workspaceBusy&&switchAllowed())$('folder-file').click();};$('folder-file').onchange=e=>{const list=Array.from(e.target.files);e.target.value='';if(!ws||!list.length)return;return task(async()=>{await ws.importFolder(list);resetWorkspace();notice('Temporary folder copy imported. Original files are not changed.');});};
  $('close-workspace').onclick=()=>{if(running||workspaceBusy||!switchAllowed())return;return task(async()=>{if(ws)await ws.close();resetWorkspace();addFile('untitled.c','','c',true);notice('Folder closed.');});};
  $('reconnect-workspace').onclick=()=>{if(!ws||running||workspaceBusy)return;const switching=scratch()||(typeof ws.reconnectingCurrent==='boolean'?!ws.reconnectingCurrent:!!ws.pendingName&&ws.pendingName!==ws.name);if(switching&&!switchAllowed())return;return task(async()=>{if(await ws.reconnect()){if(switching)resetWorkspace();notice('Folder connected.');}else notice('Folder permission not granted.');});};
  $('refresh-workspace').onclick=()=>task(async()=>{if(!scratch())await ws.refresh();notice('Workspace refreshed. Open editor buffers retained.');});
  $('delete-entry').onclick=()=>{if(running||workspaceBusy)return;const sel=entryAt(selectedPath);if(!sel||!confirm('Delete '+sel.path+(sel.kind==='directory'?' and ALL contents, including files not shown':'')+'? This cannot be undone in Studio. Unsaved tabs at this path will be discarded.'))return;return task(async()=>{remember();if(scratch()){for(const p of [...scratchFiles.keys()])if(inPath(p,sel.path))scratchFiles.delete(p);for(const p of [...scratchDirs])if(inPath(p,sel.path))scratchDirs.delete(p);}else await ws.remove(sel.path,{recursive:sel.kind==='directory'});for(let i=files.length-1;i>=0;i--)if(inPath(files[i].path,sel.path))files.splice(i,1);expanded=new Set([...expanded].filter(p=>!inPath(p,sel.path)));if(current&&inPath(current.path,sel.path)){current=null;if(files.length)activate(files.at(-1),true);else blankEditor();}selectedPath=parentPath(sel.path);notice('Deleted '+sel.path);});};
  lang.onchange=()=>{if(running||workspaceBusy)return;const key=lang.value;if(!key)return;preferred=key;if(!scratch()){lang.value=current?.lang||'';notice('Use New file to create a '+key+' source file.');return;}if(current?.lang===key)return;const existing=files.find(f=>f.lang===key);if(current)lang.value=current.lang||'';if(existing)activate(existing);else addFile(uniqueName(samples[key][0]),samples[key][1],key);};
  $('file').onchange=async e=>{const incoming=Array.from(e.target.files);e.target.value='';if(!incoming.length||running||workspaceBusy)return;if(!scratch()){return task(async()=>{const parent=selectedFolder(), paths=await ws.importFiles(incoming,parent);for(const path of paths)expandTo(path);notice('Added '+paths.length+' file(s) to '+(parent||'workspace root')+'. Select a file to edit.');});}
    return task(async()=>{let last=null,skipped=0;const parent=selectedFolder();for(const f of incoming){if(f.size>2097152||(!validFilename(f.name)&&!/^text\//.test(f.type)&&!/[.](?:md|txt|json|js|ts|html|css|xml|yaml|yml|toml|ini|h|hpp|csv)$/i.test(f.name))){skipped++;continue;}try{safeNewPath(join(parent,f.name));const text=await f.text();if(text.includes('\0')||text.includes('\uFFFD')){skipped++;continue;}last=addFile(uniqueName(join(parent,f.name)),text,extensionLanguage(f.name),false,false);}catch(_){skipped++;}}if(last)activate(last,true);notice('Opened '+(incoming.length-skipped)+' file(s).'+(skipped?' Skipped '+skipped+' unsupported or oversized files.':''),!!skipped);});};
  $('save').onclick=()=>{if(!current||running||workspaceBusy)return;remember();const f=current;if($('filename').value!==f.name){notice('Enter a valid unique filename before saving.',true);return;}
    if(scratch()){download(f);f.baseline=f.text;f.dirty=dirty=false;remember();renderFiles();highlight();notice('Downloaded '+f.name+'.');return;}
    return task(async()=>{await ws.write(f.path,f.text);if(ws.mode==='native')notice('Saved '+f.path+' to disk.');else{download(f);notice('Downloaded '+f.name+'. Original folder was not changed.');}f.baseline=f.text;f.dirty=dirty=false;remember();highlight();});};
  function updateFile(){if(!current)return;dirty=true;remember();if(checkedSource!==null&&(checkedSource!==code.value||fix&&fix.name!==$('filename').value))resetProblems();remember();const row=rowByPath.get(current.path);if(row?.lastElementChild)row.lastElementChild.textContent=current.name+' •';highlight();}
  code.oninput=updateFile;
  $('filename').oninput=()=>{if(!scratch()||!current)return;const value=$('filename').value;try{if(!value||value.includes('/')||value.includes('\\'))throw Error('Use Rename to move a file into another folder.');const path=safeNewPath(join(parentPath(current.path),value));if(entries().some(e=>e.path!==current.path&&e.path.toLowerCase()===path.toLowerCase()))throw Error('Another file or folder already has that name.');if(path!==current.path){scratchFiles.delete(current.path);current.path=path;current.name=value;current.lang=extensionLanguage(value);scratchFiles.set(path,current);selectedPath=path;resetProblems();notice('');}syncFilename();updateFile();renderFiles();}catch(e){notice(e?.message||String(e),true);treeControls();}};
  const baseKey=code.onkeydown;code.onkeydown=e=>{if(!current||running||workspaceBusy)return;baseKey(e);if(e.key==='Tab')updateFile();};
  window.addEventListener('beforeunload',e=>{remember();if(files.some(f=>f.dirty)||(!scratch()&&ws.mode==='import')){e.preventDefault();e.returnValue='';}});
  if(ws)task(async()=>{if(await ws.restore()){resetWorkspace();notice('Folder restored. Select a file in Explorer.');}else if(ws.needsPermission)notice('Reconnect saved folder '+(ws.pendingName||'')+' to continue.');});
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
  execute=async function(mode){if(running||workspaceBusy)return;if(mode!=="doctor"&&(!current||$("filename").value!==current.name)){resultStatus("No valid file open","error");output.textContent="Open a source file with a valid name before building.";choosePanel("output");return;}const src=code.value,name=$("filename").value;choosePanel("output");code.readOnly=true;const task=coreExecute(mode);renderFiles();try{await task;if(mode==="tokens"){ $("token-output").textContent=output.textContent;choosePanel("tokens-panel");}else if((mode==="check"||mode==="run")&&$("result").className.includes("status-error")){if(mode==="check"&&extensionLanguage(name)==="c"&&!$("gcc").checked)diagnose(lastOutput,src,name);else resetProblems();choosePanel(checkedSource?"problems":"output");}else{if(mode==="check"||mode==="run")resetProblems();choosePanel("output");}}finally{code.readOnly=false;remember();renderFiles();}};
  const coreBusy=setBusy;setBusy=b=>{coreBusy(b);renderFiles();};
  $("clear").onclick=()=>{if(activePanel==="tokens-panel")$("token-output").textContent="";else if(activePanel==="problems")resetProblems();else if(activePanel==="input")$("stdin").value="";else{output.textContent="";lastOutput="";}remember();};
  function side(mode){$("show-settings").checked=true;$("explorer-panel").hidden=mode==="search";$("search-panel").hidden=mode!=="search";$("side-title").textContent=mode==="search"?"SEARCH":"EXPLORER";$("explorer-toggle").classList.toggle("active",mode!=="search");$("search-toggle").classList.toggle("active",mode==="search");}
  $("explorer-toggle").onclick=()=>side("explorer");$("search-toggle").onclick=()=>{side("search");$("find").focus();};$("settings").onclick=$("settings-rail").onclick=()=>{side("explorer");$("theme-select").focus();};$("build-toggle").onclick=()=>choosePanel("output");
  $("find-next").onclick=()=>{let q=$("find").value;if(!q)return;let at=code.value.indexOf(q,code.selectionEnd);if(at<0)at=code.value.indexOf(q);$("find-result").textContent=at<0?"No match":"Match found";if(at>=0){code.focus();code.setSelectionRange(at,at+q.length);cursor();}};
  $("find").onkeydown=e=>{if(e.key==="Enter")$("find-next").click();};
  function menuAction(id){if(["problems","output","input","tokens-panel"].includes(id))choosePanel(id);else if(id==="explorer")side("explorer");else if(id==="example"&&!scratch())notice("Use New file to create an example in this folder, or New blank workspace to try one.");else if(id==="example")addFile(uniqueName("typo.c"),"#include <stdio.h>\n\nint main(void) {\n    int total = 20;\n    printf(\"Total: %d\\n\", totla);\n    return 0;\n}\n","c");else if(id==="about")$("about-dialog").showModal();else if(id==="selectall")code.select();else if(id==="undo"||id==="redo"){code.focus();document.execCommand(id);updateFile();}else $(id)?.click();}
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
