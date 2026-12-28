const languages=[
 ['C','c','c','GCC','printf("%d",totla);',"Unknown name 'totla'",'C','#92beff'],
 ['Python','py','p','Python 3','print(totla)',"NameError: name 'totla' is not defined",'Py','#ffcf64'],
 ['Rust','rs','r','rustc','println!("{}",totla);',"Cannot find value 'totla' in this scope",'R','#ff9774'],
 ['Java','java','j','javac + java','System.out.println(totla);',"Cannot find symbol 'totla'",'J','#ff7765'],
 ['C++','cpp','cpp','G++','printf("%d",totla);',"'totla' was not declared in this scope",'C⁺⁺','#92b6ff']
];
let active=0, fixed=false;
function render(){
 const [name,ext,alias,tool,line,message]=languages[active];
 const file=(ext==='java'?'Typo':'typo')+'.'+ext;
 $('command').textContent='fmb'+alias+' '+file;
 const corrected=line.replace('totla','<span class="good">total</span>');
 $('diagnostic').innerHTML=fixed?
 '<strong>✓ Correction applied</strong><br>'+corrected+'<br><br>Output: 50':
 '<b class="error">FMB ERROR</b> &nbsp;'+message+'<br>'+line.replace('totla','<span class="error">totla</span>')+'<br><br><b class="note">Suggestion :</b> Did you mean <span class="good">total</span>?<br><b class="good">Try :</b> '+corrected;
 $('fix').textContent=fixed?'Reset example':'Apply suggestion';
 [...$('tabs').children].forEach((b,i)=>b.setAttribute('aria-pressed',i===active));
}
languages.forEach(([name,,,,,,icon,color],i)=>{
 const b=document.createElement('button');
 b.innerHTML='<b aria-hidden="true" style="color:'+color+'">'+icon+'</b>'+name;
 b.onclick=()=>{active=i;fixed=false;render()};$('tabs').append(b);
});
$('fix').onclick=()=>{fixed=!fixed;render()};render();

if(location.hash==="#benchmarks")location.replace("/benchmarks/");
