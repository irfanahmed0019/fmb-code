"use strict";
const assert=require("node:assert/strict"), fs=require("node:fs"), vm=require("node:vm");
const elements=new Map(), events=[];let requests=[],copied="",opened="",nextStatus="Passed";
function el(id){if(!elements.has(id))elements.set(id,{id,value:"",checked:false,disabled:false,textContent:"",innerHTML:"",selectionStart:0,scrollTop:0,scrollLeft:0,scrollIntoView(){this.revealed=true},setSelectionRange(a,b){this.selectionStart=a;this.selectionEnd=b},click(){return this.onclick?.()},select(){},showModal(){this.open=true},close(){this.open=false},setRangeText(){},style:{}});return elements.get(id);}
el("lang").value="c";el("distro").value="Debian";el("filename").value="demo.c";
const context={document:{getElementById:el,querySelector(){return {content:"test-token"}},createElement(){return {click(){events.push("download")}}},addEventListener(){}},window:{addEventListener(){},open(url){opened=url}},navigator:{clipboard:{async writeText(t){copied=t}}},confirm(){return true},alert(){},setTimeout(){},URL:{createObjectURL(){return "blob:test"},revokeObjectURL(){}},Blob:class Blob{},fetch:async(path,req)=>{requests.push({path,payload:JSON.parse(req.body),headers:req.headers});return {ok:true,json:async()=>path.endsWith("stop")?{stopped:true}:{output:"RESULT 14",exit:0,elapsed:.2,status:nextStatus}}},console};
vm.createContext(context);vm.runInContext(fs.readFileSync("web/app.js","utf8"),context);
(async()=>{
assert.match(el("code").value,/printf/);assert.match(el("highlight").innerHTML,/class="kw"/);
await el("run").click();assert.equal(requests.at(-1).payload.mode,"run");assert.match(el("output").textContent,/RESULT 14/);
await el("check").click();assert.equal(requests.at(-1).payload.mode,"check");
await el("tokens").click();assert.equal(requests.at(-1).payload.mode,"tokens");
nextStatus="Optional tools missing";el("show-settings").checked=true;await el("doctor").click();assert.equal(requests.at(-1).payload.mode,"doctor");assert.equal(el("result").textContent,"Optional tools missing");assert.ok(el("output").revealed);assert.equal(el("show-settings").checked,false);assert.equal(el("output").scrollTop,0);
el("safe").checked=true;el("safe").onchange();el("gcc").checked=true;el("gcc").onchange();assert.equal(el("safe").checked,false);
el("safe").checked=true;el("safe").onchange();assert.equal(el("gcc").checked,false);
el("lang").value="java";el("lang").onchange();assert.equal(el("filename").value,"Main.java");assert.match(el("code").value,/class Main/);
el("save").click();assert.ok(events.includes("download"));
el("prompt").scrollTop=100;el("ai").click();assert.ok(el("aidialog").open);assert.equal(el("prompt").scrollTop,0);assert.equal(el("prompt").selectionStart,0);assert.match(el("prompt").value,/Main.java/);await el("copy-ai").click();assert.match(copied,/class Main/);assert.equal(opened,"https://chatgpt.com/");
el("close-ai").click();assert.equal(el("aidialog").open,false);
el("clear").click();assert.equal(el("output").textContent,"");
assert.equal(requests[0].headers["X-Studio-Token"],"test-token");
el("filename").value="changed.cpp";el("filename").oninput();assert.equal(el("lang").value,"cpp");assert.equal(el("gcc").disabled,true);
el("filename").value="changed.c";el("filename").oninput();assert.equal(el("lang").value,"c");assert.equal(el("gcc").disabled,false);
el("gcc").checked=true;await el("tokens").click();assert.equal(requests.at(-1).payload.gcc,false);
el("filename").value="NUL.c";const count=requests.length;await el("run").click();assert.equal(requests.length,count);assert.equal(el("result").className,"status status-error");
el("filename").value="demo.c";el("code").value="a".repeat(41000);el("code").oninput();assert.equal(el("highlight").innerHTML,"");
console.log("PASS: editor logic checks, output reveal, optional status, prompt reset (mock DOM + API; not browser integration)");
})().catch(e=>{console.error(e);process.exitCode=1;});
