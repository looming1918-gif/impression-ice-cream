'use strict';
const $=id=>document.getElementById(id);
let draft=null, screen='welcome',busy=false,locked=false;
const storageKey='impression.survey.1';
try{draft=JSON.parse(sessionStorage.getItem(storageKey));}catch{}
function save(){
  try{if(draft)sessionStorage.setItem(storageKey,JSON.stringify(draft));else sessionStorage.removeItem(storageKey)}catch{}
}
function error(s){$('warning').textContent=s;$('warning').hidden=!s;}
function show(id){
  screen=id;error('');
  for(const page of ['welcome','quiz','review','thanks'])$(page).hidden=page!==id;
  window.scrollTo(0,0);
}
async function post(route,body){
  const r=await fetch('/api/'+route,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  if(!r.ok)throw Error(r.status===400?'请检查昵称或作答内容。':'连接中断，请重试。');
  return r.json();
}
$('help').onclick=()=>{$('reset').hidden=!draft||busy||locked;$('info').showModal()};
$('close').onclick=()=>$('info').close();
$('reset').onclick=()=>{if(confirm('放弃本次答卷并重新抽题？')){$('info').close();clearDraft()}};
function clearDraft(){
  draft=null;save();$('nick').value='';$('start').querySelector('span').textContent='开始答题';show('welcome')
}
function entry(){
  $('nick').value=draft.name;$('start').querySelector('span').textContent=draft.review?'返回核对':'继续答题';show('welcome')
}
$('entry').onsubmit=async e=>{
  e.preventDefault();if(busy)return;
  const name=$('nick').value.trim();
  if(!name){error('请先填写昵称。');$('nick').focus();return}
  if(draft){draft.name=name;return draft.review?review():question()}
  busy=true;$('start').disabled=true;error('');
  try{
    draft={...await post('draw',{}),name,index:0,votes:Array(15).fill(null),review:false};
    question();
  }catch{error('暂时无法抽题，请检查网络后重试。')}
  finally{busy=false;$('start').disabled=false}
};
function question(){
  const i=draft.index,n=draft.ids[i],a=Math.floor(i/5);
  draft.review=false;save();show('quiz');
  $('stage').textContent=draft.categories[a];
  $('counter').textContent=String(i+1).padStart(2,'0')+' / 15';
  $('subject').textContent=draft.items[n-1];
  $('subject').focus({preventScroll:true});
  $('options').replaceChildren(...draft.traits.map((t,j)=>{
    const b=document.createElement('button');b.textContent=t;b.setAttribute('aria-pressed',j===draft.votes[i]);
    b.onclick=()=>{
      if(locked||i!==draft.index)return;
      locked=true;draft.votes[i]=j;save();
      for(const s of $('options').children)s.setAttribute('aria-pressed',s===b);
      setTimeout(()=>{locked=false;advance()},220)
    };
    return b
  }));
  $('back').querySelector('span').textContent=draft.edit?'取消修改':i?'上一题':'修改昵称';
  $('forward').hidden=draft.votes[i]===null||draft.edit;
  $('forward').querySelector('span').textContent=i===14?'核对答卷':'下一题'
}
function advance(){
  if(draft.edit||draft.index===14)return review();
  draft.index++;question();
}
$('back').onclick=()=>{if(locked)return;if(draft.edit)return review();if(draft.index===0)return entry();draft.index--;question()};
$('forward').onclick=()=>{if(!locked)advance()};
$('rename').onclick=()=>{if(!busy)entry()};
function review(){
  draft.review=true;draft.edit=false;save();show('review');
  $('rename').querySelector('span').textContent=draft.name;$('answers').replaceChildren();
  draft.ids.forEach((n,i)=>{
    if(i%5===0){let h=document.createElement('h3');h.textContent=draft.categories[i/5];$('answers').append(h)}
    const b=document.createElement('button'),v=document.createElement('strong');
    const edit=document.createElement('span');edit.textContent='修改';
    v.textContent=draft.traits[draft.votes[i]];b.append(draft.items[n-1],v,edit);
    b.onclick=()=>{if(!busy){draft.index=i;draft.edit=true;question()}};
    $('answers').append(b)
  })
}
$('send').onclick=async()=>{
  if(busy)return;
  busy=true;$('send').disabled=true;
  const {name,votes,ticket}=draft;
  try{
    const r=await post('submit',{name,votes,ticket});
    if(r.expired){clearDraft();$('nick').value=name;error('这份抽题已过期，请重新开始。');return}
    if(!r.ok)throw Error();
    $('gratitude').textContent='谢谢你，'+name+'。你的 15 个选择已保存。';
    draft=null;save();show('thanks');
  }catch{error('还未确认保存。答案已保留，请检查网络后再次提交。');$('warning').scrollIntoView()}
  finally{busy=false;$('send').disabled=false}
};
$('again').onclick=clearDraft;
if(draft){if(draft.review)review();else question()}
