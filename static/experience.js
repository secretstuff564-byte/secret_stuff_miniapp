let shown=[]
const normalize=v=>v.toLowerCase().replaceAll('ё','е').trim()
function displayCatalog(list,title){
  const params=new URLSearchParams(location.search)
  const sizes=['XS','S','M','L','XL','XXL','XXXL','one_size']
  const variants=list.flatMap(p=>Object.entries(p.variants))
  const options=[...new Set(variants.flatMap(([,v])=>Object.keys(v)))].sort((a,b)=>sizes.indexOf(a)-sizes.indexOf(b)||a.localeCompare(b))
  const hues=[...new Set(variants.map(([c])=>c))]
  const set=new Set(params.getAll('size').filter(s=>options.includes(s)))
  let color=hues.includes(params.get('color'))?params.get('color'):''
  let budget=Number(params.get('max'))||0
  el.innerHTML='<div class="heading"><h1>'+esc(title)+' <sup id="count"></sup></h1><div class="tools"><button id="filter">'+icon('sliders')+'Фильтры</button>'+
    '<select id="sort" aria-label="Сортировка"><option value="0">По умолчанию</option><option value="1">Сначала дешевле</option><option value="-1">Сначала дороже</option></select></div></div>'+
    (page==='favorites'?'':'<div class="chips">'+links()+'</div>')+'<div id="filters"></div><div id="list"></div>'
  const active=$('.chips .active')
  if(active) $('.chips').scrollLeft=active.offsetLeft-28
  if(['1','-1'].includes(params.get('sort'))) $('#sort').value=params.get('sort')
  function update(){
    const sign=+$('#sort').value
    shown=list.filter(p=>(!budget||p.price<=budget)&&(!color&&!set.size||Object.entries(p.variants).some(([c,sizes])=>
      (!color||color===c)&&Object.entries(sizes).some(([s,n])=>n>0&&(!set.size||set.has(s)))))).sort((a,b)=>sign*(a.price-b.price))
    $('#count').textContent=shown.length
    const names=[...set].map(label)
    if(color)names.push(color)
    if(budget)names.push('до '+money(budget))
    $('#filters').innerHTML=names.length?'<button id="clear">'+esc(names.join(' · '))+' ×</button>':''
    if(names.length)$('#clear').onclick=()=>{set.clear();color='';budget=0;update()}
    $('#list').innerHTML=shown.length||!names.length?grid(shown):'<div class="empty glass">Совпадений нет. Попробуйте другой размер или цену.</div>'
    for(const k of ['size','color','sort','max'])params.delete(k)
    set.forEach(s=>params.append('size',s))
    if(color)params.set('color',color)
    if(budget)params.set('max',budget)
    if(sign)params.set('sort',sign)
    history.replaceState(null,'',location.pathname+(params.size?'?'+params:''))
  }
  $('#sort').onchange=update
  $('#filter').onclick=()=>{
    modal('<h2>Фильтры</h2><form id="facet"><h4>Размер в наличии</h4><div class="options">'+options.map((s,i)=>'<button type="button" data-select="'+i+'" aria-pressed="'+set.has(s)+'">'+esc(label(s))+'</button>').join('')+
      '</div><h4>Цвет</h4><select name="color"><option value="">Любой</option>'+hues.map(c=>'<option '+(color===c?'selected':'')+'>'+esc(c)+'</option>').join('')+
      '</select><h4>Цена до, ₽</h4><input type="number" min="1" name="max" placeholder="Без ограничений" value="'+(budget||'')+'"><button class="primary">Применить</button></form>')
    panel.querySelectorAll('[data-select]').forEach(b=>b.onclick=()=>b.setAttribute('aria-pressed',b.getAttribute('aria-pressed')!=='true'))
    $('#facet').onsubmit=e=>{
      e.preventDefault()
      set.clear()
      panel.querySelectorAll('[data-select][aria-pressed=true]').forEach(b=>set.add(options[b.dataset.select]))
      color=e.target.elements.color.value
      budget=Number(e.target.elements.max.value)
      panel.close()
      update()
    }
  }
  update()
}
function openFeed(){
  if(!shown.length)return toast('Нет товаров для показа')
  let current=0
  function draw(){
    const p=shown[current]
    modal('<div class="slide"><a href="/product/'+p.id+'">'+picture(p.images[0],p.name)+'</a>'+
      '<div class="progress">'+(current+1)+' / '+shown.length+'</div>'+like(p)+'</div>'+
      '<div class="line"><h3>'+esc(p.name)+'</h3><b>'+money(p.price)+'</b></div>'+
      '<div class="controls"><button id="previous" aria-label="Предыдущий">←</button><button class="primary" data-buy="'+p.id+'">Выбрать размер</button><button id="forward" aria-label="Следующий">→</button></div>')
    panel.classList.add('feed')
    let start
    $('.slide').ontouchstart=e=>start=e.touches[0].clientX
    $('.slide').ontouchend=e=>{
      const dx=e.changedTouches[0].clientX-start
      if(Math.abs(dx)>45){e.preventDefault();move(dx>0?-1:1)}
    }
    $('#previous').onclick=()=>move(-1)
    $('#forward').onclick=()=>move(1)
    panel.onkeydown=e=>{
      if(!panel.classList.contains('feed'))return
      if(e.key==='ArrowRight'||e.key==='ArrowLeft')move(e.key==='ArrowRight'?1:-1)
    }
  }
  function move(step){current=(current+step+shown.length)%shown.length;draw()}
  draw()
}
function discover(p){
  const recent=load('recent').filter(id=>id!==p.id&&get(id))
  persist('recent',[p.id,...recent].slice(0,10))
  const related=products.filter(q=>q.id!==pid&&q.category===p.category).sort((a,b)=>Math.abs(a.price-p.price)-Math.abs(b.price-p.price))
  if(related.length)el.insertAdjacentHTML('beforeend','<h2>В этой категории</h2>'+grid(related.slice(0,4)))
  if(recent.length)el.insertAdjacentHTML('beforeend','<h2>Вы смотрели</h2>'+grid(recent.slice(0,4).map(get)))
  $('#choices').insertAdjacentHTML('afterend','<button id="share">Поделиться товаром ↗</button>')
  $('#share').onclick=async()=>{
    try{
      if(navigator.share)await navigator.share({title:p.name,url:location.href})
      else {await navigator.clipboard.writeText(location.href);toast('Ссылка скопирована')}
    }catch(e){if(e.name!=='AbortError')modal('<h2>Ссылка на товар</h2><input readonly value="'+esc(location.href)+'">')}
  }
}
async function orderApi(token,lines){
  let res,body
  try {
    res=await fetch('/api/order',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({token,lines})})
    body=await res.json()
  }catch{
    throw new Error('Связь с магазином прервалась. Повторите попытку с этой же корзиной.')
  }
  if(!res.ok)throw new Error(body.error||'Не удалось загрузить заказ')
  return body.order
}
const summary=lines=>lines.map(i=>i.name+' · '+i.color+' · '+label(i.size)+' × '+i.quantity).join('\n')
function orderReview(total){
  const lines=cart.map(i=>({...i,name:get(i.id).name,price:get(i.id).price}))
  if(!acceptOrders){
    const message='Здравствуйте! Хочу заказать\n'+summary(lines)+'\nИтого '+money(total)
    modal('<h2>Ваш заказ</h2><p>'+esc(message)+'</p><a target="_blank" rel="noopener" class="primary" href="https://t.me/'+theme.manager+'?text='+encodeURIComponent(message)+'">Отправить менеджеру ↗</a>')
    return
  }
  const key=JSON.stringify(lines)
  let pending
  try{pending=JSON.parse(localStorage.getItem('pending'))}catch{}
  if(!pending||pending.key!==key||!/^[a-f0-9]{32}$/.test(pending.token)){
    pending={key,token:Array.from(crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,'0')).join('')}
    if(!persist('pending',pending))return
  }
  modal('<h2>Проверьте заказ</h2><p>'+esc(summary(lines))+'</p><h2>'+money(total)+'</h2><p>Сохраним заявку без оплаты. Затем отправьте номер менеджеру в Telegram, чтобы согласовать доставку.</p><button class="primary" id="confirm">Создать заявку</button><p role="alert"></p>')
  $('#confirm').onclick=async e=>{
    const btn=e.currentTarget
    btn.disabled=true
    try{
      const order=await orderApi(pending.token,lines)
      const ids=load('tickets').filter(t=>t!==pending.token)
      if(persist('tickets',[pending.token,...ids].slice(0,20))){
        try{if(JSON.parse(localStorage.getItem('pending'))?.token===pending.token)localStorage.removeItem('pending')}catch{}
      }
      if(JSON.stringify(cart)===JSON.stringify(lines.map(({name,price,...i})=>i))){
        cart=[]
        sync('cart')
        basket()
      }
      showTicket(order)
    }catch(err){
      btn.disabled=false
      if(btn.isConnected)panel.querySelector('[role=alert]').textContent=err.message
    }
  }
}
function showTicket(o){
  const text='Здравствуйте! Заказ №'+o.number+'\n'+summary(o.items)+'\nИтого '+money(o.total)
  modal('<h2>Заказ №'+o.number+'</h2><b>'+esc(o.title)+'</b><p>'+esc(summary(o.items))+'</p><h2>'+money(o.total)+'</h2>'+
    (o.status==='new'?'<p>Отправьте номер менеджеру для подтверждения заказа.</p>':'')+
    '<a target="_blank" rel="noopener" class="primary" href="https://t.me/'+theme.manager+'?text='+encodeURIComponent(text)+'">Написать менеджеру ↗</a>')
}
async function orderHistory(){
  const ids=load('tickets')
  modal('<h2>Мои заказы</h2><p>Последние заявки с этого устройства</p><div id="tickets">'+(ids.length?'Загрузка…':'Заказов пока нет')+'</div>')
  const target=$('#tickets')
  const results=await Promise.allSettled(ids.map(t=>orderApi(t)))
  if(!ids.length)return
  target.textContent=''
  for(const result of results){
    const o=result.value
    const b=document.createElement('button')
    b.className='ticket'
    b.textContent=o?'№'+o.number+' · '+o.title+' · '+money(o.total):'Заказ недоступен'
    if(o)b.onclick=()=>showTicket(o)
    target.append(b)
  }
}
