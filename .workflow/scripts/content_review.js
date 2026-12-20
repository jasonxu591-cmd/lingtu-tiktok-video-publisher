for(const card of document.querySelectorAll('article')){
 const v=card.querySelector('video'), msg=card.querySelector('output');
 v.onplay=()=>{for(const other of document.querySelectorAll('video'))if(other!==v)other.pause()};
 for(const b of card.querySelectorAll('[data-at]'))b.onclick=async()=>{
  msg.textContent='';
  try{
   v.pause();v.currentTime=Number(b.dataset.at);
   if(b.classList.contains('listen'))await v.play();
   if(v.getBoundingClientRect().top<0)v.scrollIntoView({block:'center'});
  }catch{msg.textContent='请打开原视频核对该时间点。'}
 };
 const copy=card.querySelector('.copy');
 copy.onclick=async()=>{
  const s=card.querySelector('.caption p');
  try{await navigator.clipboard.writeText(s.textContent);copy.textContent='已复制'}
  catch{const range=document.createRange();range.selectNodeContents(s);const sel=window.getSelection();sel.removeAllRanges();sel.addRange(range);copy.textContent='已选中，请复制'}
 };
}
