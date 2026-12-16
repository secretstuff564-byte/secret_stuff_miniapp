// Keep the original textarea as a fallback when scripting is disabled.
const palette=['Чёрный','Белый','Серый','Графит','Бежевый','Коричневый','Синий','Голубой','Красный','Зелёный','Розовый','Хаки']
const sizes=['XS','S','M','L','XL','XXL','XXXL','one_size',...Array.from({length:13},(_,i)=>String(35+i))]
const label=s=>s==='one_size'?'Единый размер':s
function element(tag,text,cls){
  const e=document.createElement(tag)
  if(cls)e.className=cls
  if(text)e.textContent=text
  return e
}
function button(text,fn,cls){
  const b=element('button',text,cls)
  b.type='button'
  b.onclick=fn
  return b
}
function select(values,title){
  const el=element('select')
  el.setAttribute('aria-label',title)
  el.append(new Option(title,''))
  for(const v of new Set(values)) el.append(new Option(label(v),v))
  el.append(new Option('Свой вариант','*'))
  return el
}
function editor(details){
  const form=details.querySelector('form')
  const raw=form.elements.stock
  const area=form.querySelector('.variants')
  const state=new Map()
  for(const line of raw.value.trim().split('\n')){
    const [color,pairs]=line.split(':')
    state.set(color,new Map(pairs.trim().split(/\s+/).map(pair=>pair.split('='))))
  }
  function sync(){
    raw.value=Array.from(state,([c,v])=>c+': '+Array.from(v,([s,n])=>s+'='+n).join(' ')).join('\n')
  }
  function render(){
    area.replaceChildren()
    for(const [c,values] of state){
      area.append(element('h4',c))
      for(const [s,n] of values){
        const row=element('div','','stepper')
        const count=element('input')
        Object.assign(count,{type:'number',required:true,min:0,max:99999,value:n,inputMode:'numeric'})
        count.setAttribute('aria-label',c+' · '+label(s))
        count.oninput=()=>{values.set(s,count.value);sync()}
        const change=delta=>{
          count.value=Math.min(99999,Math.max(0,Number(count.value)+delta))
          count.oninput()
        }
        const remove=button('×',()=>{
          if(!confirm('Убрать '+c+' / '+label(s)+' из карточки?'))return
          values.delete(s)
          if(!values.size)state.delete(c)
          sync()
          render()
        },'danger')
        remove.setAttribute('aria-label','Убрать '+c+' '+label(s))
        remove.disabled=state.size===1&&values.size===1
        row.append(element('span',label(s)),button('−',()=>change(-1)),count,button('+',()=>change(1)),remove)
        area.append(row)
      }
    }
    const add=element('div','','addition')
    const color=select([...state.keys(),...palette],'Цвет')
    const size=select(sizes,'Размер')
    const custom=(el,title)=>{
      const field=element('input')
      field.placeholder=title
      field.hidden=true
      el.onchange=()=>{field.hidden=el.value!=='*'}
      add.append(el,field)
      return field
    }
    const cOther=custom(color,'Свой цвет')
    const sOther=custom(size,'Свой размер')
    const error=element('small')
    add.append(button('＋ Добавить вариант',()=>{
      const c=color.value==='*'?cOther.value.trim():color.value
      let s=size.value==='*'?sOther.value.trim().toUpperCase():size.value
      if(['ONE','ONE_SIZE'].includes(s))s='one_size'
      if(!c||c.length>40||/[:\n]/.test(c)||!s||s.length>16||/[\s=,:]/.test(s)){
        error.textContent='Укажите цвет и размер'
        return
      }
      const name=[...state.keys()].find(v=>v.toLowerCase().replaceAll('ё','е')===c.toLowerCase().replaceAll('ё','е'))||c
      if(state.get(name)?.has(s)){error.textContent='Такой вариант уже есть';return}
      if(!state.has(name))state.set(name,new Map())
      state.get(name).set(s,1)
      sync()
      render()
    }),error)
    area.append(add)
  }
  render()
  raw.closest('label').hidden=true
  details.dataset.ready='1'
}
document.querySelectorAll('.product').forEach(d=>d.addEventListener('toggle',()=>{
  if(d.open&&!d.dataset.ready)editor(d)
}))
