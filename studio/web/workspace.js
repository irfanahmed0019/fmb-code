/* FMB Studio workspace. All filesystem authority remains in this browser.
 * Only a FileSystemDirectoryHandle is persisted, not text, paths or API keys. */
(function (root, factory) {
  const Workspace = factory(root);
  if (typeof module === "object" && module.exports) module.exports = Workspace;
  else root.FMBWorkspace = Workspace;
})(typeof globalThis === "object" ? globalThis : this, function (env) {
  "use strict";
  const MAX_ENTRIES = 20000, MAX_DEPTH = 64, MAX_PATH = 4096;
  const MAX_TEXT = 2 * 1024 * 1024, MAX_RENAME = 64 * 1024 * 1024;
  const BINARY = /\.(?:png|jpe?g|webp|gif|ico|bmp|tiff?|pdf|zip|tar|gz|bz2|xz|7z|rar|mp[34]|m4a|wav|ogg|avi|mkv|mov|woff2?|ttf|otf|exe|dll|so|dylib|o|a|class|jar|wasm|bin|sqlite3?|db|psd|xcf|docx?|xlsx?|pptx?)$/i;
  const DB = "fmb-studio-workspace-v1", STORE = "handles", KEY = "root";
  const isNotFound = e => e && e.name === "NotFoundError";
  const isMismatch = e => e && e.name === "TypeMismatchError";
  const basename = p => p.slice(p.lastIndexOf("/") + 1);
  const parentOf = p => p.includes("/") ? p.slice(0, p.lastIndexOf("/")) : "";
  const childOf = (p, base) => p === base || p.startsWith(base + "/");
  const join = (p, n) => p ? p + "/" + n : n;
  const fileInfo = (path, kind, size) => {
    const item = {path, name: basename(path), kind, editable: kind === "file" && !BINARY.test(path)};
    if (size !== undefined) { item.size = size; if (size > MAX_TEXT) item.editable = false; }
    return item;
  };
  function normalize(path, allowRoot = false) {
    if (allowRoot && path === "") return "";
    if (typeof path !== "string" || !path || path.length > MAX_PATH || path.includes("\\") || /[\u0000-\u001f\u007f]/.test(path))
      throw new Error("Use a safe relative workspace path.");
    const parts = path.split("/");
    if (parts.length > MAX_DEPTH || parts.some(p => !p || p === "." || p === ".."))
      throw new Error("Path must stay inside the workspace (maximum 64 levels).");
    return path;
  }
  function validNewName(name) {
    normalize(name);
    if (name.includes("/") || /[<>:"|?*]/.test(name) || /[ .]$/.test(name) ||
        /^(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\.|$)/i.test(name))
      throw new Error("Choose a filename or folder name allowed on Windows and Linux.");
    return name;
  }
  function textBytes(text) {
    if (typeof text !== "string") throw new Error("Source must be text.");
    const bytes = new TextEncoder().encode(text);
    if (bytes.byteLength > MAX_TEXT) throw new Error("Editor limit: 2 MiB per file.");
    if (text.includes("\u0000")) throw new Error("Binary files cannot be edited as text.");
    return bytes;
  }
  async function decode(file) {
    if (typeof file === "string") { textBytes(file); return file; }
    if (file.size > MAX_TEXT) throw new Error("Editor limit: 2 MiB per file. This file is listed but cannot be opened as text.");
    const bytes = await file.arrayBuffer();
    if (bytes.byteLength > MAX_TEXT) throw new Error("Editor limit: 2 MiB per file.");
    let text;
    try { text = new TextDecoder("utf-8", {fatal: true, ignoreBOM: true}).decode(bytes); }
    catch (_) { throw new Error("This file is not valid UTF-8 text. It will not be modified."); }
    if (text.includes("\u0000")) throw new Error("Binary files cannot be edited as text.");
    return text;
  }
  function sameMeta(a,b) { return a && a.size === b.size && a.lastModified === b.lastModified; }
  async function fingerprint(text) {
    if(env.crypto?.subtle?.digest) {
      const digest=await env.crypto.subtle.digest("SHA-256",new TextEncoder().encode(text));
      return Array.from(new Uint8Array(digest),b=>b.toString(16).padStart(2,"0")).join("");
    }
    return text; // In-memory exact fallback, never persisted.
  }
  async function sameBytes(a,b) {
    if (a.size !== b.size) return false;
    // Compare in bounded chunks: no full binary copy held in memory.
    const chunk = 1024*1024;
    for (let offset = 0; offset < a.size; offset += chunk) {
      const x = new Uint8Array(await a.slice(offset,offset+chunk).arrayBuffer());
      const y = new Uint8Array(await b.slice(offset,offset+chunk).arrayBuffer());
      if (x.length !== y.length) return false;
      for (let i=0; i<x.length; i++) if(x[i]!==y[i]) return false;
    }
    return true;
  }
  function withStore(mode, operation) {
    if (!env.indexedDB) return Promise.reject(new Error("Browser storage is unavailable."));
    return new Promise((resolve,reject) => {
      const request = env.indexedDB.open(DB,1);
      request.onupgradeneeded = () => { if(!request.result.objectStoreNames.contains(STORE)) request.result.createObjectStore(STORE); };
      request.onerror = () => reject(request.error || new Error("Workspace storage could not be opened."));
      request.onblocked = () => reject(new Error("Workspace storage is blocked by another tab."));
      request.onsuccess = () => {
        const db = request.result;
        let tx, q;
        try { tx = db.transaction(STORE,mode); q = operation(tx.objectStore(STORE)); }
        catch (error) { db.close(); reject(error); return; }
        tx.oncomplete = () => { db.close(); resolve(q ? q.result : undefined); };
        tx.onerror = () => { db.close(); reject(tx.error || new Error("Workspace storage failed.")); };
        tx.onabort = () => { db.close(); reject(tx.error || new Error("Workspace storage was aborted.")); };
      };
    });
  }
  async function permission(handle, ask) {
    const method = ask ? "requestPermission" : "queryPermission";
    if (typeof handle[method] !== "function") return true; // Origin-private handles require no user prompt.
    return await handle[method]({mode:"readwrite"}) === "granted";
  }
  async function find(parent,name) {
    try { return await parent.getFileHandle(name); }
    catch (e) { if (!isNotFound(e) && !isMismatch(e)) throw e; }
    try { return await parent.getDirectoryHandle(name); }
    catch (e) { if (!isNotFound(e) && !isMismatch(e)) throw e; }
    return null;
  }
  async function directory(rootHandle,path) {
    normalize(path,true);
    let handle = rootHandle;
    for (const part of path ? path.split("/") : []) handle = await handle.getDirectoryHandle(part);
    return handle;
  }
  async function entry(rootHandle,path) {
    normalize(path);
    const dir = await directory(rootHandle,parentOf(path));
    const h = await find(dir,basename(path));
    if (!h) throw new Error("Workspace entry no longer exists: " + path);
    return h;
  }
  async function writable(handle,data) {
    const stream = await handle.createWritable();
    try { await stream.write(data); await stream.close(); }
    catch(e) { try { await stream.abort(); } catch(_){} throw e; }
  }
  async function exclusiveFile(dir,name,data) {
    if (await find(dir,name)) throw new Error("An entry already exists: " + name);
    // The native File System Access API has no O_EXCL; reverify the returned
    // handle, and refuse to overwrite if another process created nonempty data.
    const h = await dir.getFileHandle(name,{create:true});
    const before = await h.getFile();
    if (before.size !== 0) throw new Error("An entry appeared during creation; no existing file was overwritten: " + name);
    if (data !== "" && data !== undefined) {
      if (typeof data === "string" && !data.length) return h;
      await writable(h,data);
    }
    return h;
  }
  async function scan(handle) {
    const entries = [], warnings = [];
    let limited = false, omitted = 0;
    async function visit(dir,prefix,depth) {
      if (depth >= MAX_DEPTH) { limited = true; return; }
      try {
        for await (const [name,h] of dir.entries()) {
          if (entries.length >= MAX_ENTRIES) { limited = true; break; }
          let p;
          try { p = normalize(join(prefix,name)); }
          catch (_) { omitted++; continue; }
          if (h.kind === "directory") {
            entries.push(fileInfo(p,"directory"));
            await visit(h,p,depth+1);
          } else if (h.kind === "file") entries.push(fileInfo(p,"file"));
          else omitted++;
        }
      } catch (_) {
        if (!prefix) throw new Error("Cannot read the selected folder. Reconnect or choose it again.");
        if (warnings.length<12) warnings.push("Cannot list: " + prefix);
      }
    }
    await visit(handle,"",0);
    if (limited) warnings.push("Tree limited to " + MAX_ENTRIES + " entries / " + MAX_DEPTH + " levels. Open a narrower folder to see omitted entries.");
    if (omitted) warnings.push(omitted + " unsafe or unsupported paths omitted.");
    entries.sort((a,b)=>a.path.localeCompare(b.path));
    return {entries,warnings};
  }
  class FMBWorkspace {
    constructor() {
      this.mode="scratch"; this.name="Workspace"; this.entries=[]; this.warnings=[];
      this.needsPermission=false; this.pendingName="";
      this._files=new Map(); this._handle=null; this._pending=null;
      this._baselines=new Map(); this._busy=false; this._persistWarning="";
    }
    static supportsNative() { return typeof env.showDirectoryPicker === "function"; }
    static normalize(path) { return normalize(path,true); }
    static get maxTextBytes() { return MAX_TEXT; }
    static get maxEntries() { return MAX_ENTRIES; }
    async _op(task) {
      if(this._busy) throw new Error("Another workspace operation is in progress.");
      this._busy=true;
      try { return await task(); } finally { this._busy=false; }
    }
    _warn(msg) { if(!this.warnings.includes(msg)) this.warnings.push(msg); }
    async _save(handle) {
      try {
        if(handle) await withStore("readwrite",s=>s.put(handle,KEY));
        else await withStore("readwrite",s=>s.delete(KEY));
        this._persistWarning="";
      } catch (_) {
        this._persistWarning="Folder permission could not be remembered in browser storage; reconnect after reloading.";
        this._warn(this._persistWarning);
      }
    }
    async _activate(handle, persist=true) {
      // Validate read permission and scan before clearing any existing workspace.
      if(!handle || handle.kind !== "directory") throw new Error("Select a folder.");
      const result=await scan(handle);
      this._handle=handle; this._pending=null; this._files=new Map(); this._baselines.clear();
      this.mode="native"; this.name=handle.name || "Folder";
      this.entries=result.entries; this.warnings=result.warnings;
      this.needsPermission=false; this.pendingName="";
      if(persist) await this._save(handle);
      if(this._persistWarning) this._warn(this._persistWarning);
      return true;
    }
    _pendingHandle(handle) {
      this._pending=handle; this.needsPermission=true; this.pendingName=handle.name||"Folder";
      this._warn("Reconnect to " + this.pendingName + " before using its files.");
      return false;
    }
    async openNative() {
      return this._op(async () => {
        if (!FMBWorkspace.supportsNative()) throw new Error("Real folder access is unavailable here. Use Import folder for a temporary copy.");
        const handle=await env.showDirectoryPicker({mode:"readwrite",id:"fmb-studio"});
        if(!await permission(handle,false)) return this._pendingHandle(handle);
        return this._activate(handle);
      });
    }
    async restore() {
      return this._op(async () => {
        let handle;
        try { handle=await withStore("readonly",s=>s.get(KEY)); }
        catch (_) { return false; }
        if (!handle || handle.kind!=="directory") return false;
        try {
          if (!await permission(handle,false)) return this._pendingHandle(handle);
          return await this._activate(handle,false);
        } catch (_) {
          return this._pendingHandle(handle);
        }
      });
    }
    async reconnect() {
      return this._op(async () => {
        const handle=this._pending || this._handle;
        if(!handle) throw new Error("No folder to reconnect. Choose Open Folder.");
        try {
          // Call requestPermission directly from the user's button action.
          if(!await permission(handle,true)) return this._pendingHandle(handle);
          // Reconnecting the existing root must retain the current baselines.
          if(handle===this._handle && this.mode==="native") {
            const result=await scan(handle);
            this.entries=result.entries;this.warnings=result.warnings;this.needsPermission=false;this.pendingName="";this._pending=null;
            await this._save(handle);
            return true;
          }
          return await this._activate(handle);
        } catch(_) { return this._pendingHandle(handle); }
      });
    }
    async close() {
      return this._op(async () => {
        this.mode="scratch"; this.name="Workspace"; this.entries=[];this.warnings=[];
        this.needsPermission=false;this.pendingName="";this._handle=null;this._pending=null;
        this._files=new Map();this._baselines.clear();
        await this._save(null);
        return true;
      });
    }
    _memoryEntries() {
      this.entries=[...this._files.entries()].map(([p,item])=>fileInfo(p,item.kind,
         item.kind==="file" ? (typeof item.value==="string" ? textBytes(item.value).length : item.value.size) : undefined))
        .sort((a,b)=>a.path.localeCompare(b.path));
      return this.entries;
    }
    _memoryDir(path) {
      normalize(path,true);
      if (path && this._files.get(path)?.kind !== "directory")
        throw new Error("Parent folder does not exist: " + path);
    }
    _memoryEntry(path) {
      const item=this._files.get(normalize(path));
      if(!item) throw new Error("Workspace entry no longer exists: " + path);
      return item;
    }
    async _refresh() {
      if(this.mode!=="native") return this._memoryEntries();
      try {
        const result=await scan(this._handle);
        this.entries=result.entries;this.warnings=result.warnings;
        if(this._persistWarning) this._warn(this._persistWarning);
        return this.entries;
      } catch(e) {
        if(e.name==="NotAllowedError" || e.name==="SecurityError" || e.message.includes("Cannot read the selected"))
          this._pendingHandle(this._handle);
        throw e;
      }
    }
    async refresh() { return this._op(()=>this._refresh()); }
    async _refreshAfterMutation() {
      try { return await this._refresh(); }
      catch(_) { this._warn("Change completed, but the folder could not be refreshed. Reconnect or Refresh Explorer."); return this.entries; }
    }
    _updateListSize(path,size,editable) {
      const item=this.entries.find(x=>x.path===path);
      if(item) {item.size=size;item.editable=editable;}
    }
    async importFolder(input) {
      return this._op(async () => {
        const files=Array.from(input||[]);
        if(!files.length) throw new Error("No files were selected. Empty folders cannot be imported by this browser.");
        const map=new Map();
        const first=files[0].webkitRelativePath||files[0].name;
        const rootName=first.includes("/")?first.split("/")[0]:"Imported folder";
        for(const f of files) {
          const raw=f.webkitRelativePath||f.name;
          let path=normalize(raw);
          if(raw.includes("/")) {
            if(raw.split("/")[0]!==rootName) throw new Error("Choose files from a single folder.");
            path=normalize(raw.slice(rootName.length+1));
          }
          const parts=path.split("/");
          for(let i=1;i<parts.length;i++) {
            const dir=parts.slice(0,i).join("/");
            if(map.has(dir) && map.get(dir).kind!=="directory") throw new Error("Folder import contains conflicting paths: "+dir);
            map.set(dir,{kind:"directory"});
          }
          if(map.has(path)) throw new Error("Folder import contains duplicate paths: "+path);
          map.set(path,{kind:"file",value:f});
          if(map.size>MAX_ENTRIES) throw new Error("Import exceeds "+MAX_ENTRIES+" entries. Choose a narrower folder; nothing was replaced.");
        }
        this._files=map;this.mode="import";this.name=rootName;this._handle=null;this._pending=null;
        this.needsPermission=false;this.pendingName="";this._baselines.clear();this.warnings=["Imported copy only. Changes are not written to the original folder; download modified files."];
        this._memoryEntries();await this._save(null);
        return this.entries;
      });
    }
    async read(path) {
      path=normalize(path);
      if(BINARY.test(path)) throw new Error("This binary file is listed but cannot be opened as text.");
      if(this.mode==="native") {
        const h=await entry(this._handle,path);
        if(h.kind!=="file") throw new Error("Select a file, not a folder.");
        const f=await h.getFile();let text;
        try {text=await decode(f);}catch(e){this._updateListSize(path,f.size,false);throw e;}
        this._updateListSize(path,f.size,true);
        this._baselines.set(path,{size:f.size,lastModified:f.lastModified,fingerprint:await fingerprint(text)});
        return text;
      }
      const item=this._memoryEntry(path);
      if(item.kind!=="file") throw new Error("Select a file, not a folder.");
      return decode(item.value);
    }
    async write(path,text) {
      return this._op(async () => {
        path=normalize(path); const data=textBytes(text);
        if(BINARY.test(path)) throw new Error("Binary files cannot be edited as text.");
        if(this.mode==="native") {
          const h=await entry(this._handle,path);
          if(h.kind!=="file") throw new Error("Select a file, not a folder.");
          const previous=await h.getFile(), baseline=this._baselines.get(path);
          if(!baseline) throw new Error("Open this file before saving so Studio can detect external changes.");
          if(!sameMeta(baseline,previous))
            throw new Error("This file changed outside Studio. Reopen it before saving; disk contents were not replaced.");
          const previousText=await decode(previous); // Refuse to overwrite unexpected binary / oversized data.
          if(baseline?.fingerprint!==undefined && baseline.fingerprint!==await fingerprint(previousText))
            throw new Error("This file changed outside Studio. Reopen it before saving; disk contents were not replaced.");
          await writable(h,data);
          const saved=await h.getFile();this._baselines.set(path,{size:saved.size,lastModified:saved.lastModified,fingerprint:await fingerprint(text)});
          this._updateListSize(path,saved.size,true);
        } else {
          const item=this._memoryEntry(path);
          if(item.kind!=="file") throw new Error("Select a file, not a folder.");
          item.value=text;
        }
        await this._refreshAfterMutation();
        return true;
      });
    }
    async createFile(path,text="") {
      return this._op(async () => {
        path=normalize(path);validNewName(basename(path));textBytes(text);
        if(this.mode==="native") {
          const dir=await directory(this._handle,parentOf(path));
          const h=await exclusiveFile(dir,basename(path),text);
          const f=await h.getFile();this._baselines.set(path,{size:f.size,lastModified:f.lastModified,fingerprint:await fingerprint(text)});
          this.entries.push(fileInfo(path,"file",f.size));
        } else {
          this._memoryDir(parentOf(path));
          if(this._files.has(path)) throw new Error("An entry already exists: "+path);
          if(this._files.size>=MAX_ENTRIES) throw new Error("Workspace entry limit reached.");
          this._files.set(path,{kind:"file",value:text});
        }
        await this._refreshAfterMutation();
        return path;
      });
    }
    async createFolder(path) {
      return this._op(async () => {
        path=normalize(path);const name=validNewName(basename(path));
        if(this.mode==="native") {
          const dir=await directory(this._handle,parentOf(path));
          if(await find(dir,name)) throw new Error("An entry already exists: "+path);
          await dir.getDirectoryHandle(name,{create:true});
          this.entries.push(fileInfo(path,"directory"));
        } else {
          this._memoryDir(parentOf(path));
          if(this._files.has(path)) throw new Error("An entry already exists: "+path);
          if(this._files.size>=MAX_ENTRIES) throw new Error("Workspace entry limit reached.");
          this._files.set(path,{kind:"directory"});
        }
        await this._refreshAfterMutation();
        return path;
      });
    }
    async importFiles(input,parentPath="") {
      return this._op(async () => {
        const files=Array.from(input||[]), dirPath=normalize(parentPath,true), names=new Set();
        const pairs=files.map(f=>{
          const name=validNewName(f.name), path=normalize(join(dirPath,name));
          if(names.has(name)) throw new Error("Duplicate selected filename: "+name);
          names.add(name); return {path,name,file:f};
        });
        if(this.mode!=="native") {
          this._memoryDir(dirPath);
          if(this._files.size+pairs.length>MAX_ENTRIES) throw new Error("Import exceeds "+MAX_ENTRIES+" entries; nothing was added.");
          for(const p of pairs) if(this._files.has(p.path)) throw new Error("An entry already exists: "+p.path);
          for(const p of pairs) this._files.set(p.path,{kind:"file",value:p.file});
        } else {
          const dir=await directory(this._handle,dirPath);
          for(const p of pairs) if(await find(dir,p.name)) throw new Error("An entry already exists: "+p.path);
          const created=[];
          try {
            for(const p of pairs) {
              const h=await exclusiveFile(dir,p.name,p.file);created.push(p.path);
              const copied=await h.getFile();this._baselines.set(p.path,{size:copied.size,lastModified:copied.lastModified});
              this.entries.push(fileInfo(p.path,"file",copied.size));
            }
          } catch(e) {
            const err=new Error("Import stopped after "+created.length+" file(s): "+e.message+"; inspect the folder for any partially created destination. Existing files were not intentionally overwritten.");
            err.createdPaths=created;try{await this._refresh();}catch(_){} throw err;
          }
        }
        await this._refreshAfterMutation();
        return pairs.map(p=>p.path);
      });
    }
    async rename(oldPath,newPath) {
      return this._op(async () => {
        oldPath=normalize(oldPath);newPath=normalize(newPath);validNewName(basename(newPath));
        if(oldPath===newPath) return newPath;
        if(childOf(newPath,oldPath)) throw new Error("Cannot move a folder into itself.");
        if(this.mode==="native") {
          const from=await directory(this._handle,parentOf(oldPath)), to=await directory(this._handle,parentOf(newPath));
          const source=await find(from,basename(oldPath));
          if(!source) throw new Error("Original no longer exists: "+oldPath);
          if(await find(to,basename(newPath))) throw new Error("An entry already exists: "+newPath);
          let renamedMeta=null;
          if(source.kind==="directory") {
            if(typeof source.move!=="function") throw new Error("Native directory rename is not supported by this browser. Rename it in the system file manager, then Refresh.");
            // Never emulate folder rename via recursive copy and remove.
            await source.move(to,basename(newPath));
          } else {
            // External filesystem move() is not consistently supported by
            // browsers. Use the same verified copy/delete protocol for files.
            const snapshot=await source.getFile();
            if(snapshot.size>MAX_RENAME) throw new Error("Safe rename limit: 64 MiB. Rename larger files in the system file manager.");
            try {
              const target=await exclusiveFile(to,basename(newPath),snapshot);
              const saved=await target.getFile(), current=await source.getFile();
              if(!sameMeta(snapshot,current) || !await sameBytes(snapshot,current) || !await sameBytes(snapshot,saved))
                throw new Error("Copy or source changed during verification.");
              // Verify the actual source path still points to the original handle.
              const stillThere=await find(from,basename(oldPath));
              if(!stillThere || stillThere.kind!=="file" || (typeof source.isSameEntry==="function" && !await source.isSameEntry(stillThere)))
                throw new Error("Original path changed during rename.");
              await from.removeEntry(basename(oldPath));
              renamedMeta={size:saved.size,lastModified:saved.lastModified};
            } catch(e) {
              try{await this._refresh();}catch(_){}
              throw new Error("Rename could not be completed; the original was not intentionally removed before verification. Inspect both paths: "+e.message);
            }
          }
          // Preserve an opened file's content fingerprint at its new path. A
          // fallback copy has a new timestamp, but a stale editor buffer must
          // still not overwrite data changed outside Studio before the rename.
          for(const [p,b] of [...this._baselines.entries()]) if(childOf(p,oldPath)) {
            this._baselines.delete(p);
            this._baselines.set(newPath+p.slice(oldPath.length),p===oldPath && renamedMeta?{...b,...renamedMeta}:b);
          }
          if(renamedMeta&&!this._baselines.has(newPath)) this._baselines.set(newPath,renamedMeta);
          this.entries=this.entries.map(e=>childOf(e.path,oldPath)?{...e,path:newPath+e.path.slice(oldPath.length),name:basename(newPath+e.path.slice(oldPath.length))}:e);
        } else {
          this._memoryEntry(oldPath);this._memoryDir(parentOf(newPath));
          if(this._files.has(newPath)) throw new Error("An entry already exists: "+newPath);
          const changes=[...this._files].filter(([p])=>childOf(p,oldPath)).map(([p,v])=>[p,normalize(newPath+p.slice(oldPath.length)),v]);
          for(const [,p] of changes) if(this._files.has(p)) throw new Error("An entry already exists: "+p);
          for(const [p] of changes) this._files.delete(p);
          for(const [,p,v] of changes) this._files.set(p,v);
        }
        await this._refreshAfterMutation();
        return newPath;
      });
    }
    async remove(path,{recursive=false}={}) {
      return this._op(async () => {
        path=normalize(path);
        if(this.mode==="native") {
          const dir=await directory(this._handle,parentOf(path));
          if(!await find(dir,basename(path))) throw new Error("Workspace entry no longer exists: "+path);
          // Never recursively delete unless the caller has explicitly enabled it.
          await dir.removeEntry(basename(path),{recursive:recursive===true});
          for(const p of [...this._baselines.keys()]) if(childOf(p,path)) this._baselines.delete(p);
          this.entries=this.entries.filter(e=>!childOf(e.path,path));
        } else {
          this._memoryEntry(path);
          const descendants=[...this._files.keys()].filter(p=>childOf(p,path));
          if(descendants.length>1 && recursive!==true) throw new Error("Folder is not empty. Confirm recursive deletion explicitly.");
          for(const p of descendants) this._files.delete(p);
        }
        await this._refreshAfterMutation();
        return true;
      });
    }
  }
  return FMBWorkspace;
});

