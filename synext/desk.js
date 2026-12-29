'use strict';
const $=id=>document.getElementById(id),all=s=>Array.from(document.querySelectorAll(s))
const token=location.hash.slice(1),json=x=>JSON.stringify(x,null,2)
const pages={access:'AI 接入与权限',transfer:'知识迁移中心',ask:'问图书馆',shelf:'查阅与修订',write:'写入知识',learn:'规则实验',backup:'备份与状态',tour:'分步演示'}
const states={quarantined:'证据已隔离',needs_channel:'缺少独立复核单',active:'生效',suspended:'暂停',expired:'已过期',future:'未生效',withdrawn:'已撤回',conflict:'证据冲突',candidate:'待核实',insufficient:'独立证据不足',unknown:'暂无有效证据',unknown_entity:'尚未登记该对象',invalid:'查询格式无效',unverified:'待核实',clarify:'请明确对象和属性',unsupported_context:'假设或条件超出当前语法',intent_mismatch:'意图绑定不一致',counterexample:'发现反例',tested:'已通过有限验证',collecting:'继续收集读数',not_certified:'验证不足',capacity:'超出实验范围'}
const kinds=Object.fromEntries(Array.from($('inputForm').elements.kind.options).map(o=>[o.value,o.textContent]))
const list=(s='')=>s.split(/[,，]/).map(s=>s.trim()).filter(Boolean)
let workspace='library',state,focusID=null,page='ask',edit=null,offset=0,timer,cursors=[null],nextBefore=null
function el(tag,text,cls){let n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n}
function tell(s,err=false){clearTimeout(timer);$('notice').hidden=!s;$('notice').textContent=s;$('notice').className=err?'warn':'';if(s)timer=setTimeout(()=>{$('notice').hidden=true},err?10500:5800)}
async function api(op,d={}){
 const originWorkspace=workspace
 let res=await fetch('/api',{method:'POST',headers:{'Content-Type':'application/json','X-Session':token},body:JSON.stringify({epoch,workspace,revision:state?.revision,...d,op})})
 let r=await res.json()
 if(workspace!==originWorkspace)throw Error('工作区已切换，请在原工作区复核操作结果')
 if(!res.ok)throw Error(r.error||'操作未完成')
 return r
}
function bind(node,fn,ev='click'){node.addEventListener(ev,async e=>{
 e.preventDefault();if(node.dataset.busy)return;node.dataset.busy=1
 try{await fn(e)}catch(err){tell(err.message,true);if($('detail').open)$('detail').close()}finally{delete node.dataset.busy}
})}
function btn(t,fn){let n=el('button',t);n.type='button';bind(n,fn);return n}
function form(id,fn){bind($(id),()=>fn(Object.fromEntries(new FormData($(id)))),'submit')}
function details(o,text='查看原始返回与版本'){let n=el('details');n.append(el('summary',text),el('pre',json(o)));return n}
function badge(t,on){return el('span',t,'pill'+(on?'':' off'))}
function learning(r){
 let a=el('div')
 for(let x of r||[]){
   let s=x.series.toUpperCase()+' · '+(states[x.status]||x.status)+'　训练 '+x.train+'　验证 '+x.validation
   if(x.threshold!=null)s+='　阈值 '+x.threshold
   if(x.inputs)s+='　反例 '+x.inputs.join(', ')
   if(x.reason)s+='　'+x.reason
   a.append(el('p',s))
 }
 return a
}
function response(r,title){
 let ok=r.value!=null
 let n=el('article',undefined,'response'+(ok?'':' off'))
 if(title)n.append(el('h3',title))
 if(r.question)n.append(el('div',r.question))
 let answer=typeof r.value==='boolean'?(r.value?'是':'否'):r.value
 if(r.rule)answer=({low:'低信号',high:'高信号'})[r.value]
 n.append(el('div',ok?answer:(states[r.status]||'当前规则暂停应用'),'value'))
 if(r.message && !ok)n.append(el('p',r.message))
 if(r.query)n.append(el('p',[r.query.entity,r.query.relation,r.query.condition,r.query.time!=null?'时间 '+r.query.time:''].filter(Boolean).join(' · ')))
 if('intent_verified' in r){
  for(let [k,label] of [['knowledge_answerable','知识依据'],['intent_verified','意图核验'],['evidence_supported','证据支持'],['release_authorized','本地放行']]){
   n.append(badge(label+(r[k]==null?' 未核验':r[k]?' ✓':' ×'),r[k]))
  }
  n.append(el('p','独立观测组 '+r.independent+'　·　版本 '+r.revision[0]))
 }
 for(let x of r.evidence||[]){n.append(btn('#'+x.id+'　'+x.src+' · '+x.raw,()=>detail(x.id)))}
 if(r.learning)n.append(learning(r.learning))
 n.append(details(r))
 return n
}
async function refresh(){
 state=await api('status')
 $('rev').textContent='版本 '+state.revision[0]+'　·　'+state.total+' 条记录'
 $('workspace').replaceChildren(new Option('个人库','library'),...state.demos.map(s=>new Option('演示 · '+s.slice(-6),s)))
 $('workspace').value=workspace
 all('.demoBar').forEach(n=>n.hidden=workspace==='library'||page==='tour')
 $('packet').value=json({protocol:'SYN-KQ/1',scope:workspace,op:'fact',entity:'青瓷碗',relation:'colour',min_roots:1})
 $('time').value=state.clock
 $('metrics').replaceChildren()
 let card=el('article');card.append(el('h2','本地工作区'),el('p',state.directory))
 card.append(el('b',state.total+' 条记录　·　'+(state.conflicts_complete?'':'至少 ')+state.conflicts+' 处冲突　·　时钟 '+state.clock))
 card.append(el('p','热缓存 '+state.hot_bytes+' / '+state.hot_limit+' B　·　命中 '+state.hits+' 次　·　解压 '+state.loads+' 次'))
 card.append(el('p','索引 '+(state.fts?'精确 + FTS5':'精确与关键词')+'　·　数据库 '+state.bytes+' B'))
 if(state.plan.plan==='demand')card.append(el('p','按需读取 · 摘要缓存 '+state.display_cache.entries+' / '+state.display_cache.budget.summaries+'　·　每页 '+state.display_cache.budget.page+' 条'))
 else card.append(el('p','上次重建 '+(state.plan.plan==='local'?'局部':state.plan.plan==='reuse'?'沿用':'全量')+'　刷新 '+state.plan.refreshed+' / '+state.plan.total+' 槽　'+state.plan.ms.toFixed(2)+' ms'))
 card.append(details(state,'查看设备、分类与调度计时'))
 $('metrics').append(card)
}
async function navigate(id){
 clearKey()
 if(id==='access'&&workspace!=='library')throw Error('请先切回个人库。演示库无法授权。')
 if(id==='transfer'&&workspace!=='library')throw Error('请先切回个人库。演示数据不参与迁移。')
 page=id;$('heading').textContent=pages[id]
 all('main section').forEach(n=>n.hidden=n.id!==id)
 all('nav button').forEach(n=>n.classList.toggle('active',n.dataset.page===id))
 all('.demoBar').forEach(n=>n.hidden=workspace==='library'||id==='tour')
 if(id==='shelf'){offset=0;cursors=[null];await browse()}
 if(id==='tour')drawTour()
 if(id==='access'){resetGrant();await refresh();await grants()}
 if(id==='backup')await refresh()
 if(id==='transfer' && !$('lifePlan').hidden){
   const next=await api('life.status')
   if(next.epoch!==epoch)throw Error('图书馆已切换，请刷新页面')
   life=next;display12(life)
 }
 window.scrollTo(0,0)
}
async function change(w,start='ask'){
 if(workspace!==w){$('after').value=0;forgetReview();$('reviewForm').reset?.();$('bookForm').reset?.();$('reviewInfo').reset?.();$('gridAdd').reset?.()}
 workspace=w;focusID=null;$('focus').textContent=''
 for(let id of ['gridResult','inspection','reviewEffect','labResult','answer','portOut','prediction','learnOut','snapshot','records','trail','trace'])$(id).replaceChildren()
 $('question').value='';$('filter').value='';$('kindFilter').value=''
 reset();await refresh();await navigate(start)
}
function drawTour(){
 let num=state.tour.length
 $('step').replaceChildren(el('div','STEP　'+num+' / '+state.steps.length,'over'))
 if(workspace==='library')$('step').append(el('h2','新开一个演示库'),el('p','通过 12 个步骤试用中英文问答和规则学习。无需联网，演示使用独立的模拟数据。可从工作区菜单重新打开。'))
 else if(num===state.steps.length)$('step').append(el('h2','已完成。试试看重启后再问。'),el('p','关闭服务，再次启动并选择本演示库。查询青瓷碗的颜色，或在规则实验中输入 A1 和 73。'))
 else $('step').append(el('h2',state.steps[num][0]),el('p',state.steps[num][1]))
 $('advance').textContent=workspace==='library'?'创建并开始':num===state.steps.length?'去提问':'执行第 '+(num+1)+' 步 →'
 $('fresh').hidden=workspace==='library'
 $('trail').replaceChildren(...state.tour.map((v,i)=>response(v,(i+1)+'　'+state.steps[i][0])).reverse())
}
async function createTour(){await change((await api('new_tour')).workspace,'tour')}
bind($('fresh'),createTour)
bind($('advance'),async()=>{
 if(workspace==='library')await createTour()
 if(state.tour.length===state.steps.length)return navigate('ask')
 await api('next');await refresh();drawTour()
})
function reset(){
 edit=null
 let form=$('inputForm');HTMLFormElement.prototype.reset.call(form)
 for(let field of form.elements)field.disabled=false
 $('formTitle').textContent='新建知识记录';$('save').textContent='保存记录'
}
async function revise(d,op){
 reset()
 let x=d.record.data, form=$('inputForm').elements
 edit={op,id:d.record.id,revision:state.revision}
 for(let [k,v] of Object.entries({kind:x.kind,entity:x.e,relation:x.p,condition:x.cond,lo:x.lo,hi:x.hi??'',value:x.v,src:x.src,body:d.record.body}))form[k].value=v
 for(let k of ['kind','entity','aliases','relation','condition','lo','hi','new'])form[k].disabled=true
 form.value.disabled=op==='check'
 $('formTitle').textContent=(op==='check'?'核实候选':'修正原观测')+' #'+d.record.id
 $('save').textContent='核对并提交新版本'
 $('detail').close()
 await navigate('write')
}
async function detail(i){
 let d=await api('detail',{id:i}),x=d.record.data,tr=x.trace||{},a=$('actions')
 $('trace').textContent=json(d);a.replaceChildren()
 if(!d.retired&&workspace==='library'){
  async function act(op,opt){
    let reason=prompt('请记录处理依据')
    if(!reason)return
    await api(op,{id:i,reason,...opt})
    $('detail').close();await refresh();await navigate('shelf');tell('已更新记录和依赖状态')
  }
  if(x.grade==='candidate'&&!['rule','skill','hypothesis'].includes(x.kind))a.append(btn('核实候选',()=>revise(d,'check')))
  if(tr.mode==='original'){
   if(!tr.partition)a.append(btn('修正版本',()=>revise(d,'replace')))
   a.append(btn('暂停证据',()=>act('review',{hold:true})),btn('复核恢复',()=>act('review',{hold:false})))
   if(x.kind==='fact')a.append(btn('添加译文',async()=>{
    let wording=prompt('同义取值，例如 blue 对应蓝色');if(!wording)return
    let src=prompt('译文来源');if(!src)return
    let body=prompt('译文原文');if(!body)return
    await api('cite',{id:i,mode:'translation',src,wording,body})
    $('detail').close();await refresh();await navigate('shelf');tell('已关联原始观测')
   }))
  }
  a.append(btn('撤回',()=>act('retract',{})))
 }
 if(!$('detail').open)$('detail').showModal()
}
async function browse(){
 let x=await api('list',{text:$('filter').value,kind:$('kindFilter').value,before_id:cursors[offset]})
 nextBefore=x.next_before
 $('prev').disabled=!offset;$('more').disabled=!x.more
 $('found').textContent=x.rows.length?'本页 '+x.rows.length+' 条，包含已撤回版本。点击详情查看证据。':'没有匹配的记录。'
 $('records').replaceChildren()
 for(let r of x.rows){
  let n=el('article',undefined,'record'),d=el('div')
  d.append(badge(states[r.state]||r.state,r.state==='active'),el('span',kinds[r.kind]+'　#'+r.id,'pill neutral'),el('h3',r.label+' · '+r.p+'　'+r.v))
  d.append(el('p',r.src+'　·　'+r.roots+' 组独立观测　·　'+r.e))
  if(r.uid)d.append(el('p',r.uid))
  n.append(d,btn('详情与操作',()=>detail(r.id)));$('records').append(n)
 }
}
for(let o of $('inputForm').elements.kind.options)$('kindFilter').add(o.cloneNode(true))
bind($('dismiss'),()=>$('detail').close())
bind($('reset'),reset)
bind($('workspace'),e=>change(e.target.value),'change')
bind($('visit'),()=>navigate('tour'))
all('[data-page]').forEach(n=>bind(n,()=>navigate(n.dataset.page)))
all('.chips button').forEach(n=>bind(n,()=>{$('question').value=n.textContent;$('question').focus()}))
bind($('clearFocus'),()=>{focusID=null;$('focus').textContent=''})
form('askForm',async()=>{
 let r=await api('ask',{text:$('question').value,focus:focusID,independent_check:$('reaudit').checked,minimum:$('strict').checked?2:1})
 focusID=r.focus;$('focus').textContent=focusID?'指代对象 '+focusID:''
 $('answer').replaceChildren(response(r))
})
form('portForm',async()=>{$('portOut').textContent=json(await api('query',{request:JSON.parse($('packet').value)}))})
form('inputForm',async d=>{
 let options={...d,aliases:list(d.aliases||''),requires:list(d.requires),common:list(d.common),lo:Number(d.lo||0),hi:d.hi?Number(d.hi):null,new:!!d.new,checked:!!d.checked}
 if(!edit&&d.kind==='fact'){
  let s=new Map([['冬天','winter'],['冬季','winter'],['夏天','summer'],['夏季','summer'],['春季','spring'],['秋季','autumn']])
  if(s.has(d.condition?.trim()))options.condition=s.get(d.condition.trim())
 }
 let r=await api(edit?.op||'add',{...options,...edit})
 reset();await refresh();$('filter').value='';$('kindFilter').value='';await navigate('shelf')
 tell('已保存 #'+r.id+'　'+(r.reason||'原始记录已登记'),!!r.reason)
})
form('search',async()=>{offset=0;cursors=[null];await browse()})
bind($('prev'),async()=>{offset=Math.max(0,offset-1);await browse()})
bind($('more'),async()=>{if(nextBefore){cursors[++offset]=nextBefore;await browse()}})
form('samples',async d=>{
 let items=d.lines.trim().split('\n').filter(x=>x.trim()).map((line,i)=>{
  let a=line.split('|').map(s=>s.trim()),tag='模拟-'+d.batch+'-'+(i+1)
  return {op:'sample',line:a[0],src:a[1]||tag,capture:a[2]||tag,partition:d.partition,checked:!!d.checked}
 })
 let r=await api('batch',{items});await refresh()
 $('learnOut').replaceChildren(learning(r.learning),details(r,'查看样本编号与验证结果'));tell('已记录本批样本')
})
form('predict',async d=>{$('prediction').replaceChildren(response(await api('predict',{series:d.series,x:Number(d.x)})))})
form('copy',async()=>{if(!confirm('确认导出本库到本机备份目录？备份包含原文和完整历史，请妥善保管。'))return;let x=await api('backup',{confirm:true,mode:'compact',after:Number($('after').value)});if(x.scope!==workspace)return;$('snapshot').textContent=state.directory+'/backups/\n'+json(x);$('after').value=x.end[0]})
form('clock',async()=>{await api('clock',{time:Number($('time').value)});await refresh();tell('时钟已推进')})
form('station',async d=>{await api('station',{...d,hold:d.action==='hold'});await refresh();tell('已更新来源状态')})
form('bookForm',async d=>{await api('book',{manifest:JSON.parse(d.manifest),digest:d.digest.trim()});await refresh();tell('台账已更新，缺失记录已隔离')})
form('link',async d=>{await api('link',d);await refresh();tell('已重新核算共同上游')})
bind($('quit'),async()=>{if(confirm('关闭本机服务？已提交的记录会保留。')){await api('quit');document.body.replaceChildren(el('article','服务已关闭。再次运行启动程序即可打开图书馆。'))}})



const signal6=v=>({high:'高信号',low:'低信号'})[v]||'暂停'
bind($('liveLab'),async()=>{
 const x=await api('lab6')
 let box=$('labResult')
 box.replaceChildren(el('h3','实验一 · 观测拆分'))
 for(let k of x.steps)box.append(el('p',k.title+'　→　'+(k.value||'暂停')+'　·　'+k.groups+' 组独立观测'))
 box.append(el('h3','实验二 · 同一输入 60'),el('p','初始阈值 '+x.initial.candidate.join(' / ')+'，独立验证发现反例。补证后为 '+x.rechecked.candidate.join(' / ')+'。'),
 el('p','模式 0 · '+signal6(x.answers[0])+'　　模式 1 · '+signal6(x.answers[1])),details(x,'查看两项模拟实验的证据变化'))
})
const gridState={tested:'验证通过',conflict:'证据冲突',shared_origin:'发现共同观测',shared_station:'来源重复',counterexample:'发现反例',non_monotone:'超出单调规则范围',collecting:'待补充',missing_boundary:'待验证分界',need_second_station:'需要另一验证来源',capacity:'超过样本上限'}
function drawGrid(r){
 let box=$('gridResult')
 box.replaceChildren()
 if(r.status)box.append(el('h3',r.status==='conflict'?'模型分歧，需复测当前读数':signal6(r.value)))
 if(!r.models?.length)box.append(el('p','当前没有已核实的组合读数。'))
 for(let d of r.models||[]){
  box.append(el('p',d.model+' · '+(gridState[d.status]||d.status)+' · '+(d.candidate?.join(' / ')||'未形成阈值')))
  for(let [m,x,k] of d.request)box.append(el('p','模式 '+m+'，输入 '+x+' · '+({verify:'独立验证',train:'采集训练样本',recheck:'复核反例'})[k]))
 }
 box.append(details(r,'查看规则版本与依赖'))
}
form('gridQuery',async d=>drawGrid(await api('grid_predict',{series:d.series,mode:Number(d.mode),x:Number(d.x)})))
form('gridAdd',async d=>{
 const items=d.rows.trim().split('\n').map(line=>{
  let v=line.split('|').map(s=>s.trim())
  if(v.length!==7||v.some(t=>!t))throw Error('每条样本需要七个字段')
  return {series:d.series,model:d.model,checked:!!d.checked,mode:Number(v[0]),x:Number(v[1]),y:v[2],partition:v[3],src:v[4],capture:v[5],receipt:v[6]}
 })
 const r=await api('grid_batch',{items})
 await refresh()
 drawGrid(r)
 tell('已保存 '+r.observations.length+' 条，其中已核实 '+r.observations.filter(o=>o.stage==='observed').length+' 条')
})
let pendingReview=null
function forgetReview(){pendingReview=null;$('reviewCommit').hidden=true;$('reviewEffect').replaceChildren()}
$('reviewForm').addEventListener('input',forgetReview)
form('reviewInfo',async d=>{forgetReview();$('inspection').textContent=json(await api('inspect_review',d))})
form('reviewForm',async d=>{
 forgetReview()
 let args={record:JSON.parse(d.packet),digest:d.digest.trim()}
 let r=await api('preview_review',args)
 $('reviewEffect').replaceChildren(el('p','预计变化 '+r.changed+' 个知识槽。'+r.note),details(r,'查看变更前后状态'))
 pendingReview={args,workspace}
 $('reviewCommit').hidden=false
})
bind($('reviewCommit'),async()=>{
 if(!pendingReview||pendingReview.workspace!==workspace)throw Error('请在当前工作区重新预览')
 const r=await api('adjudicate',pendingReview.args)
 forgetReview();$('inspection').textContent='';await refresh();tell('已写入复核事件 #'+r.event)
})



const permissions={read:'读取',search:'检索',evidence:'查证据',dependencies:'查依赖',history:'查历史',add:'新增',batch:'批量导入',verify:'申请核实',revise:'修订',withdraw:'撤回'}
let modifying=null,auditCursor=null
const labels=(items,dict)=>items.map(x=>dict[x]).join('、')||'无'
const modes=x=>x?(x.fts?'全文索引':'轻量模式')+(x.concepts?' + 概念索引':''):'历史设置未知'
function clearKey(){$('secret').textContent='';$('newSecret').hidden=true}
function selectActions(){
 const n=[0,5,8,9,10][$('level').value]
 if(n!=null)all('#grantActions input').forEach((box,i)=>box.checked=i<n)
}
function resetGrant(g=null){
 clearKey();modifying=g
 $('agentName').value=g?.name||''
 $('delegated').value=(g?.delegated||[]).join(',')
 $('agentTTL').value='86400'
 $('level').value=g?'custom':'1'
 $('grantTitle').textContent=g?'调整或重新绑定 · '+g.name:'新建授权'
 $('saveGrant').textContent=g?'核对并换发凭据':'核对并签发'
 all('#grantKinds input').forEach(box=>box.checked=g?g.kinds.includes(box.value):box.value==='fact')
 if(g)all('#grantActions input').forEach(box=>box.checked=g.actions.includes(box.value))
 else selectActions()
}
function picks(id,options){
 for(const [value,label] of Object.entries(options)){
  const box=el('input'),line=el('label',undefined,'check')
  box.type='checkbox';box.value=value
  if(id==='grantActions')box.addEventListener('change',()=>{$('level').value='custom'})
  line.append(box,el('span',label));$(id).append(line)
 }
}
async function grants(before){
 const info=await api('owner.list',{before})
 $('accessLog').textContent=json(info.audit)
 auditCursor=info.audit.at(-1)?.id
 $('olderAudit').hidden=info.audit.length<50
 if(before)return
 $('agentAddress').textContent=location.origin+'/agent'
 $('agentScope').textContent='库实例 '+info.instance
 $('grantList').replaceChildren()
 if(!info.grants.length)$('grantList').append(el('p','暂无授权。默认拒绝所有第三方请求。'))
 for(const g of info.grants){
  const card=el('article',undefined,'grantCard'),line=el('div',undefined,'row')
  line.append(el('b',g.name),badge(g.detached?'仅有历史记录':g.active?'已授权':g.revoked?'已撤销':g.epoch!==epoch?'需重新绑定':g.actions.length?'已到期':'无权限',g.active))
  const expires=g.detached?'未授权 · '+g.principal.slice(0,10):g.expiry?new Date(g.expiry*1000).toLocaleString():'长期'
  card.append(line,el('p',labels(g.kinds,kinds)+'　·　'+expires),el('p',labels(g.actions,permissions)))
  if(g.delegated?.length)card.append(el('p','已委托版本 '+g.delegated.join('、')))
  const actions=el('div',undefined,'row')
  actions.append(btn('调整或重新绑定',()=>{resetGrant(g);$('grantEditor').scrollIntoView()}))
  if(!g.revoked&&!g.detached)actions.append(btn('撤销',async()=>{
   if(!confirm('立即撤销 '+g.name+' 的全部访问权限？'))return
   await api('owner.revoke',{principal:g.principal,version:g.version,confirm:true})
   resetGrant();await grants()
  }))
  card.append(actions);$('grantList').append(card)
 }
 $('requests').replaceChildren()
 if(!info.requests.length)$('requests').append(el('p','暂无待核实请求'))
 for(const x of info.requests)$('requests').append(btn('#'+x.id+' · '+x.by+'　'+x.reason,async()=>{await refresh();await detail(x.id)}))
}
picks('grantActions',permissions);picks('grantKinds',kinds)
$('level').addEventListener('change',selectActions)
bind($('clearGrant'),()=>resetGrant())
bind($('forgetKey'),clearKey)
bind($('reloadGrants'),async()=>{clearKey();await refresh();await grants()})
bind($('olderAudit'),()=>grants(auditCursor))
form('grantForm',async()=>{
 const selected=id=>all('#'+id+' input:checked').map(box=>box.value)
 const actions=selected('grantActions'),types=selected('grantKinds'),name=$('agentName').value.trim(),ttl=Number($('agentTTL').value)
 if(!types.length)throw Error('请至少选择一个分类')
 const change=modifying?.detached?'确认这是原身份？重绑后可管理该身份原有候选。':modifying?'换发后旧凭据立即失效。':'签发独立凭据。'
 if(!confirm([change,name,labels(types,kinds),labels(actions,permissions),$('agentTTL').selectedOptions[0].textContent,'确认以上授权？'].join('\n')))return
 const delegated=list($('delegated').value).map(Number)
 if(delegated.some(i=>!Number.isSafeInteger(i)||i<=0))throw Error('记录编号应为正整数')
 if(delegated.length&&!confirm('另行授权 '+name+' 处理记录 '+delegated.join('、')+'？修订或撤回将影响依赖这些记录的知识。'))return
 const grant=await api('owner.grant',{delegated,confirm_delegation:!!delegated.length,name,actions,kinds:types,ttl,principal:modifying?.principal,version:modifying?.version,rebind:modifying?.detached,confirm:true})
 resetGrant()
 if(grant.credential){
  $('secret').textContent=grant.credential;$('newSecret').hidden=false;$('newSecret').scrollIntoView({block:'center'})
 }else tell('该身份禁止访问，没有签发凭据。')
 await grants()
})

let epoch=null,life=null,prepared=null,indexChange=''
const choice=$('action12')
const flags={new:'创建独立空库。原来的知识不会自动转入。',open:'使用已有实例。若没有身份记录，请改用迁移或升级。',restore:'请选择 chain- 开头的 JSON 清单。所需 .kcr 文件须同目录。',upgrade:'核对旧库并先留恢复点。已有知识复制到新目录，旧文件保持原状。',move:'复制整个当前库和历史，核验后再切换。请先关闭其他写入程序。',rollback:'切回上一次使用的库。此后新增的知识仍留在现用库。',legacy:'仅使用独立保存的旧版完整回执和最后终点。旧版未记录实例号，恢复后会分配新身份。'}
function bytes12(n){return !Number.isFinite(n)?'未知':n>=1073741824?(n/1073741824).toFixed(2)+' GiB':n>=1048576?(n/1048576).toFixed(2)+' MiB':n.toLocaleString()+' B'}
function display12(info){
 const a=info.active
 $('lifeTitle').textContent=a?'当前图书馆':'先选择图书馆'
 $('libSummary').textContent=info.error|| (a?modes(a.indexes)+'　·　版本 '+a.head[0]+'　·　数据库 '+bytes12(a.bytes)+'　·　可用 '+bytes12(a.free):'首次使用请新建，已有知识请打开、迁移或恢复。系统不会自动创建空库。')
 $('libBadge').textContent=a?'已启用 · '+a.format:'尚未连接'
 $('where').textContent=a?a.path:info.unavailable||''
 $('identityInfo').textContent=json({软件与协议:info.versions,实例:a?.instance,范围:a?.scope,终点:a?.head,授权代次:epoch,上一个库:info.previous?.path})
 $('discovery').replaceChildren()
 for(const row of info.known){
   const box=el('article')
   box.append(el('b',(row.format||'未知格式')+' · '+row.compatibility),el('p',row.path),el('p','实例 '+(row.instance||'未登记')+'　事件 '+(row.head?.[0]??'未知')))
   if(row.head)box.append(btn('选择此库',()=>{choice.value=row.instance?'open':'upgrade';configure12();$('origin12').value=row.path;$('steps').scrollIntoView()}))
   $('discovery').append(box)
 }
 choice.querySelector('[value=move]').disabled=!a
 choice.querySelector('[value=rollback]').disabled=!info.previous
 $('target12').value=info.suggested
 choice.value=a?'move':info.error||info.known.some(x=>x.instance)?'open':info.known.length?'upgrade':'new'
 configure12()
}
function configure12(){
 const c=choice.value
 $('kindNote').textContent=flags[c]+(c==='rollback'?' '+life.previous?.path:'')
 $('srcRow').hidden=!['open','upgrade','restore','legacy'].includes(c)
 $('srcTitle').textContent=c==='restore'?'清单文件的绝对路径':c==='legacy'?'备份目录的绝对路径':'数据库文件 block.db 的绝对路径'
 $('pinRow').hidden=c!=='restore'
 $('oldRows').hidden=c!=='legacy'
 $('useLast12').hidden=c!=='restore'||!life.last
 $('dstRow').hidden=['open','rollback'].includes(c)
 $('index13').value='preserve';$('indexRow').hidden=$('dstRow').hidden
 $('consent12').checked=false
 for(const id of ['origin12','hash12','receipts12','last12'])$(id).value=''
}
choice.addEventListener('change',configure12)
bind($('useLast12'),()=>{$('origin12').value=life.last.file;$('hash12').value=life.last.pin})
function summary12(r){
 const g=el('div',undefined,'lifeCounts')
 for(const [k,v] of Object.entries({nodes:'知识版本',evidence:'采集记录',events:'历史事件',dependency_rows:'依赖表行数',duplicates:'重复正文',conflict_candidates:'潜在冲突槽'})){
   const c=el('div');c.append(el('b',r[k]??'未知'),el('span',v));g.append(c)
 }
 return g
}
function phase12(n){
 $('lifePlan').hidden=n!==1;$('lifeButtons').hidden=n===1
 $('prepare12').hidden=n!==2;$('switch12').hidden=n!==3
 all('.rail strong').forEach((e,i)=>e.classList.toggle('now',i===n-1))
}
async function step12(op,data,desc){
 const result=$('lifeResult')
 $('lifeButtons').hidden=true
 result.replaceChildren(el('p',desc))
 try{return await api(op,data)}
 catch(e){phase12(1);result.replaceChildren(el('p','未切换。请核对路径、权限、版本及备份。'+e.message,'warn'));throw e}
}
form('lifePlan',async()=>{
 const spec={kind:choice.value,index:$('index13').value,source:$('origin12').value.trim(),target:$('target12').value.trim(),pin:$('hash12').value.trim(),
  receipts:$('receipts12').value,end:$('last12').value,authorize:$('consent12').checked}
 const x=await step12('life.preview',{spec},'正在检查路径、容量与来源…')
 prepared=x.ticket;phase12(2)
 indexChange=x.confirm_index?modes(x.original)+' → '+modes(x.indexes):''
 $('lifeResult').replaceChildren(el('h3','请核对目标和历史终点'),el('p',x.source?'来自 '+x.source:'独立新库'),
   el('p','目标 '+x.target),el('b','检索模式　'+(indexChange||modes(x.indexes))),el('p','实例 '+x.instance+' · 事件终点 '+x.end[0]),summary12(x.counts),
   el('p','预留估算 '+bytes12(x.estimate)+' · 可用 '+bytes12(x.available)+'。估算不保证足够。'),
   ...x.risks.map(r=>el('p',r)),details(x,'查看完整预览'))
})
bind($('prepare12'),async()=>{
 if(indexChange&&!confirm('确认新副本的检索设置？ '+indexChange))return
 const x=await step12('life.prepare',{ticket:prepared,confirm_index:!!indexChange},'正在核验并试恢复，完成后需另行确认切换…')
 prepared=x.ticket;phase12(3)
 $('lifeResult').replaceChildren(el('h3','核验通过，尚未切换'),el('p',x.verified.path),el('b',modes(x.verified.indexes)),summary12(x.verified),
    el('p','实例 '+x.verified.instance),el('p','完整事件流 SHA-256 '+x.canonical_sha256),
    ...(x.restore_point?[el('p','请独立保存恢复点及清单摘要'),el('pre',json(x.restore_point))]:[]),details(x,'查看核验结果'))
})
bind($('switch12'),async()=>{
 if(!confirm('确认切换到已核验的图书馆？旧授权将失效。'))return
 await step12('life.activate',{ticket:prepared,confirm:true},'正在切换…')
 location.reload()
})
bind($('cancel12'),async()=>{await api('life.cancel');phase12(1);$('lifeResult').replaceChildren(el('p','已取消切换，保留原库与已完成的副本。'))})
async function start12(){
 life=await api('life.status');epoch=life.epoch
 display12(life);phase12(1)
 if(life.active)await change('library')
 else{
  for(const n of all('aside [data-page],#workspace,#visit'))n.disabled=n.dataset.page!=='transfer'
  $('rev').textContent='未连接'
  await navigate('transfer')
 }
}
start12().catch(e=>tell(e.message,true))
