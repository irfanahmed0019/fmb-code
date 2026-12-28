const $=id=>document.getElementById(id);
const motion=matchMedia('(prefers-reduced-motion: reduce)');
const reveal=new IntersectionObserver(entries=>entries.forEach(e=>{
 if(e.isIntersecting){e.target.classList.add('seen');reveal.unobserve(e.target)}
}),{threshold:.06});
document.querySelectorAll('.watch,#install,.snippet,details').forEach(e=>reveal.observe(e));
let scheduled=false;
function travel(){
 scheduled=false;
 const y=motion.matches?0:Math.min(1,scrollY/600);
 document.body.style.setProperty('--travel',y);
}
addEventListener('scroll',()=>{if(!scheduled){scheduled=true;requestAnimationFrame(travel)}},{passive:true});
motion.addEventListener('change',travel);travel();
const starField=document.querySelector('.stars');
for(let i=0;i<105;i++){
 const star=document.createElement('i');
 star.style.cssText='left:'+Math.random()*100+'%;top:'+Math.random()*100+'%;animation-delay:-'+Math.random()*8+'s;animation-duration:'+(3+Math.random()*5)+'s';
 starField.append(star);
}
document.querySelectorAll('.copy').forEach(b=>b.onclick=async()=>{
 const el=$(b.dataset.copy);
 try{await navigator.clipboard.writeText(el.textContent);b.textContent='Copied'}
 catch{const range=document.createRange();range.selectNodeContents(el);const s=getSelection();s.removeAllRanges();s.addRange(range);b.textContent='Selected'}
 setTimeout(()=>b.textContent='Copy',1700);
});
