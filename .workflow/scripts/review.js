(() => {
  const $ = s => document.querySelector(s);
  const rows = [...document.querySelectorAll('article')];
  const account = $('#account'), day = $('#day'), flag = $('#flag'), input = $('input');
  const grid = $('#calendar'), feed = $('#feed');
  const tags = r => r.dataset.flags.split('|').filter(Boolean);
  const options = (el, values) => [...new Set(values.filter(Boolean))].sort().forEach(v => el.add(new Option(v,v)));
  options(account,rows.map(r=>r.dataset.account));
  options(day,rows.map(r=>r.dataset.day));
  options(flag,rows.flatMap(tags));
  const studio=document.body.classList.contains('studio');
  const pair=rows.length<=2;
  let mode=studio?'cards':'list';
  function add(parent,name,text,cls='') {
    const n=document.createElement(name);n.textContent=text;n.className=cls;parent.append(n);return n;
  }
  let page=0, filtered=[], size=20;
  function focusRow(row) {
    page=Math.max(0,Math.floor(filtered.indexOf(row)/size));
    mode='cards';refresh();row.scrollIntoView({block:'center'});row.focus({preventScroll:true});
  }
  if(studio){
    const nav=document.createElement('div');
    nav.className='pages';nav.id='pages';
    feed.before(nav);
    const range=add(nav,'input','');
    range.id='numbers';range.placeholder='编号，如 1-10,15';range.setAttribute('aria-label','按编号范围筛选');
    const only=add(nav,'button','只看异常');
    only.onclick=()=>{if(![...flag.options].some(o=>o.value==='仅看异常'))return;
      flag.value=flag.value==='仅看异常'?'':'仅看异常';page=0;refresh()};
    only.disabled=!rows.some(r=>r.dataset.error==='1');
    only.id='only';
    const limit=add(nav,'select','');limit.setAttribute('aria-label','每页条数');
    for(const n of [20,50,100])limit.add(new Option('每页 '+n+' 条',n));
    limit.onchange=()=>{size=Number(limit.value);page=0;refresh()};
    const prev=add(nav,'button','上一页'), info=add(nav,'span',''), next=add(nav,'button','下一页');
    prev.id='prev';next.id='next';info.id='position';
    prev.onclick=()=>{page--;refresh()};next.onclick=()=>{page++;refresh()};
    range.oninput=()=>{page=0;refresh()};
    input.placeholder='搜索文件、文案或 #37';
    const groups=new Map();
    for(const r of rows){
      const box=r.querySelector('.details'), media=r.querySelector('.media');
      const index=box.querySelector('.index'), info=box.querySelector('dl');
      const user=index.querySelector('b');
      const name=index.firstChild.textContent.split(' · ').slice(1).join(' · ');
      index.replaceChildren();
      add(index,'span',String(r.dataset.id).padStart(2,'0'),'serial');
      add(index,'strong',name);index.append(user);
      const when=box.querySelector('h3');
      const parts=when.textContent.split(' · ');
      when.textContent=parts.shift();
      if(parts.length) add(when,'small',parts.join(' · '));
      const product=box.querySelector('.caption').nextElementSibling;
      product.classList.add('goods');
      const detail=add(box,'details','','more');
      add(detail,'summary','发布设置与任务详情');
      detail.append(info,box.querySelector('.post'));
      const album=media.querySelector('.album');
      if(album && album.children.length>1){
        const move=step=>album.scrollBy({left:step*album.clientWidth,behavior:'smooth'});
        media.querySelector('.prev').onclick=()=>move(-1);
        media.querySelector('.next').onclick=()=>move(1);
      }
      const v=media.querySelector('video');
      if(v){
        const link=media.querySelector('a');if(link)detail.append(link);
        const play=add(media,'button','','play');
        play.setAttribute('aria-label','播放第 '+r.dataset.id+' 条');
        play.onclick=()=>v.play().catch(()=>{play.hidden=true;detail.open=true});
        v.onplay=()=>{play.hidden=true;for(const other of document.querySelectorAll('video')) if(other!==v)other.pause()};
        v.onpause=()=>{play.hidden=false};
      }
      if(r.dataset.error==='1'){
        const reason=tags(r).filter(x=>!['仅看异常','本次修改','重复使用'].includes(x)).join('、')||'需检查';
        if(!groups.has(reason))groups.set(reason,[]);
        groups.get(reason).push(r);
      }
    }
    if(groups.size){
      const issues=$('#issues');
      issues.hidden=false;
      $('#issues summary').textContent='需核对 '+rows.filter(r=>r.dataset.error==='1').length+' 条　·　'+[...groups.keys()].join(' / ')+'　　查看明细';
      for(const [reason,group] of groups){
        const line=add($('#reasons'),'div',reason+'　');
        for(const row of group){
          const b=add(line,'button','#'+row.dataset.id+' '+row.querySelector('.index strong').textContent);
          b.onclick=()=>{$('#clear').click();issues.open=false;focusRow(row);row.querySelector('.more').open=true};
        }
      }
    }
  }
  function drawCalendar(items){
    grid.replaceChildren();
    const dates=[...new Set(items.map(r=>r.dataset.day))].sort();
    const accounts=[...new Set(items.map(r=>r.dataset.account))].sort();
    if(!dates.length)return;
    const wrap=add(grid,'div','','schedule');
    const table=add(wrap,'table',''), top=add(table,'tr','');
    add(top,'th','发布账号');
    for(const d of dates){
      const day=add(top,'th',d);
      if(d.includes('-'))add(day,'small','周'+'日一二三四五六'[new Date(d+'T00:00:00Z').getUTCDay()]);
    }
    for(const account of accounts){
      const line=add(table,'tr','');add(line,'th','@'+account);
      for(const d of dates){
        const cell=add(line,'td','');
        const group=items.filter(r=>r.dataset.account===account&&r.dataset.day===d);
        if(!group.length){cell.textContent='—';continue}
        const b=add(cell,'button',group.length+' 条','daycell');
        add(b,'small',group.map(r=>r.dataset.time).join(' · '));
        b.onclick=()=>{ $('#account').value=account;day.value=d;refresh();focusRow(group[0]); };
      }
    }
    add(grid,'p','只列有任务的当地日期。点条数查看当天作品，重置可恢复全部。','muted');
  }
  function refresh() {
    const q = input.value.trim().toLowerCase();
    const token=studio && /^(?:#|第)\s*\d+\s*条?$/.test(q);
    const query=studio?$('#numbers').value.trim():'';
    const parts=query?query.split(/[,，、]/).map(t=>t.match(/^\s*第?\s*#?(\d+)\s*(?:条?\s*(?:-|–|—|到|至|~)\s*第?\s*#?(\d+))?\s*条?\s*$/)):null;
    const valid=!parts||parts.every(m=>m&&Number(m[2]||m[1])>=Number(m[1]));
    const visible = rows.filter(r=>{
      const id=Number(r.dataset.id);
      const inRange=!parts||(valid&&parts.some(m=>id>=Number(m[1])&&id<=Number(m[2]||m[1])));
      r.hidden = !!((account.value && account.value!==r.dataset.account) ||
        (day.value && day.value!==r.dataset.day) || (flag.value && !tags(r).includes(flag.value)) ||
        !inRange || (token?id!==Number(q.match(/\d+/)[0]):(q && !r.textContent.toLowerCase().includes(q))));
      if(r.hidden || mode!=='cards') r.querySelector('video')?.pause();
      return !r.hidden;
    });
    filtered=visible;
    if(studio){
      const pages=Math.max(1,Math.ceil(visible.length/size));
      page=Math.max(0,Math.min(pages-1,page));
      $('#pages').hidden=mode==='calendar';
      $('#prev').disabled=page===0;$('#next').disabled=page===pages-1;
      $('#position').textContent=(page+1)+' / '+pages;
      $('#only').setAttribute('aria-pressed',flag.value==='仅看异常');
      if(mode!=='calendar')visible.forEach((row,i)=>{
        row.hidden=Math.floor(i/size)!==page;
        if(row.hidden)row.querySelector('video')?.pause();
      });
    }
    $('#count').textContent = !valid?'编号范围无效':visible.length ? (studio?'匹配 ':'显示 ')+visible.length+' / '+rows.length : '没有匹配项';
    feed.className=mode+(studio&&pair?' pair':'');
    feed.hidden=mode==='calendar';
    grid.hidden=!feed.hidden;
    if(feed.hidden) drawCalendar(visible);
    document.querySelectorAll('[data-mode]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.mode===mode));
  }
  document.querySelectorAll('[data-mode]').forEach(b=>b.onclick=()=>{mode=b.dataset.mode;refresh()});
  for(const el of [input,account,day,flag]) el.oninput=()=>{page=0;refresh()};
  $('#clear').onclick=()=>{input.value=account.value=day.value=flag.value='';page=0;if(studio)$('#numbers').value='';refresh()};
  feed.onclick=e=>{
    const b=e.target.closest('.open');
    if(!b) return;
    focusRow(b.closest('article'));
  };
  refresh(); $('.tools').hidden=false;
})();

document.querySelectorAll('[data-prompt]').forEach(button => {
  button.addEventListener('click', async () => {
    const message = document.querySelector('#copy-status');
    const field = document.querySelector('#copy-text');
    field.value = button.dataset.prompt;
    field.hidden = false;
    try {
      await navigator.clipboard.writeText(field.value);
      message.textContent = '已复制。请粘贴到 AI 助手的项目对话中发送。';
    } catch {
      field.focus();
      field.select();
      message.textContent = '请手动复制下方指令，粘贴到 AI 助手的项目对话中发送。';
    }
  });
});
