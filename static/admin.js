'use strict';
const $=id=>document.getElementById(id);
let data=null,stats=false;
const el=(tag,t)=>{let e=document.createElement(tag);e.textContent=t;return e};
function display(r){
 $('person').textContent=r.name;$('stamp').textContent='编号 '+r.id+'　'+r.time;
 $('list').replaceChildren();
 r.answers.forEach(([n,t],j)=>{
   if(j%5===0)$('list').append(el('h3',data.categories[j/5]));
   let p=el('div',data.items[n-1]);p.className='row';p.append(el('strong',data.traits[t]));$('list').append(p)
 });
 $('detail').showModal();$('detail').scrollTop=0
}
$('close').onclick=()=>$('detail').close();
function render(){
 if(!data)return;
 let term=$('query').value.trim().toLowerCase();
 const {items,traits,categories,rows,counts}=data;
 function line(parent,values,tag='td'){
  const r=document.createElement('tr');parent.append(r);
  for(const v of values)r.append(el(tag,v));
  return r
 }
 $('head').replaceChildren();$('body').replaceChildren();
 if(stats){
  line($('head'),['元素','类别','作答次数','最多选择',...traits],'th');
  counts.forEach((cs,i)=>{
    const cat=categories[i<15?0:i<27?1:2];
    if(!(items[i]+cat).includes(term))return;
    const max=Math.max(...cs);
    const best=traits.filter((t,j)=>cs[j]===max&&max>0);
    const row=line($('body'),[items[i],cat,cs.reduce((a,b)=>a+b,0),best.join('、')||'暂无',...cs]);
    cs.forEach((v,j)=>{if(v&&v===max)row.cells[j+4].className='high'})
  })
 }else{
  line($('head'),['编号','昵称','提交时间','已答题数','答卷'],'th');
  rows.filter(r=>r.name.toLowerCase().includes(term)).forEach(r=>{
   let lineEl=line($('body'),[r.id,r.name,r.time,r.answers.length,'']);
   const b=el('button','查看详情');b.onclick=()=>display(r);lineEl.lastChild.append(b)
  })
 }
 $('empty').textContent=$('body').children.length?'':term?'没有匹配的记录':'暂未收到答卷';
}
function tab(v){
 stats=v;$('people').setAttribute('aria-pressed',!v);$('stats').setAttribute('aria-pressed',v);
 $('query').value='';$('query').placeholder=v?'搜索元素或类别':'搜索昵称';$('grid').scrollLeft=0;render()
}
$('people').onclick=()=>tab(false);$('stats').onclick=()=>tab(true);
$('query').oninput=render;
async function load(){
 $('refresh').disabled=true;
 try{
 const r=await fetch('/api/report');if(!r.ok)throw Error();
 data=await r.json();
 $('status').textContent='已收 '+data.rows.length+' 份答卷　·　'+data.rows.length*15+' 条选择　·　覆盖 '+data.counts.filter(cs=>cs.some(Boolean)).length+' / 45 种元素';
 $('links').replaceChildren();
 for(const url of data.links){
    const p=el('p','同网答题地址 '),b=el('button','复制链接');
    b.onclick=async()=>{try{await navigator.clipboard.writeText(url);b.textContent='已复制'}catch{prompt('同网答题地址',url)}};
    p.append(el('code',url),b);$('links').append(p)
 }
 if(!data.links.length)$('links').textContent='当前仅本机可答题。';
 render();
 }catch{$('status').textContent='暂时无法读取答卷，请确认服务正在运行。'}
 finally{$('refresh').disabled=false}
}
$('refresh').onclick=load;load();
setInterval(()=>{if(!document.hidden&&!$('detail').open&&!$('refresh').disabled)load()},20000)
