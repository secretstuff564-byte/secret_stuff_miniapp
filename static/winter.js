const land=document.getElementById('land')
function landscape(){
  const w=land.clientWidth,h=land.clientHeight
  const ctx=land.getContext('2d')
  const ratio=Math.min(devicePixelRatio,2)
  land.width=w*ratio
  land.height=h*ratio
  ctx.scale(ratio,ratio)
  let seed=97
  function random(){seed=seed*16807%2147483647;return seed/2147483647}
  function polygon(points,fill){
    ctx.fillStyle=fill
    ctx.beginPath()
    for(const [x,y] of points)ctx.lineTo(x,y)
    ctx.closePath()
    ctx.fill()
  }
  const sky=ctx.createLinearGradient(0,0,0,h)
  ;['#061329','#103267','#397ca6','#aacfe8','#eaf4ff'].forEach((c,i)=>sky.addColorStop(i/4,c))
  ctx.fillStyle=sky
  ctx.fillRect(0,0,w,h)
  ctx.globalCompositeOperation='screen'
  for(let layer=0;layer<2;layer++){
    for(let x=0;x<w+h*.12;x++){
      const t=x/w
      const y=h*(.35+.12*Math.sin(t*6+layer*1.9)+.064*Math.sin(t*11+layer)+.08*layer)
      const g=ctx.createLinearGradient(x-h*.12,y-h*.38,x,y+h*.055)
      const hue=layer?'116,86,246':'35,244,203'
      g.addColorStop(0,'rgba('+hue+',0)')
      g.addColorStop(.82,'rgba('+hue+','+(.22+random()*.12)+')')
      g.addColorStop(1,'rgba('+hue+',0)')
      polygon([[x-h*.12,y-h*.39],[x-h*.12+2,y-h*.39],[x+2,y+h*.07],[x,y+h*.07]],g)
    }
  }
  for(let i=0;i<w*.26;i++){
    const x=random()*w,y=random()*h*.6,r=random()*1.3
    ctx.fillStyle='rgba(255,255,255,'+random()+')'
    ctx.beginPath();ctx.arc(x,y,r,0,Math.PI*2);ctx.fill()
    if(i%22===0){ctx.fillRect(x-4,y-.45,8,.9);ctx.fillRect(x-.45,y-6,.9,12)}
  }
  ctx.globalCompositeOperation='source-over'
  function ridge(x1,y1,x2,y2,roughness,points){
    if(x2-x1<2){points.push([x1,y1]);return}
    const x=(x1+x2)/2,y=(y1+y2)/2+(random()-.5)*roughness
    ridge(x1,y1,x,y,roughness*.61,points)
    ridge(x,y,x2,y2,roughness*.61,points)
  }
  for(let j=0;j<3;j++){
    let points=[]
    let start=.47+j*.11
    const count=Math.ceil(w/155)+3
    for(let k=0;k<count;k++){
      const y=n=>h*(start+.13*Math.sin(n*3.47+j)+.14*(1-Math.abs(n/count-.5)*2))
      ridge(w*k/count,y(k),w*(k+1)/count,y(k+1),h*.11,points)
    }
    polygon([...points,[w,h],[0,h]],['#779bc6','#456ba2','#224473'][j])
    for(let i=0;i<points.length-1;){
      const next=Math.min(i+4+Math.floor(random()*12),points.length-1)
      const [x,y]=points[next], [px,py]=points[i]
      const end=(x+px)/2-h*(.03+random()*.14)
      polygon([...points.slice(i,next+1),[end,Math.max(y,py)+h*(.08+.16*random())]],py>y?'#eefaff7a':'#a0c8f036')
      i=next
    }
  }
  for(let layer=0;layer<2;layer++){
    const color=layer?'#122c50':'#2c5178'
    for(let x=-10;x<w+30;x+=3+random()*8){
      let edge=Math.pow(Math.abs(x/w-.5)*2,3)
      let y=h*(.87+.05*layer-.12*edge)
      let size=h*(.04+.11*random()+edge*.22*random())
      polygon([[x-size*.11,y],[x+size*.11,y],[x+size*.11,h],[x-size*.11,h]],color)
      for(let k=1;k<=9;k++){
        let a=y-size+size*k*.098,r=size*(.021+k*.014)
        polygon([[x,a-size*.14],[x-r,a+size*.07],[x,a],[x+r,a+size*.07]],color)
      }
    }
  }
  const mist=ctx.createLinearGradient(0,h*.60,0,h)
  mist.addColorStop(0,'#eaf3ff00')
  mist.addColorStop(.75,'#eaf3ffe0')
  mist.addColorStop(1,'#eaf3ff')
  ctx.fillStyle=mist
  ctx.fillRect(0,0,w,h)
}
if(land){landscape();window.addEventListener('resize',landscape)}
const snow=document.getElementById('snow')
if(snow){
  for(let i=0;i<70;i++){
    const dot=document.createElement('i')
    const size=1+Math.random()*4
    dot.style.cssText='left:'+Math.random()*100+'%;width:'+size+'px;height:'+size+'px;opacity:'+(Math.random()*.6+.35)+';animation-duration:'+(7+Math.random()*14)+'s;animation-delay:-'+Math.random()*22+'s'
    snow.append(dot)
  }
}
window.addEventListener('scroll',()=>document.querySelector('header').classList.toggle('scrolled',scrollY>100),{passive:true})
