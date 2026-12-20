(()=>{
const all=(root,s)=>Array.from(root.querySelectorAll(s));
const pause=root=>all(root,'video,audio').forEach(el=>el.pause());
const sections=all(document,'section'),nav=all(document,'nav button');
nav.forEach((button,i)=>button.onclick=()=>{
  pause(document);
  sections.forEach((s,j)=>s.hidden=i!==j);
  nav.forEach((b,j)=>b.setAttribute('aria-pressed',i===j));
});
nav[0]?.click();
all(document,'video,audio').forEach(el=>el.onplay=()=>all(document,'video,audio').forEach(other=>{if(el!==other)other.pause()}));
for(const s of sections){
  const get=q=>s.querySelector(q),rows=all(s,'article'),input=get('input'),group=get('.group'),status=get('.state');
  let page=0,day='';
  const selected=new Set(),size=20,kind=s.dataset.kind;
  for(const [key,menu] of [['group',group],['state',status]]){
    for(const v of new Set(rows.map(r=>r.dataset[key]).filter(Boolean)))menu.add(new Option(v,v));
  }
  function calendar(list){
    const box=get('.days'); if(!box)return;
    const counts=new Map();
    for(const r of list){const d=r.dataset.day;if(d)counts.set(d,(counts.get(d)||0)+1)}
    box.replaceChildren();
    const add=(tag,txt)=>{const el=document.createElement(tag);el.textContent=txt;box.append(el);return el};
    for(const ym of new Set([...counts.keys()].map(d=>d.slice(0,7)))){
      add('b',ym+'　点日期筛选，再点取消');
      for(const d of '一二三四五六日')add('span',d);
      const [year,month]=ym.split('-').map(Number);
      for(let i=0;i<(new Date(year,month-1,1).getDay()+6)%7;i++)add('span','');
      for(let n=1;n<=new Date(year,month,0).getDate();n++){
        const date=ym+'-'+String(n).padStart(2,'0'),count=counts.get(date);
        if(!count){add('span',n);continue}
        const b=add('button',n+' · '+count+'条');b.setAttribute('aria-pressed',day===date);
        b.onclick=()=>{day=day===date?'':date;page=0;render()};
      }
    }
  }
  function render(){
    const q=input.value.toLowerCase().trim();
    let list=rows.filter(r=>(!group.value||r.dataset.group===group.value)&&(!status.value||r.dataset.state===status.value)&&
      (r.textContent+' '+r.dataset.day).toLowerCase().includes(q));
    calendar(list);
    if(day)list=list.filter(r=>r.dataset.day===day);
    const visible=new Set(list.slice(page*size,page*size+size));
    rows.forEach(r=>{r.hidden=!visible.has(r);if(r.hidden)pause(r)});
    get('.back').disabled=page===0;get('.forward').disabled=(page+1)*size>=list.length;
    get('.pager small').textContent=list.length?'第 '+(page+1)+' / '+Math.ceil(list.length/size)+' 页 · '+list.length+' 项':'没有匹配结果';
  }
  get('.back').onclick=()=>{page--;render()};get('.forward').onclick=()=>{page++;render()};
  for(const el of [input,group,status])el.oninput=()=>{day='';page=0;render()};
  const dist=get('.distribution'),out=get('output');
  function update(){
    for(const row of rows){
      const b=row.querySelector('.pick');if(!b)continue;
      const on=selected.has(row);b.setAttribute('aria-pressed',on);b.textContent=on?'已选 ✓':'选择';row.classList.toggle('selected',on);
    }
    const value=[...selected].map(r=>r.dataset.code).join(',');
    out.textContent=value?s.dataset.key+':'+value+(dist?.value&&selected.size>1?'　'+dist.value:''):'尚未选择';
    get('.copy').disabled=!value;get('.copy').textContent='复制选择';
  }
  for(const row of rows){
    const b=row.querySelector('.pick');
    if(b)b.onclick=()=>{
      if(selected.has(row))selected.delete(row);
      else{
        if(kind==='music')for(const old of selected)if(old.dataset.group===row.dataset.group)selected.delete(old);
        selected.add(row);
      }
      update();
    };
    const slides=row.querySelector('.slides'),count=row.querySelector('.arrows small');
    if(count){
      all(row,'[data-step]').forEach(btn=>btn.onclick=()=>slides.scrollBy({left:Number(btn.dataset.step)*slides.clientWidth,behavior:'smooth'}));
      slides.onscroll=()=>{if(slides.clientWidth)count.textContent=(Math.round(slides.scrollLeft/slides.clientWidth)+1)+' / '+slides.children.length};
    }
  }
  if(dist)dist.onchange=update;
  if(out){
    get('.reset').onclick=()=>{selected.clear();if(dist)dist.value='';update()};
    get('.copy').onclick=async function(){
      try{await navigator.clipboard.writeText(out.textContent);this.textContent='已复制'}
      catch{const r=document.createRange();r.selectNodeContents(out);const sel=window.getSelection();sel.removeAllRanges();sel.addRange(r);this.textContent='请手动复制'}
    };
    update();
  }
  render();
}
})();
