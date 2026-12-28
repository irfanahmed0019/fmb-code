
const assert=require("node:assert/strict");
const W=require('./web/workspace.js');
function error(name){const e=new Error(name);e.name=name;return e}
let clock=1;
function blob(value,name="entry",relative=""){
  const b=new Blob([value]);Object.defineProperties(b,{name:{value:name},lastModified:{value:clock++,configurable:true},webkitRelativePath:{value:relative}});return b;
}
class FakeFile {
  constructor(name,value=""){this.name=name;this.kind="file";this.value=blob(value,name);}
  async getFile(){return this.value;}
  async createWritable(){
    let p;
    const that=this;return{
      async write(v){p=new Blob([v]);},
      async close(){const v=p||new Blob();Object.defineProperty(v,"lastModified",{value:clock++});that.value=v;},
      async abort(){}
    };
  }
  async isSameEntry(h){return h===this;}
}
class FakeDir {
  constructor(name){this.name=name;this.kind="directory";this.children=new Map();this.permission="granted";this.nextPermission="granted";}
  async queryPermission(){return this.permission;}
  async requestPermission(){return this.permission=this.nextPermission;}
  async *entries(){for(const e of this.children)yield e;}
  async getFileHandle(n,{create=false}={}){
    let h=this.children.get(n);
    if(h&&h.kind!=="file")throw error("TypeMismatchError");
    if(!h&&!create)throw error("NotFoundError");
    if(!h){h=new FakeFile(n);this.children.set(n,h);}
    return h;
  }
  async getDirectoryHandle(n,{create=false}={}){
    let h=this.children.get(n);
    if(h&&h.kind!=="directory")throw error("TypeMismatchError");
    if(!h&&!create)throw error("NotFoundError");
    if(!h){h=new FakeDir(n);this.children.set(n,h);}
    return h;
  }
  async removeEntry(n,{recursive=false}={}){
    const h=this.children.get(n);if(!h)throw error("NotFoundError");
    if(h.kind==="directory"&&h.children.size&&!recursive)throw error("InvalidModificationError");
    this.children.delete(n);
  }
}
(async()=>{
  const w=new W();
  assert.equal(w.mode,"scratch");
  for(const p of ["../x","/x","a//b","a\\b","a/../b","a\0b"])assert.throws(()=>W.normalize(p));
  assert.equal(W.normalize(""),"");
  await w.createFolder("src");await w.createFolder("src/nested");
  await w.createFile("src/nested/main.c");
  assert.equal(await w.read("src/nested/main.c"),"");
  await w.write("src/nested/main.c","hello");
  await assert.rejects(w.createFile("src/nested/main.c","overwrite"));
  assert.equal(await w.read("src/nested/main.c"),"hello");
  await assert.rejects(w.createFile("bad?.txt"));
  await assert.rejects(w.createFolder("x/absent"));
  await w.rename("src/nested","src/renamed");
  assert.equal(await w.read("src/renamed/main.c"),"hello");
  await assert.rejects(w.remove("src"));
  await w.remove("src",{recursive:true});
  assert.equal(w.entries.length,0);
  const list=Array.from({length:500},(_,i)=>blob("file "+i,"main"+i+".c","project/src/nested/main"+i+".c"));
  await w.importFolder(list);
  assert.equal(w.mode,"import");assert.equal(w.entries.length,502);
  assert.equal(await w.read("src/nested/main499.c"),"file 499");
  await assert.rejects(w.importFolder([blob("n","x","project/../x")]));
  assert.equal(w.entries.length,502);
  const added=await w.importFiles([blob("x","x.txt"),blob("y","y.txt")],"src");
  assert.deepEqual(added,["src/x.txt","src/y.txt"]);
  await assert.rejects(w.importFiles([blob("z","z.txt"),blob("bad","x.txt")],"src"));
  assert(!w.entries.some(e=>e.path==="src/z.txt"));
  const native=new FakeDir("project");
  native.permission="prompt";native.nextPermission="denied";
  global.showDirectoryPicker=async()=>native;
  assert.equal(await w.openNative(),false);
  assert.equal(w.mode,"import");assert(w.needsPermission);
  assert.equal(await w.reconnect(),false);
  assert.equal(w.entries.length,504);
  native.nextPermission="granted";
  assert.equal(await w.reconnect(),true);
  assert.equal(w.mode,"native");
  await w.createFolder("src");
  await w.createFolder("src/nested");
  await w.createFile("src/nested/a.c");
  assert.equal(await w.read("src/nested/a.c"),"");
  await w.write("src/nested/a.c","native");
  const h=await (await (await native.getDirectoryHandle("src")).getDirectoryHandle("nested")).getFileHandle("a.c");
  h.value=blob("external","a.c");
  await assert.rejects(w.write("src/nested/a.c","overwrite"),/outside Studio/);
  assert.equal(await w.read("src/nested/a.c"),"external");
  const unchangedStamp=h.value.lastModified;h.value=blob("EXTERNAL","a.c");Object.defineProperty(h.value,"lastModified",{value:unchangedStamp,configurable:true});
  await assert.rejects(w.write("src/nested/a.c","overwrite"),/outside Studio/);
  assert.equal(await w.read("src/nested/a.c"),"EXTERNAL");
  h.value=blob("external","a.c");assert.equal(await w.read("src/nested/a.c"),"external");
  await w.rename("src/nested/a.c","src/nested/b.c");
  assert.equal(await w.read("src/nested/b.c"),"external");
  await assert.rejects(w.read("src/nested/a.c"));
  await assert.rejects(w.rename("src/nested","src/folder"),/not supported/);
  await assert.rejects(w.createFile("src/nested/b.c","overwrite"));
  assert.equal(await w.read("src/nested/b.c"),"external");
  await w.importFiles([blob("abc","x.txt"),blob("def","y.txt")],"src");
  assert.equal(await w.read("src/x.txt"),"abc");
  await assert.rejects(w.remove("src"));
  const f=await native.getFileHandle("binary.dat",{create:true});
  f.value=blob(new Uint8Array([0,255]),"binary.dat");
  await w.refresh();await assert.rejects(w.read("binary.dat"),/UTF-8|Binary/);
  await w.remove("src",{recursive:true});
  assert.deepEqual(w.entries.map(e=>e.path),["binary.dat"]);
  await assert.rejects(w.remove(""));
  await w.close();assert.equal(w.mode,"scratch");
  console.log("PASS workspace smoke: safe paths, scratch nested folder, blank file, collision, rename/delete, 500-file import, atomic validation, denied reconnect preserves workspace, native create/read/write/rename, external changes, bulk import, binary guard");
})().catch(e=>{console.error(e);process.exitCode=1});

