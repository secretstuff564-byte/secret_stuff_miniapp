const $ = s => document.querySelector(s)
const el = $('#content'), panel = $('#panel')
const esc = v => String(v??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
const icon = id => '<svg><use href="#'+id+'"/></svg>'
const money = n => Number(n).toLocaleString('ru-RU')+' ₽'
const get = id => products.find(p=>p.id===Number(id))
const label = s => s==='one_size'?'Единый размер':s
const stock = i => get(i.id)?.variants[i.color]?.[i.size] || 0
function load(key) {
  try {
    const values=JSON.parse(localStorage.getItem(key))
    if(!Array.isArray(values)) return []
    if(key==='shopping_cart') return values.filter(i=>i&&Number.isSafeInteger(i.id)&&
      Number.isSafeInteger(i.quantity)&&i.quantity>0&&typeof i.size==='string'&&typeof i.color==='string')
    if(key==='tickets') return values.filter(v=>typeof v==='string'&&/^[a-f0-9]{32}$/.test(v)).slice(0,20)
    return [...new Set(values.filter(Number.isSafeInteger))]
  } catch {return []}
}
let cart = load('shopping_cart'), favorites = load('favorites')
let timer
function toast(message) {
  ;(panel.open?panel:document.body).append($('#toast'))
  $('#toast').textContent=message
  clearTimeout(timer)
  timer=setTimeout(()=>$('#toast').textContent='',2600)
}
function persist(key,value) {
  try {
    localStorage.setItem(key,JSON.stringify(value))
    return true
  } catch {
    toast('Включите хранилище браузера для сохранения')
    return false
  }
}
function sync(key) {
  if(key==='cart'&&!persist('shopping_cart',cart))return false
  if(key==='likes'&&!persist('favorites',favorites))return false
  $('#likes').textContent = favorites.filter(get).length||''
  $('#qty').textContent = cart.reduce((a,i)=>a+i.quantity,0)||''
  document.querySelectorAll('[data-fav]').forEach(b=>b.setAttribute('aria-pressed',favorites.includes(+b.dataset.fav)))
  return true
}
function like(p) {
  return '<button aria-label="В избранное" class="like" data-fav="'+p.id+'" aria-pressed="'+favorites.includes(p.id)+'">'+icon('heart')+'</button>'
}
function picture(src,alt='') {
  return '<img loading="lazy" src="'+esc(src)+'" alt="'+esc(alt)+'">'
}
function grid(list) {
  return list.length?'<section class="grid">'+list.map(p=>
    '<article class="glass"><a href="/product/'+p.id+'"><div class="cover">'+picture(p.images[0],p.name)+
    (p.images[1]?'<img data-hover="'+esc(p.images[1])+'" alt="">':'')+'</div><h3>'+esc(p.name)+'</h3></a>'+like(p)+
    '<div class="line"><b>'+money(p.price)+'</b><button class="quick" data-buy="'+p.id+'" aria-label="Выбрать размер">'+icon('plus')+'</button></div></article>'
  ).join('')+'</section>':'<section class="empty glass">Здесь пока пусто<a class="primary" href="/catalog">Открыть каталог</a></section>'
}
const categories = {'':theme.title,catalog:'Все товары',sale:'Распродажа',...cats}
function links() {
  return Object.entries(categories).map(([k,v])=>'<a class="'+(page===k?'active':'')+'" href="'+
    (k==='catalog'?'/catalog':k?'/category/'+k:'/')+'">'+esc(v)+'</a>').join('')
}
function render() {
  if(pid) return details(get(pid))
  if(page==='cart') return basket()
  let list=products.filter(p=>page==='favorites'?favorites.includes(p.id):page==='catalog'||(page?p.category===page:p.featured))
  const title=page==='favorites'?'Избранное':categories[page]
  displayCatalog(list,title)
}
function modal(html) {
  document.body.append($("#toast"))
  panel.classList.remove("feed")
  panel.innerHTML='<button class="close" aria-label="Закрыть" onclick="panel.close()">×</button>'+html
  panel.showModal()
  panel.scrollTop=0
}
panel.onclick=e=>{
  const r=panel.getBoundingClientRect()
  if(e.target===panel&&(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)) panel.close()
}
$('#browse').onclick=()=>modal('<h2>Каталог</h2><button class="history" onclick="orderHistory()">Мои заказы ↗</button><div class="menu">'+links()+'</div><a href="https://t.me/'+theme.manager+'">Написать менеджеру ↗</a>')
$('#find').onclick=()=>{
  modal('<h2>Поиск</h2><input id="query" placeholder="Название или бренд" type="search"><div id="results"></div>')
  $('#query').focus()
  $('#query').oninput=e=>{
    const q=normalize(e.target.value)
    const matches=products.filter(p=>q.split(/\s+/).every(t=>normalize([p.name,cats[p.category],...Object.keys(p.variants),'№'+p.id].join(' ')).includes(t)))
    $('#results').innerHTML=q?matches.map(p=>'<a class="row" href="/product/'+p.id+'">'+picture(p.images[0])+esc(p.name)+' · '+money(p.price)+'</a>').join('')||'Ничего не найдено':''
  }
}
const colors={'черн':'#222','бел':'white','сер':'#989ca1','графит':'#515663','корич':'#835539','крас':'#db2031','зел':'#397244','голуб':'#84c5fd','син':'#2648a2','джинс':'#526d99','желт':'#ffcf20','оранж':'orange','камуф':'#767755','роз':'pink','беж':'#dfcbb5','фиол':'#815dce'}
function choices(p, index=-1) {
  const old=cart[index]
  let color=old?.color||Object.keys(p.variants).find(c=>Object.values(p.variants[c]).some(n=>n>0))||Object.keys(p.variants)[0]
  let size=old?.size
  const target=panel.open?panel.querySelector('#choices'):$('#choices')
  function draw() {
    const sizes=p.variants[color]||{}
    const available=Object.keys(sizes).filter(s=>sizes[s]>0)
    if(!available.includes(size)) size=available.length===1?available[0]:null
    target.innerHTML='<h4>Цвет</h4><div class="options">'+Object.keys(p.variants).map((c,i)=>{
      const key=Object.keys(colors).find(k=>c.toLowerCase().replaceAll('ё','е').startsWith(k))
      return '<button data-color="'+i+'" aria-pressed="'+(color===c)+'"><i style="background:'+(colors[key]||'conic-gradient(#dcadb1,#86c5dc,#dcadb1)')+'"></i>'+esc(c||'Стандартный')+'</button>'
    }).join('')+'</div><h4>Размер</h4><div class="options">'+Object.entries(sizes).map(([s,n],i)=>
      '<button data-size="'+i+'" aria-pressed="'+(s===size)+'" '+(n?'':'disabled')+'>'+esc(label(s))+'</button>').join('')+
      '</div><button id="add" class="primary" '+(size?'':'disabled')+'>'+(!available.length?'Нет в наличии':!size?'Выберите размер':old?'Сохранить':'В корзину · '+money(p.price))+'</button>'
    target.querySelectorAll('[data-color]').forEach(b=>b.onclick=()=>{color=Object.keys(p.variants)[b.dataset.color];size=null;draw()})
    target.querySelectorAll('[data-size]').forEach(b=>b.onclick=()=>{size=Object.keys(sizes)[b.dataset.size];draw()})
    target.querySelector('#add').onclick=()=>{
      const item={id:p.id,color,size,quantity:old?.quantity||1}
      const other=cart.find((x,i)=>i!==index&&x.id===p.id&&x.color===color&&x.size===size)
      if((other?.quantity||0)+item.quantity>sizes[size]) return toast('Доступно всего '+sizes[size]+' шт.')
      if(old) cart.splice(index,1)
      if(other) other.quantity+=item.quantity
      else cart.push(item)
      if(!sync('cart')){cart=load('shopping_cart');return}
      panel.close()
      if(page==="cart") basket()

      toast(old?'Сохранено':'Добавлено в корзину')
    }
  }
  draw()
}
function details(p) {
  const images=[...p.images,...p.lookbook_images]
  el.innerHTML='<a class="back" href="/category/'+p.category+'">← '+esc(cats[p.category])+'</a><section class="detail glass"><div class="gallery"><button id="zoom">'+picture(images[0],p.name)+'</button><div class="thumbs">'+images.map((src,i)=>'<button data-img="'+i+'">'+picture(src)+'</button>').join('')+
    '</div></div><div><div class="line"><h1>'+esc(p.name)+'</h1>'+like(p)+'</div><h2>'+money(p.price)+'</h2><div id="choices"></div><p>'+esc(p.description)+'</p></div></section>'
  let current=0
  function show(i) {
    current=(i+images.length)%images.length
    $('#zoom img').src=images[current]
    document.querySelectorAll('[data-img]').forEach(b=>b.setAttribute('aria-pressed',+b.dataset.img===current))
    if($('#full')) $('#full img').src=images[current]
  }
  document.querySelectorAll('[data-img]').forEach(b=>b.onclick=()=>show(+b.dataset.img))
  $('#zoom').onclick=()=>{
    modal('<div id="full">'+picture(images[current])+'</div><div class="line"><button id="prev">← Назад</button><button id="next">Далее →</button></div>')
    $('#prev').onclick=()=>show(current-1)
    $('#next').onclick=()=>show(current+1)
    swipe($('#full'))
  }
  function swipe(node) {
    let start
    node.ontouchstart=e=>start=e.touches[0].clientX
    node.ontouchend=e=>{const dx=start-e.changedTouches[0].clientX;if(Math.abs(dx)>45) show(current+Math.sign(dx))}
  }
  swipe($('#zoom'))
  show(0)
  choices(p)
  discover(p)
}
function basket() {
  let total=0
  el.innerHTML='<h1>Корзина</h1>'+(!cart.length?grid([]):'<section class="basket glass">'+cart.map((i,j)=>{
    const p=get(i.id)
    total+=(p?.price||0)*i.quantity
    return '<div class="item">'+(p?'<a href="/product/'+p.id+'">'+picture(p.images[0])+'</a>':'')+'<div><b>'+esc(p?.name||'Товар недоступен')+'</b><br>'+
      '<button data-edit="'+j+'" '+(!p?'disabled':'')+'>'+esc(i.color)+' · '+esc(label(i.size))+' ✎</button>'+
      (stock(i)<i.quantity?'<strong>Недостаточно в наличии</strong>':'')+
      '<div class="line"><div><button data-minus="'+j+'">−</button> '+i.quantity+' <button data-more="'+j+'" '+(i.quantity>=stock(i)?'disabled':'')+'>+</button></div><b>'+money((p?.price||0)*i.quantity)+'</b></div></div><button data-remove="'+j+'" aria-label="Удалить">×</button></div>'
  }).join('')+'<h2>Итого · '+money(total)+'</h2><button class="primary" id="order" '+(cart.some(i=>stock(i)<i.quantity)?'disabled':'')+'>Оформить в Telegram</button></section>')
  el.insertAdjacentHTML('beforeend','<button class="history" onclick="orderHistory()">Мои заказы ↗</button>')
  if(!cart.length) return
  $('#order').onclick=()=>orderReview(total)
}
document.addEventListener('click',e=>{
  const b=e.target.closest('button')
  if(!b) return
  const d=b.dataset
  if(d.fav) {
    const id=+d.fav
    favorites=favorites.includes(id)?favorites.filter(i=>i!==id):[...favorites,id]
    if(page==='favorites') render()
    if(!sync('likes'))favorites=load('favorites')
  }
  if(d.buy||d.edit!==undefined) {
    const p=get(d.buy||cart[d.edit].id)
    modal('<div class="row">'+picture(p.images[0])+'<b>'+esc(p.name)+'<br>'+money(p.price)+'</b></div><div id="choices"></div>')
    choices(p,d.buy?-1:+d.edit)
  }
  if(d.more||d.minus||d.remove) {
    const j=+(d.more||d.minus||d.remove)
    if(d.remove||d.minus&&cart[j].quantity===1) cart.splice(j,1)
    else cart[j].quantity+=d.more?1:-1
    if(!sync('cart'))cart=load('shopping_cart')
    basket()
  }
})
document.addEventListener('pointerover',e=>{
  if(e.pointerType==='touch')return
  const preview=e.target.closest('.cover')?.querySelector('[data-hover]')
  if(preview&&!preview.src) preview.src=preview.dataset.hover
})
function refreshLocal(){
  cart=load('shopping_cart')
  favorites=load('favorites')
  sync()
  if(page==='cart'||page==='favorites')render()
}
window.addEventListener('storage',e=>{
  if(e.key==='shopping_cart'||e.key==='favorites'||e.key===null){
    if(page==='cart'&&panel.open&&e.key!=='favorites')panel.close()
    refreshLocal()
  }
})
window.addEventListener('pageshow',e=>{if(e.persisted)refreshLocal()})
render()
sync()

