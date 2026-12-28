const examples=[
 ['demo.c','C','C','#9ccaff','#include <stdio.h>\n\nint main(void) {\n    int total = 24 + 26;\n    printf("%d", totla);\n    return 0;\n}'],
 ['demo.py','Python','Py','#ffd87a','total = 24 + 26\nprint(totla)'],
 ['demo.rs','Rust','R','#ff9e71','fn main() {\n    let total = 24 + 26;\n    println!("{}", totla);\n}'],
 ['Demo.java','Java','J','#ff8493','public class Demo {\n    public static void main(String[] args) {\n        int total = 24 + 26;\n        System.out.print(totla);\n    }\n}'],
 ['demo.cpp','C++','C++','#a3baff','#include <iostream>\n\nint main() {\n    int total = 24 + 26;\n    std::cout << totla;\n    return 0;\n}']
];
const drafts=examples.map(e=>e[4]);
let active=0;
const src=$('source');
function sync(){
 $('highlight').style.transform='translate('+-src.scrollLeft+'px,'+-src.scrollTop+'px)';
 $('numbers').style.transform='translateY('+-src.scrollTop+'px)';
}
function position(){
 const lines=src.value.slice(0,src.selectionStart).split('\n');
 $('position').textContent='Ln '+lines.length+', Col '+(lines.at(-1).length+1);
}
function paint(){
 const rows=src.value.split('\n');
 $('numbers').textContent=rows.map((_,i)=>i+1).join('\n');
 const tokens=src.value.split(/(#[^\n]*|"[^"\n]*"|\b(?:int|fn|void|return|let|public|class|static|String)\b|\b\d+\b|\b(?:printf|println|main|print|totla)\b)/g);
 $('highlight').replaceChildren(...tokens.map((token,i)=>{
   if(!(i%2))return document.createTextNode(token);
   const s=document.createElement('span');
   s.textContent=token;
   s.className=token==='totla'?'wrong':/^[#"]/.test(token)?'str':/^\d/.test(token)?'num':/^(print|main)/.test(token)?'fun':'kw';
   return s;
 }));
 position();sync();
}
function msg(title,body,bad=false){
 $('paneltitle').textContent=title;
 $('result').textContent=body;
 $('result').className=bad?'trouble':'';
 $('apply').hidden=true;$('line').textContent='';
 if(!motion.matches)$('result').animate([{opacity:.2,transform:'translateY(5px)'},{opacity:1,transform:'translateY(0)'}],{duration:240});
}
function check(run=false){
 const text=src.value;
 const template=examples[active][4];
 const clean=s=>s.trim().replace(/\r/g,'');
 const match=text.match(/\b(0|[1-9]\d{0,5}) *\+ *(0|[1-9]\d{0,5})\b/);
 const normalized=match?clean(text.replace(match[0],'24 + 26')):'';
 if(normalized!==template && normalized!==template.replace('totla','total')){
    msg('Preview limit','Use Reset to restore the sample. Try changing the two numbers to whole numbers from 0 to 999999, or fix totla.'); return;
 }
 if(normalized.includes('totla')){
   const n=text.split('totla')[0].split('\n').length;
   msg('Problems · 1',"Unknown name 'totla'\nSuggestion : Did you mean total?\nTry : "+text.split('\n')[n-1].trim().replace('totla','total'),true);
   $('line').textContent=examples[active][0]+':'+n;
   $('apply').hidden=false; return;
 }
 if(run)msg('Output',String(Number(match[1])+Number(match[2]))+'\nSample finished.');
 else msg('Problems · 0','No errors in the sample. Press Run to see the sum.');
}
function openFile(i){
 active=i;
 const [file,lang,icon,color]=examples[i];
 $('filename').textContent=file;$('language').textContent=lang;
 src.value=drafts[i];src.setSelectionRange(0,0);src.scrollTop=src.scrollLeft=0;
 [...$('files').children].forEach((b,j)=>b.setAttribute('aria-pressed',i===j));
 paint();check();
}
examples.forEach(([name,lang,icon,color],i)=>{
 const button=document.createElement('button');
 const label=document.createElement('b');
 label.style.color=color;label.textContent=icon;label.ariaHidden='true';
 button.append(label,name);button.onclick=()=>openFile(i);$('files').append(button);
});
src.oninput=()=>{drafts[active]=src.value;paint();msg('Edited','Check or run the sample to update the result.')};
src.onscroll=sync;
src.onkeyup=src.onclick=src.onselect=position;
src.onkeydown=e=>{if((e.ctrlKey||e.metaKey)&&e.key==='Enter'){e.preventDefault();check(true)}};
$('apply').onclick=()=>{
 const i=src.value.indexOf('totla');if(i<0)return;
 src.setRangeText('total',i,i+5,'select');drafts[active]=src.value;
 paint();check();src.focus({preventScroll:true});
};
$('run').onclick=()=>check(true);
$('check').onclick=()=>check();
$('reset').onclick=()=>{drafts[active]=examples[active][4];openFile(active)};
$('save').onclick=()=>{
 const a=document.createElement('a');
 a.href=URL.createObjectURL(new Blob([src.value+'\n'],{type:'text/plain'}));
 a.download=examples[active][0];a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000);
};
for(const system of ['linux','windows']){
 $(system).onclick=()=>{for(const s of ['linux','windows']){
   $(s+'Text').hidden=system!==s;$(s).setAttribute('aria-pressed',system===s);
 }};
}
openFile(0);
