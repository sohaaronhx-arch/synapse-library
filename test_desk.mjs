// Node 18+. A DOM test double driving actual desk.js and its local HTTP server.
// This never controls an external browser. It cannot verify layout or real input behaviour.
import {spawn} from 'node:child_process'
import {createInterface} from 'node:readline'
import {mkdtempSync,rmSync,existsSync} from 'node:fs'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {fileURLToPath} from 'node:url'
import {runInNewContext} from 'node:vm'
import assert from 'node:assert/strict'
process.chdir(fileURLToPath(new URL('.',import.meta.url)))
const root=mkdtempSync(join(tmpdir(),'test-library-')),home=join(root,'目录')
let app,log=[],url,token,http=0,expected=0
class Element {
 constructor(t='div'){this.tag=t;this.dataset={};this.children=[];this.listeners={};this.value='';this.elements=[];this.hidden=false;this.classList={toggle(){}}}
 set textContent(v){this.children=[String(v)]}
 get textContent(){return this.children.map(x=>typeof x==='string'?x:x.textContent).join(' ')}
 append(...v){this.children.push(...v)}
 add(v){this.append(v)}
 replaceChildren(...v){this.children=v}
 reset(){}
 querySelector(){return new Element()}
 addEventListener(t,fn){this.listeners[t]=fn}
 async emit(t='click'){assert(!this.disabled&&!this.hidden);await this.listeners[t]({target:this,preventDefault(){}})}
}
async function boot(){
 let py=process.env.PYTHON||'python3'
 app=spawn(py,['-B','-X','utf8',...(existsSync('dist/Synapse.pyz')?['dist/Synapse.pyz']:['-m','synext.desk']),'--home',home,'--no-open'],{stdio:['ignore','pipe','inherit'],env:{...process.env,HOME:root,USERPROFILE:root}})
 const stream=createInterface({input:app.stdout})
 const first=await stream[Symbol.asyncIterator]().next()
 if(first.done)throw Error('server did not start')
 const entry=new URL(first.value)
 assert.equal(entry.hostname,'127.0.0.1')
 url=entry.origin;token=entry.hash
 let blocked=await fetch(url+'/api',{method:'POST',body:'{}'})
 assert.equal(blocked.status,403)
}
async function mount(){
 const html=await (await fetch(url)).text(),js=await(await fetch(url+'/desk.js')).text()
 let nodes={},nav=[],sections=[],reload=false,ack=true
 for(let m of html.matchAll(/<([a-z]+)[^<>]*?\bid="([^"]+)"[^<>]*>/gi)){
   assert(!nodes[m[2]],'duplicate id '+m[2])
   let n=nodes[m[2]]=new Element(m[1])
   n.id=m[2];n.hidden=m[0].includes(' hidden')
   if(n.tag==='section')sections.push(n)
 }
 for(let m of html.matchAll(/<button data-page="([^"]+)"/g)){
    const n=new Element(); n.dataset.page=m[1];nav.push(n)
 }
 const $=x=>{assert(nodes[x],'missing '+x);return nodes[x]}
 $('inputForm').elements.kind={options:[]}
 $('after').value='0'
 let document={body:new Element(),getElementById:$,createElement:t=>new Element(t),querySelectorAll:q=>
    q==='[data-page]'||q==='nav button'?nav:q==='main section'?sections:q.startsWith('aside ')?[...nav,$('workspace'),$('visit')]:[]}
 const world={document,location:{hash:token,reload(){reload=true}},window:{scrollTo(){}},confirm:()=>ack,clearTimeout(){},setTimeout(){},
    HTMLFormElement:Element,Option:Element,FormData:class{constructor(form){return Object.entries(form.fields||{})}},
    fetch:async(path,o)=>{assert.equal(path,'/api');http++;const r=await fetch(url+path,{...o,headers:{...o.headers,Origin:url}})
        if(!r.ok)expected++;return r}}
 await runInNewContext(js,world)
 const navigate=async x=>{await nav.find(v=>v.dataset.page===x).emit();assert(!$(x).hidden)}
 async function prepare(kind,folder,from='',pin='',bad=false){
    if($('transfer').hidden)await navigate('transfer')
    $('action12').value=kind;await $('action12').emit('change')
    $('target12').value=join(root,folder);$('origin12').value=from;$('hash12').value=pin;$('consent12').checked=true
    await $('lifePlan').emit('submit')
    if(bad){assert.match($('lifeResult').textContent,/未切换/);return}
    assert.match($('lifeResult').textContent,/请核对目标/);await $('prepare12').emit()
    assert.match($('lifeResult').textContent,/核验通过/)
    ack=false;await $('switch12').emit();assert(!reload);ack=true
    await $('switch12').emit();assert(reload,$('notice').textContent);log.push(kind)
    const newUI=await mount();assert(!newUI.$('ask').hidden);return newUI
 }
 async function query(q){
    await navigate('ask');$('question').value=q;await $('askForm').emit('submit')
    assert.match($('answer').textContent,/蓝色/)
 }
 async function backup(){
    await navigate('backup');await $('copy').emit('submit')
    const s=$('snapshot').textContent
    return JSON.parse(s.slice(s.indexOf('\n')+1))
 }
 return {$,prepare,navigate,query,backup}
}
async function stop(page){
 const done=new Promise(resolve=>app.once('exit',resolve))
 await page.$('quit').emit()
 assert.equal(await done,0)
}
try{
 await boot()
 let ui=await mount()
 assert.equal(ui.$('rev').textContent,'未连接')
 ui=await ui.prepare('new','first')
 await ui.navigate('write')
 const form=ui.$('inputForm')
 form.fields={requires:'',common:'',kind:'fact',entity:'银杯',relation:'颜色',aliases:'silver cup',value:'蓝色',src:'ref',body:'观测',checked:'on',capture:'one',receipt:'one'}
 await form.emit('submit')
 assert.match(ui.$('records').textContent,/银杯/,ui.$('notice').textContent)
 await ui.query('What colour is silver cup?')
 const base=await ui.backup()
 ui.$('time').value='42';await ui.$('clock').emit('submit')
 const next=await ui.backup()
 assert.deepEqual(next.base,base.end)
 await ui.prepare('restore','fault',next.manifest,'0'.repeat(64),true)
 assert(!existsSync(join(root,'fault')))
 ui=await ui.prepare('restore','restored',next.manifest,next.manifest_sha256)
 await ui.query('银杯是什么颜色？')
 ui=await ui.prepare('move','moved')
 ui=await ui.prepare('rollback','ignore')
 ui=await ui.prepare('open','ignore',join(root,'moved','block.db'))
 await stop(ui);await boot();ui=await mount();await ui.query('银杯是什么颜色？')
 await ui.$('visit').emit()
 for(let i=1;i<=12;i++){
   await ui.$('advance').emit()
   assert(ui.$('step').textContent.includes(i+' / 12'),ui.$('notice').textContent)
 }
 await ui.backup()
 ui.$('workspace').value='library';await ui.$('workspace').emit('change')
 assert.equal(ui.$('after').value,0)
 assert(ui.$('rev').textContent.includes('版本 '+next.end[0]))
 await stop(ui)
 assert.equal(expected,1)
 console.log(JSON.stringify({method:'desk.js with DOM double + live loopback HTTP. No browser rendering.',switches:log,requests:http,expected_negative:expected,invalid_token_blocked:true,tour:12,restart:true}))
}finally{if(app&&app.exitCode===null)app.kill();rmSync(root,{recursive:true,force:true})}
