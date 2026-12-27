"use strict";
const assert=require("node:assert/strict"), fs=require("node:fs"), vm=require("node:vm");
const source=fs.readFileSync("web/app.js","utf8").split("/* Only the explicitly allowlisted appearance setting")[1].split("*/").slice(1).join("*/").split("/* Two clearly named assistant modes")[0];
let stored=new Map(),writes=[];
const storage={getItem(k){return stored.get(k)||null},setItem(k,v){writes.push([k,v]);stored.set(k,v)}};
function boot(localStorage=storage){
 const theme={value:"",addEventListener(name,fn){this[name]=fn}},root={dataset:{}};
 vm.runInNewContext(source,{$:()=>theme,document:{documentElement:root},localStorage});
 return {theme,root,select(v){theme.value=v;theme.change()}};
}
let x=boot();assert.equal(x.root.dataset.theme,"professional");assert.equal(writes.length,0);
x.select("neon");assert.equal(x.root.dataset.theme,"neon");assert.deepEqual(writes.at(-1),["fmb-studio-theme","neon"]);
x=boot();assert.equal(x.theme.value,"neon");assert.equal(x.root.dataset.theme,"neon");
x.select("api-key-not-a-theme");assert.equal(x.root.dataset.theme,"professional");assert.deepEqual(writes.at(-1),["fmb-studio-theme","professional"]);
stored.set("fmb-studio-theme","invalid");x=boot();assert.equal(x.root.dataset.theme,"professional");
x=boot({getItem(){throw Error("blocked")},setItem(){throw Error("blocked")}});x.select("neon");assert.equal(x.root.dataset.theme,"neon");
assert.ok(writes.every(([k,v])=>k==="fmb-studio-theme"&&["professional","neon"].includes(v)));
console.log("PASS: theme default, switching, reload persistence, invalid-value normalization, blocked storage and theme-only allowlist.");
