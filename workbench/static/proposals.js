(() => {
 const root=document.querySelector('#proposal-cards'),status=document.querySelector('#proposal-status');
 const el=(tag,text)=>{const x=document.createElement(tag);x.textContent=text;return x};
 const state={pending:'等你决定',later:'稍后再看',decline:'已婉拒',approved:'已授权',running:'研究中',done:'已完成',stopped:'已停止'};
 let epoch=0;
 function number(value,label,max,step){const wrap=el('label',label+' '),i=document.createElement('input');i.type='number';i.min=0;i.max=max;i.step=step;i.value=value;wrap.append(i);return [wrap,i]}
 async function decide(body){
  const settings=await (await fetch('/api/settings',{cache:'no-store'})).json();
  const res=await fetch('/api/proposals',{method:'POST',headers:{'Content-Type':'application/json','X-Studio-CSRF':settings.csrf},body:JSON.stringify(body)});
  const v=await res.json();if(!res.ok)throw Error(v.error||'暂时无法更新')
 }
 function button(parent,label,body){const b=el('button',label);parent.append(b);b.onclick=async()=>{b.disabled=true;try{status.textContent='正在处理…';await decide(body());await open()}catch(e){status.textContent=e.message}finally{b.disabled=false}}}
 async function open(){
  const n=++epoch;try{
   const r=await fetch('/api/proposals',{cache:'no-store'});if(!r.ok)throw Error('暂时读不到提案');const d=await r.json();if(n!==epoch)return;
   root.replaceChildren();status.textContent=d.items.length?'':'她还没有提交提案。有想请你授权的实验时，会出现在这里。';
   for(const row of d.items){const p=row.spec,card=el('article','');card.className='card';
    card.append(el('small',state[row.state]||row.state),el('h3',p.message),el('p',p.outcome),el('p',p.repo+' · '+(p.kind==='install'?'隔离试装（本机暂不可用）':'只读研究')),el('p','来源 · '+row.source));
    if(row.commitsha)card.append(el('code',row.commitsha));
    const payload=action=>({action,id:row.id,rev:row.rev});
    if(['pending','later'].includes(row.state)){
     if(p.kind==='research'&&!row.commitsha)button(card,'核对仓库版本',()=>payload('pin'));
     if(p.kind==='research'&&row.commitsha){const [a,c]=number(p.cents/100,'本次上限（元）',100,.01),[b,m]=number(p.minutes,'分钟',60,1);card.append(a,b,el('p','允许读取固定版本的 README、包清单和文件名，交给 DeepSeek 分析。'));button(card,'同意这次',()=>({...payload('approve'),sha:row.commitsha,cents:Math.round(Number(c.value)*100),minutes:Number(m.value)}))}
     if(row.state==='pending')button(card,'稍后',()=>payload('later'));button(card,'不做',()=>payload('decline'));
    }else if(row.state!=='decline'){card.append(el('p','按峰时单价估算（含预留） ¥'+(row.spent/1e6).toFixed(4)+' / ¥'+(row.budget/1e6).toFixed(2)),el('p',row.outcome));for(const [kind,value] of Object.entries(row.evidence)){const detail=el('details','');detail.append(el('summary','查看资料 · '+kind),el('pre',Array.isArray(value)?value.join('\n'):value));card.append(detail)}}
    root.append(card);
   }
   const card=el('article','');card.className='card';const [label,input]=number(d.monthly/1e6,'每月实验总预算（元）',1000,.01);card.append(label);button(card,'保存月预算',()=>({action:'monthly',cents:Math.round(Number(input.value)*100)}));root.append(card);
  }catch(e){status.textContent=e.message}
 }
 window.feiyuProposalsOpen=open;
})();
