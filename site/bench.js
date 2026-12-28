const results={"py": {"direct": [110.781, 106.746, 100.203, 118.29, 99.31, 108.804, 95.159], "normal": [151.077, 161.031, 148.384, 151.128, 151.472, 165.102, 168.023], "old": [183.906, 203.649, 207.872, 183.299, 170.23, 222.722, 180.226], "fast_miss": [180.849, 198.613, 219.849, 159.503, 152.693, 154.675, 150.019], "fast_hit": [116.268, 110.448, 190.97, 100.795, 119.099, 102.165, 107.982], "direct_run": [99.44, 100.197, 129.736, 94.505, 97.194, 96.577, 138.814]}, "rs": {"direct": [451.01, 275.087, 241.415, 240.17, 238.757, 225.164, 219.002], "normal": [467.386, 323.332, 380.782, 290.404, 281.11, 335.909, 280.221], "old": [316.757, 413.018, 285.992, 330.72, 450.633, 294.837, 398.374], "fast_miss": [438.262, 342.146, 279.789, 320.269, 267.331, 295.849, 308.446], "fast_hit": [13.363, 10.645, 11.05, 10.389, 10.074, 11.416, 10.494], "direct_run": [8.737, 9.055, 8.688, 9.197, 9.772, 8.793, 8.669]}, "java": {"direct": [553.059, 584.012, 569.286, 623.356, 623.364, 622.77, 601.683], "normal": [489.913, 537.726, 512.321, 619.14, 617.349, 715.427, 574.907], "old": [578.161, 611.114, 733.38, 658.824, 646.339, 694.214, 722.564], "fast_miss": [509.75, 548.047, 533.75, 509.328, 579.347, 615.488, 530.006], "fast_hit": [67.307, 59.448, 54.607, 64.153, 55.69, 61.654, 57.905], "direct_run": [78.833, 44.826, 58.047, 59.079, 49.77, 55.594, 47.025]}, "cpp": {"direct": [62.841, 57.199, 54.063, 65.007, 62.555, 64.346, 60.896], "normal": [121.654, 107.659, 112.382, 100.192, 105.326, 105.214, 106.954], "old": [135.915, 120.497, 140.381, 115.954, 119.036, 128.036, 122.825], "fast_miss": [122.106, 102.836, 117.811, 137.371, 117.786, 105.382, 103.336], "fast_hit": [7.993, 7.454, 10.026, 15.856, 9.209, 7.736, 7.245], "direct_run": [6.015, 6.307, 5.785, 10.026, 6.063, 6.122, 6.965]}, "c": {"normal": [42.47, 45.287, 31.438, 34.579, 31.831, 31.325, 25.343], "direct": [68.838, 52.226, 48.294, 75.293, 61.331, 46.107, 53.199], "direct_run": [6.042, 5.643, 14.019, 7.299, 6.882, 5.661, 9.098]}};
const languages=[
 ['C','c','c','GCC','printf("%d",totla);',"Unknown name 'totla'",'C','#92beff'],
 ['Python','py','p','Python 3','print(totla)',"NameError: name 'totla' is not defined",'Py','#ffcf64'],
 ['Rust','rs','r','rustc','println!("{}",totla);',"Cannot find value 'totla' in this scope",'R','#ff9774'],
 ['Java','java','j','javac + java','System.out.println(totla);',"Cannot find symbol 'totla'",'J','#ff7765'],
 ['C++','cpp','cpp','G++','printf("%d",totla);',"'totla' was not declared in this scope",'C⁺⁺','#92b6ff']
];
function median(values){
 return [...values].sort((a,b)=>a-b)[3];
}
const notes=[
 'FMB generates x86-64 assembly for this C program and uses the system assembler and linker.',
 'Python runs your script every time. A repeat skips the checks that already passed.',
 'Both paths call rustc with the 2021 edition. FMB also checks the source and explains errors.',
 'Both paths compile the class and start a fresh JVM. The timing includes both steps.',
 'FMB uses G++ for C++17. We enabled the same warning flags on the direct command.'
];
const mascots=[
 ['..v.....v..','...v...v...','..vvvvvvv..','vvvwwvwwvvv','v.vkkvkkv.v','..vvvvvvv..','vvvkkkkkvvv','..vvvvvvv..','.vv.....vv.'],
 ['...yyyyyy..','..ykyyyyyy.','..yyyyyyyy.','.....yyyyy.','.yyyyyyyyy.','yyyyyyyyy.b','yyyyy.bbbbb','yyyy.bbbbbb','.yy.bbbbbbb','...bbbb..b.','...bbbbbkb.','....bbbbb..'],
 ['..r.....r..','r.r.....r.r','rrr.rrr.rrr','.rrrrrrrrr.','..rkwrwkr..','.rrrrrrrrr.','r.rrrrrrr.r','r.r.....r.r','..r.....r..'],
 ['....w..w...','...w..w....','....w..w...','...........','.wwwwwww...','.wyyyyywww.','.wwwwwww.w.','.wwwwwwwww.','..wwwww....','...........','vvvvvvvvvv.'],
 ['....bbb....','..bbbbbbb..','bbbbbbbbbbb','bbbwwwbbbbb','bbwbbbbbbbb','bbwbbbwbwbw','bbwbbbbbbbb','bbbwwwbbbbb','.bbbbbbbbb.','...bbbbb...','.....b.....']
];
function pixel(i){
 const colors={b:'#7eb6ff',y:'#ffcf70',r:'#ff9778',v:'#c7acff',w:'#fffaea',k:'#211a3b'};
 return '<svg aria-hidden="true" viewBox="0 0 11 12" shape-rendering="crispEdges">'+mascots[i].map((row,y)=>[...row].map((p,x)=>p==='.'?'':'<rect x="'+x+'" y="'+y+'" width="1" height="1" fill="'+colors[p]+'"/>').join('')).join('')+'</svg>';
}
const explanations={
 normal:'FMB finished first for C and Java in this test. Python, rustc and G++ finished sooner when called directly.',
 fast_miss:'The first --fast run checks the source and prepares the cache. C uses its normal compiler in every view.',
 fast_hit:'Repeat runs reuse a build or analysis. The bars compare a repeat with the full direct command. C still builds from scratch.'
};
function chart(mode){
 Object.keys(explanations).forEach(k=>$(k).setAttribute('aria-pressed',k===mode));
 $('answer').textContent=explanations[mode];
 const values=languages.map(([,ext])=>[median(results[ext][ext==='c'?'normal':mode]),median(results[ext].direct)]);
 const labels=['GCC','python3','rustc','javac + java','G++'];
 $('jump').innerHTML=languages.map(([name,ext],i)=>'<a href="#test-'+ext+'">'+pixel(i)+name+'<small>'+ (values[i][0]<values[i][1]?'FMB':labels[i])+' wins</small></a>').join('');
 $('chart').innerHTML=languages.map(([name,ext,alias],i)=>{
 const vals=values[i], best=Math.min(...vals), label=labels[i];
 const fast=i>0&&mode!=='normal';
 const foot=mode==='fast_hit'&&i>0?(i===1?'Python alone, second sample':'Already compiled, run only')+': '+median(results[ext].direct_run).toFixed(2)+' ms. '+(i===1?'The script still runs.':'FMB skips compilation and runs the saved build.'):notes[i];
 return '<article id="test-'+ext+'"><div class="cardhead">'+pixel(i)+'<h3>'+name+'</h3><small>'+ (vals[0]===best?'FMB':label)+' took '+Math.round((1-best/Math.max(...vals))*100)+'% less time</small></div>'+
 vals.map((v,j)=>'<div class="measure"><span>'+(j?label:'fmb'+alias+(fast?' --fast':''))+'</span><b>'+v.toFixed(2)+' ms</b></div><div class="track"><i style="width:'+100*v/Math.max(...vals)+'%"></i></div>').join('')+
 '<p>'+foot+'</p></article>';
 }).join('');
 document.querySelectorAll('article').forEach(el=>reveal.observe(el));
 updateScroll();
}
let frame;
function updateScroll(){
 frame=null;
 const cards=[...$('chart').children];
 let active=0;
 cards.forEach((card,i)=>{if(card.getBoundingClientRect().top<innerHeight*.42)active=i});
 [...$('jump').children].forEach((el,i)=>el.classList.toggle('current',i===active));
 const progress=Math.min(1,scrollY/500);
 document.body.style.setProperty('--travel',motion.matches?0:progress);
}
addEventListener('scroll',()=>{if(!frame)frame=requestAnimationFrame(updateScroll)},{passive:true});
motion.addEventListener('change',updateScroll);
Object.keys(explanations).forEach(mode=>$(mode).onclick=()=>chart(mode));
chart("normal");

const modes=['Three fresh builds per language. Python produces bytecode. FMB produces a Linux executable.', 'Run only, including startup. Python runs the compiled .pyc file and Java starts a JVM.', 'Build and run, including startup. Direct Python runs the source file once. Other totals add build and execution per trial.'];
const group=[...document.querySelectorAll('.matrix button')];
group.forEach((button,i)=>button.onclick=()=>{
 group.forEach(b=>b.setAttribute('aria-pressed',b===button));
 document.querySelectorAll('.matrix tbody tr').forEach(row=>{
   const pair=JSON.parse(row.dataset.values).map(x=>x[i]);
   pair.forEach((v,j)=>{
     row.cells[j+1].textContent=v.toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2});
     row.querySelectorAll('i')[j].style.width=v/Math.max(...pair)*100+'%';
   });
   if(row.cells[0].textContent.startsWith('Python'))row.querySelector('small').textContent=i?'python3':'py_compile';
   if(row.cells[0].textContent.startsWith('Java'))row.querySelector('small').textContent=['JDK compiler','java','JDK + java'][i];
 });
 $('measureNote').textContent=modes[i]+' Each row has its own scale.';
});
