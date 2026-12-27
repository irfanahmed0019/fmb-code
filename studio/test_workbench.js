"use strict";
const assert=require("node:assert/strict"), fs=require("node:fs"),vm=require("node:vm");
const nodes=new Map(),calls=[];let answer="";let askFailure=null;let next={output:"",exit:0,elapsed:.01,status:"Passed"};
class El{
 constructor(id="",tag="div"){this._id=id;this.tag=tag;this.children=[];this.value="";this.checked=false;this.disabled=false;this.hidden=false;this.textContent="";this.innerHTML="";this.selectionStart=0;this.selectionEnd=0;this.scrollTop=0;this.scrollLeft=0;this.style={};this.className="";this.dataset={};this.classList={add(){},toggle(){}};if(id)nodes.set(id,this);}
 set id(s){this._id=s;nodes.set(s,this)}get id(){return this._id}
 append(...children){this.children.push(...children)}
 replaceChildren(...children){this.children=children}
 get lastElementChild(){return this.children.at(-1)}
 get options(){return this.children}
 cloneNode(){let copy=new El("",this.tag);copy.textContent=this.textContent;copy.className=this.className;return copy}
 setAttribute(k,v){this[k]=v}
 scrollIntoView(){}focus(){}select(){}setSelectionRange(a,b){this.selectionStart=a;this.selectionEnd=b}
 setRangeText(s,a,b){this.value=this.value.slice(0,a)+s+this.value.slice(b);this.setSelectionRange(a,a+s.length)}
 showModal(){this.open=true}close(){this.open=false;this.events?.close?.()}
 click(){return this.onclick?.()}
 addEventListener(k,fn){(this.events??={})[k]=fn}
}
const html=fs.readFileSync("web/index.html","utf8");for(const m of html.matchAll(/id="([a-z][a-z0-9-]+)"/g))new El(m[1]);
const $=id=>{assert(nodes.has(id),"Missing ID "+id);return nodes.get(id)};
$("lang").value="c";$("filename").value="demo.c";$("distro").value="Debian";
let selectors=[];for(let p of ["problems","output","input","tokens-panel"]){let e=new El();e.dataset.panel=p;selectors.push(e);}
const document={getElementById:$,querySelector:()=>({content:"test-token"}),createElement:t=>new El("",t),createTextNode:s=>s,querySelectorAll:s=>s==="[data-panel]"?selectors:[],addEventListener(){},body:new El()};
const context={document,window:{addEventListener(){},open(){}},navigator:{clipboard:{async writeText(){}}},confirm:()=>true,alert:()=>{},setTimeout(){},setInterval(){return 1},clearInterval(){},Blob:class{},URL:{createObjectURL(){return"blob:test"},revokeObjectURL(){}},fetch:async(path,r)=>{calls.push({path,payload:JSON.parse(r.body)});if(path==="/api/ask"&&askFailure)return {ok:false,status:askFailure,json:async()=>{if(askFailure===502)throw Error("Bad JSON");return {error:"API service unavailable (503)"};}};return {ok:true,json:async()=>path==="/api/chatgpt/status"?{connected:false,state:"disconnected",accounts:[]}:path==="/api/ask"?{answer:"Test answer"}:next}},console};
vm.createContext(context);vm.runInContext(fs.readFileSync("web/app.js","utf8"),context);
(async()=>{
assert.match($("code").value,/printf/);
$("new").click();assert.equal($("tabs").children.length,2);assert.equal($("code").value,"");
$("code").value="int main(void) { return 0; }";$("code").oninput();
$("file-list").children[0].click();assert.match($("code").value,/printf/);
$("file-list").children[1].click();assert.match($("code").value,/return 0/);
$("tabs").children[1].children[1].click();assert.equal($("tabs").children.length,1);
$("code").value='#include <stdio.h>\nint main(void) {\n  int total=20;\n  printf("%d", totla);\n  return 0;\n}';$("code").oninput();
next={output:"  ========== FMB ERROR ==========\n  Message     : Unknown name 'totla'\n  Suggestion  : Did you mean 'total'?\n  Try        : printf(\"%d\", total);\n  --> /tmp/demo.c:4:16\n",exit:1,elapsed:.1,status:"Error"};
await $("check").click();assert.equal($("apply-fix").hidden,false);assert.equal($("problems").hidden,false);$("apply-fix").click();assert.match($("code").value,/printf\("%d", total\)/);assert.equal($("apply-fix").hidden,true);
$("code").value=$("code").value.replace('printf("%d", total)','printf("%d", totla)');$("code").oninput();await $("check").click();$("code").value+="\n";$("code").oninput();assert.equal($("apply-fix").hidden,true);
await $("run").click();assert.equal($("apply-fix").hidden,true);assert.equal($("output").hidden,false);
$("ai").click();$("api-key").value="fake-test-key";$("api-model").value="gpt-test";await $("send-ai").click();assert.equal($("ai-answer").textContent,"Test answer");assert.equal(calls.at(-1).path,"/api/ask");$("mode-api").click();assert.equal($("plan-pane").hidden,true);assert.equal($("api-pane").hidden,false);
askFailure=503;await $("send-ai").click();assert.match($("ai-answer").textContent,/API request failed.*503/);
askFailure=502;await $("send-ai").click();assert.match($("ai-answer").textContent,/API request failed.*502/);
$("mode-chatgpt").click();assert.equal($("api-pane").hidden,true);$("forget-key").click();assert.equal($("api-key").value,"");
console.log("PASS: enhanced workbench mock DOM: tabs and close, retained source, exact native diagnostic fix, stale-fix invalidation, no runtime-output fix, explicit API call and key clearing.");
})().catch(e=>{console.error(e);process.exitCode=1});

