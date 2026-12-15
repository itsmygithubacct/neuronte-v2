'use strict'
const el=id=>document.getElementById(id)
const data=JSON.parse(el('collection').textContent)
const all=data.families
const charset=new Set([...data.characters])
const cards=new Map()
const key='neuronte.atlas.01'
const ids=new Set(all.map(f=>f.id))
const saved=new Set()
let filters=[],active=null,upper=false,favorites=false,timer=0
const context=document.createElement('canvas').getContext('2d')
const theme=night=>{
  document.documentElement.dataset.theme=night?'night':'day'
  el('theme').setAttribute('aria-pressed',String(night))
  el('theme').textContent=night?'Day':'Night'
  try{localStorage.setItem('neuronte.atlas.surface',night?'night':'day')}catch{}
}
const make=(tag,cls,text)=>{
  const node=document.createElement(tag)
  if(cls)node.className=cls
  if(text!==undefined)node.textContent=text
  return node
}
function message(line){
  el('notice').textContent=line
  el('notice').hidden=false
  clearTimeout(timer)
  timer=setTimeout(()=>{el('notice').hidden=true},2700)
}
function checkText(line,errorId){
  const unsupported=[...new Set([...line.normalize('NFC')].filter(c=>!charset.has(c)))]
  el(errorId).hidden=unsupported.length===0
  el(errorId).textContent=unsupported.length?'Outside this set, so your browser may use another font for '+unsupported.join(' '):''
}
function preview(f){
  const s=el('preview').value||f.sample
  return (upper?s.toUpperCase():s).normalize('NFC')
}
function sizeSample(node,f,line,size,minimum,forced=false){
  node.textContent=line
  node.style.fontFamily='"'+f.family+'"'
  context.font='400 '+size+'px "'+f.family+'"'
  const measured=context.measureText(line).width
  const usable=node.clientWidth-6
  const fit=usable>0&&measured>usable?Math.max(minimum,Math.floor(size*usable/measured)):size
  node.style.fontSize=(forced?size:fit)+'px'
}
function starState(btn,f){
  const on=saved.has(f.id)
  btn.textContent=on?'★':'☆'
  btn.setAttribute('aria-pressed',String(on))
  btn.setAttribute('aria-label',(on?'Remove ':'Save ')+f.name+(on?' from saved families':''))
}
function toggle(f){
  if(saved.has(f.id))saved.delete(f.id)
  else saved.add(f.id)
  try{localStorage.setItem(key,JSON.stringify([...saved]))}catch{
    message('This browser will keep the shortlist in this tab. Export it to save a copy.')
  }
  refresh()
  if(active)starState(el('dstar'),active)
}
function card(f){
  const node=make('article','card')
  node.id='family-'+f.id
  const head=make('div','row')
  const title=make('div','title')
  const name=make('button','family',f.name)
  name.addEventListener('click',()=>openFace(f))
  title.append(make('span','id',f.id),name,make('span','label',f.style))
  const star=make('button','star')
  star.addEventListener('click',()=>toggle(f))
  head.append(title,star)
  const spec=make('button','spec')
  spec.setAttribute('aria-label','View '+f.name+' specimen')
  spec.addEventListener('click',()=>openFace(f))
  const bottom=make('div','meta')
  const show=make('button','detail','Specimen')
  show.appendChild(make('span',null,'↗'))
  show.setAttribute('aria-label','Details and downloads for '+f.name)
  show.addEventListener('click',()=>openFace(f))
  bottom.append(make('span',null,f.use+(f.monospace?' · Fixed width':'')),show)
  node.append(head,spec,bottom)
  el('grid').appendChild(node)
  cards.set(f.id,{node,spec,star})
}
function type(){
  const raw=el('preview').value
  checkText(upper?raw.toUpperCase():raw,'warn')
  el('clear').hidden=!raw
  el('px').textContent=el('size').value+' px'
  for(const f of filters){
    const item=cards.get(f.id)
    sizeSample(item.spec,f,preview(f),+el('size').value,Math.min(24,+el('size').value),!!raw)
  }
}
function refresh(){
  const q=el('find').value.toLowerCase().trim().split(/\s+/)
  const g=el('group').value
  filters=all.filter(f=>{
    const s=[f.name,f.id,f.style,f.use,f.sample,data.groups[f.group],f.monospace?'mono fixed width':''].join(' ').toLowerCase()
    return (!favorites||saved.has(f.id))&&(g==='all'||f.group===Number(g))&&q.every(term=>s.includes(term))
  })
  for(const f of all){
    const {node,star}=cards.get(f.id)
    node.hidden=!filters.includes(f)
    node.classList.toggle('is-star',saved.has(f.id))
    starState(star,f)
  }
  el('total').textContent=saved.size
  el('save').hidden=!saved.size
  el('count').textContent=filters.length+' / '+all.length+' families'
  el('empty').hidden=filters.length>0
  el('empty').textContent=favorites&&saved.size===0?'Star a family to save it here. Reset to see the collection.':'No matches. Try another style or reset the filters.'
  el('stars').setAttribute('aria-pressed',String(favorites))
  el('upper').setAttribute('aria-pressed',String(upper))
  type()
}
function detailText(){
  if(!active)return
  const line=(el('edit').value||active.sample).normalize('NFC')
  checkText(line,'detailwarn')
  sizeSample(el('display'),active,line,112,36)
  const safe=[...line].every(c=>charset.has(c))
  const arg=(safe?line:active.sample).replaceAll("'","'\\''")
  const native=Boolean(active.model)
  el('usage').textContent=native?'Render with Neuronte v2':'Use with web/atlas.css'
  el('cmd').textContent=native?'neuronte-atlas --size 96 -o '+active.name.toLowerCase()+'.png -- '+active.name+" '"+arg+"'":
    "font-family: '"+active.family+"', sans-serif; font-weight: 400;"
  if(active.largeModel)el('fullcmd').textContent="neuronte-atlas --extended --size 96 -o bonanza-full.png -- Bonanza '"+arg+"'"
}
function insert(c){
  const edit=el('edit')
  if(edit.value.length-edit.selectionEnd+edit.selectionStart>=edit.maxLength){
    message('The specimen field is full. Select some text to replace.')
    return
  }
  edit.setRangeText(c,edit.selectionStart,edit.selectionEnd,'end')
  edit.focus()
  detailText()
}
function openFace(f,carry=false){
  const was=active
  active=f
  if(!carry||!was||el('edit').value===preview(was))el('edit').value=preview(f)
  el('did').textContent=f.id
  el('dname').textContent=f.name
  el('dstyle').textContent=f.style
  el('dhint').textContent=f.use+(f.monospace?' · Fixed width':' · Proportional')
  starState(el('dstar'),f)
  for(const k of ['ttf','woff2','model','largeModel']){
    el(k).hidden=!f[k]
    if(f[k])el(k).href=f[k]
    else el(k).removeAttribute('href')
  }
  el('full').open=false
  el('full').hidden=!f.largeModel
  if(f.largeModel)el('reader').href='./extras/README.md'
  else el('reader').removeAttribute('href')
  el('alphabet').style.fontFamily='"'+f.family+'"'
  el('alphabet').textContent='ABCDEFGHIJKLMNOPQRSTUVWXYZ\nabcdefghijklmnopqrstuvwxyz\n0123456789    ?!  @#&%   $ € £\nÀ la carte   Zürich   Straße   Łódź'
  el('invlabel').textContent='Explore all '+f.trained+' characters · Select one to add it above'
  el('glyphs').style.fontFamily='"'+f.family+'"'
  if(!el('dialog').open)el('dialog').showModal()
  el('dialog').scrollTop=0
  detailText()
}
function step(dir){
  const options=filters.includes(active)?filters:all
  openFace(options[(options.indexOf(active)+dir+options.length)%options.length],true)
}
function listGlyphs(){
  if(el('glyphs').childElementCount||!el('inventory').open)return
  const frag=document.createDocumentFragment()
  for(const ch of data.characters){
    const num=ch.codePointAt(0).toString(16).toUpperCase().padStart(4,'0')
    const btn=make('button','glyph')
    const b=make('span',null,ch==='\u00ad'?'-':ch)
    btn.append(b,make('small',null,num))
    btn.title='U+'+num
    btn.setAttribute('aria-label','Insert '+btn.title+' '+ch)
    btn.addEventListener('click',()=>insert(ch))
    frag.appendChild(btn)
  }
  el('glyphs').append(frag)
}

function initialize(){
  try{
    const arr=JSON.parse(localStorage.getItem(key)||'[]')
    if(Array.isArray(arr))for(const n of arr)if(ids.has(n))saved.add(n)
    theme(localStorage.getItem('neuronte.atlas.surface')==='night')
  }catch{theme(false)}
  el('edition').textContent='Atlas 01  /  '+all.length+' families  /  '+[...data.characters].length+' characters'
  const signature=all.find(f=>f.name==='Belfry')||all[0]
  document.documentElement.style.setProperty('--feature','"'+signature.family+'"')
  const initials=['A','a','&']
  for(const [i,f] of all.slice(0,3).entries()){
    const tile=make('button','tile')
    tile.title=f.name
    tile.setAttribute('aria-label','Open '+f.name)
    const letter=make('span','letter',initials[i])
    letter.style.fontFamily='"'+f.family+'"'
    tile.append(letter,make('span','id',f.id))
    tile.addEventListener('click',()=>openFace(f))
    el('tiles').append(tile)
  }
  data.groups.forEach((g,i)=>{
    if(!all.some(f=>f.group===i))return
    const opt=make('option',null,g)
    opt.value=String(i)
    el('group').add(opt)
  })
  for(const f of all)card(f)
  el('theme').onclick=()=>theme(document.documentElement.dataset.theme!=='night')
  el('upper').onclick=()=>{upper=!upper;refresh()}
  el('clear').onclick=()=>{el('preview').value='';type();el('preview').focus()}
  el('preview').oninput=type
  el('size').oninput=type
  el('find').oninput=refresh
  el('group').onchange=refresh
  el('stars').onclick=()=>{favorites=!favorites;refresh()}
  el('save').onclick=()=>{
    const rows=['Neuronte Atlas · My shortlist','']
    for(const f of all.filter(f=>saved.has(f.id))){
      rows.push(f.id+'  '+f.family+'  ·  '+f.style,preview(f),'')
    }
    const a=make('a')
    a.href=URL.createObjectURL(new Blob([rows.join('\n')],{type:'text/plain;charset=utf-8'}))
    a.download='Neuronte-shortlist.txt'
    a.click()
    setTimeout(()=>URL.revokeObjectURL(a.href),5000)
  }
  el('reset').onclick=()=>{
    upper=favorites=false
    el('find').value=el('preview').value=''
    el('group').value='all'
    el('size').value=61
    refresh()
  }
  el('prev').onclick=()=>step(-1)
  el('next').onclick=()=>step(1)
  el('dstar').onclick=()=>toggle(active)
  el('edit').oninput=detailText
  el('close').onclick=()=>el('dialog').close()
  el('dialog').onclose=()=>{active=null;el('inventory').open=false}
  el('dialog').onclick=e=>{
    if(e.target!==el('dialog'))return
    const r=e.target.getBoundingClientRect()
    if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)e.target.close()
  }
  el('inventory').ontoggle=listGlyphs
  document.addEventListener('keydown',e=>{
    if(!active||e.target.matches('input,select')||e.altKey||e.metaKey||e.ctrlKey)return
    if(e.key==='ArrowRight'||e.key==='ArrowLeft'){
      e.preventDefault();step(e.key==='ArrowRight'?1:-1)
    }
  })
  refresh()
  let raf
  window.addEventListener('resize',()=>{
    cancelAnimationFrame(raf)
    raf=requestAnimationFrame(()=>{type();detailText()})
  })
  Promise.all(all.map(f=>document.fonts.load('50px "'+f.family+'"','Aa0'))).then(()=>{
    type()
    detailText()
    document.documentElement.dataset.ready='yes'
  }).catch(()=>{message('A font could not load. Reopen the original gallery file.')})
}
initialize()
