(() => {
 'use strict';
 const app=document.getElementById('app'),TAU=Math.PI*2;
 let scenes=[],raf=0,last=0,clock=0,time=0,force=true,observer=null,intersector=null,frames=0;
 const hex=(c,a)=>{if(c.startsWith('#')){const v=c.slice(1),full=v.length===3?v.split('').map(x=>x+x).join(''):v;return `rgba(${parseInt(full.slice(0,2),16)},${parseInt(full.slice(2,4),16)},${parseInt(full.slice(4,6),16)},${a})`;}return c;};
 const mix=(a,b,f)=>a+(b-a)*f;
 const clamp=(v,min,max)=>Math.max(min,Math.min(max,v));
 function round(ctx,x,y,w,h,r){ctx.beginPath();ctx.roundRect(x,y,w,h,Math.max(0,Math.min(r,w/2,h/2)));}
 function colors(el=app){const css=getComputedStyle(el);return Object.fromEntries(['bg','panel','raised','fg','muted','line','a','b','c','ink'].map(k=>[k,css.getPropertyValue('--'+k).trim()]));}
 function resize(s){const rect=s.canvas.getBoundingClientRect(),dpr=Math.min(devicePixelRatio||1,2);s.w=Math.max(1,rect.width);s.h=Math.max(1,rect.height);s.canvas.width=Math.round(s.w*dpr);s.canvas.height=Math.round(s.h*dpr);s.ctx.setTransform(dpr,0,0,dpr,0,0);s.dirty=true;}
 function transform(x,y,z,rx,ry,rz){const y1=y*Math.cos(rx)-z*Math.sin(rx),z1=y*Math.sin(rx)+z*Math.cos(rx),x2=x*Math.cos(ry)+z1*Math.sin(ry),z2=-x*Math.sin(ry)+z1*Math.cos(ry);return [x2*Math.cos(rz)-y1*Math.sin(rz),x2*Math.sin(rz)+y1*Math.cos(rz),z2];}
 function glow(ctx,x,y,r,color,strength=.1){if(r<=0)return;const g=ctx.createRadialGradient(x,y,0,x,y,r);g.addColorStop(0,hex(color,strength));g.addColorStop(1,hex(color,0));ctx.fillStyle=g;ctx.fillRect(x-r,y-r,r*2,r*2);}
 function material(s,t,k,state){const{ctx,w,h,c}=s,cx=w*.5,cy=h*.5,r=Math.min(w,h)*.315;
  const quiet=state==='mute',drive=(state==='speak'?1.3:state==='listen'?.8:state==='think'?.55:.35)*k;
  glow(ctx,cx,cy,r*1.65,c.b,.10);const rows=w<220?32:64,cols=w<220?55:100;
  const rx=.65+Math.sin(t*.18)*.17+(s.pointer.y-.5)*.3,ry=t*(state==='think'?.6:.17)+(s.pointer.x-.5)*.6,rz=-.45+Math.sin(t*.22)*.12;
  for(let j=0;j<rows;j++){
   const phi=j/rows*TAU;ctx.beginPath();let open=false;
   for(let i=0;i<=cols;i++){
    const theta=i/cols*TAU;
    if(state==='error'&&i>cols*.1&&i<cols*.15){open=false;continue;}
    const wave=(Math.sin(theta*3+t*1.3+phi*2)*.06+Math.cos(theta*5-t+phi)*.025)*drive;
    const R=r*(state==='think'?.58:.67),tube=r*(.27+wave+.035*Math.sin(t*2+theta*4)*drive);
    const x=(R+tube*Math.cos(phi))*Math.cos(theta),y=tube*Math.sin(phi)*(quiet?.4:1),z=(R+tube*Math.cos(phi))*Math.sin(theta);
    const p=transform(x,y,z,rx,ry,rz),perspective=r*4/(r*4+p[2]);
    const px=cx+p[0]*perspective,py=cy+p[1]*perspective;
    if(!open){ctx.moveTo(px,py);open=true;}else ctx.lineTo(px,py);
   }
   const g=ctx.createLinearGradient(cx-r,cy-r,cx+r,cy+r);g.addColorStop(0,hex(quiet?c.muted:c.a,.30+.42*(Math.sin(phi)+1)/2));g.addColorStop(.47,hex(quiet?c.muted:c.c,.85));g.addColorStop(1,hex(quiet?c.muted:c.b,.5));ctx.strokeStyle=g;ctx.lineWidth=w<220?.7:1.15+(.5+.5*Math.sin(phi))*1.1;ctx.stroke();
  }
  if(w>250){ctx.fillStyle=hex(c.muted,.7);ctx.font='8px Consolas,monospace';ctx.fillText('M / 01',15,h-20);ctx.textAlign='right';ctx.fillText(state.toUpperCase(),w-15,h-20);ctx.textAlign='left';}
 }
 function swarm(s,t,k,state){const{ctx,w,h,c}=s;const formation=s.canvas.dataset.formation||'cloud',count=w<240?160:600,r=Math.min(w,h)*.285,cx=w*.5,cy=h*(h>400?.50:.49),pts=[];
  glow(ctx,cx,cy,r*1.7,c.a,.09);
  if(!s.positions||s.positions.length!==count)s.positions=Array.from({length:count},()=>null);
  const f=s.snap?1:.11;
  for(let i=0;i<count;i++){
   const v=1-2*(i+.5)/count,lat=Math.acos(v),a=i*2.399963229728653,ring=Math.sin(lat);
   let x=ring*Math.cos(a),y=v,z=ring*Math.sin(a);
   if(state==='think'){const b=i*1.7831,q=i/count*TAU;x=(.72+.28*Math.cos(b))*Math.cos(q);y=.28*Math.sin(b);z=(.72+.28*Math.cos(b))*Math.sin(q);}
   if(state==='listen'){const factor=1+.07*k*Math.sin(a*3+t*3);x*=factor;y*=1+.12*k*Math.sin(t*1.2);z*=factor;}
   if(state==='speak'){const factor=1+.18*k*Math.sin(t*4+a*2+lat*3);x*=factor;y*=factor;z*=factor;}
   if(state==='mute'){y*=.10;z*=.35;x*=1.15;}
   if(state==='error'){x*=1.3+.25*Math.sin(i*4);y*=1.3+.3*Math.cos(i*3);z*=1.15;}
   if(formation==='ribbon'||formation==='route'){
    const u=i/(count-1)*2-1,amp=state==='mute'?.04:state==='speak'?.55:state==='think'?.40:.22;
    const drift=Math.sin(u*7+t*(state==='think'?3:1.6)+a*.08)*amp*k;
    if(w>h){x=u*(formation==='route'?3.1:3.3);y=drift+Math.sin(a)*.09;z=Math.cos(a)*.13;}
    else{x=drift+Math.sin(a)*.12;y=u*(formation==='route'?2.0:2.8);z=Math.cos(a)*.12;}
    if(state==='error'){x+=Math.sin(i*2.4)*.22;y+=Math.cos(i*3)*.22;}
   }
   if(formation==='clusters'){
    const centers=[[-.8,-.45],[.8,-.30],[0,.70]],center=centers[i%3];x=x*.32+center[0];y=y*.32+center[1];z*=.32;
   }
   const prev=s.positions[i]||[x,y,z];prev[0]=mix(prev[0],x,f);prev[1]=mix(prev[1],y,f);prev[2]=mix(prev[2],z,f);s.positions[i]=prev;
   const p=formation==='ribbon'||formation==='route'?[...prev]:transform(prev[0],prev[1],prev[2],.15*Math.sin(t*.13),t*(state==='think'?.55:.15),.08*Math.sin(t*.1));
   const depth=3.5/(3.5+p[2]);let px=cx+p[0]*r*depth,py=cy+p[1]*r*depth;
   if(s.pointer.inside){const dx=px-s.pointer.x*w,dy=py-s.pointer.y*h,d=Math.hypot(dx,dy),reach=Math.min(w,h)*.2;if(d<reach&&d>0){const force=(1-d/reach)*22*k;px+=dx/d*force;py+=dy/d*force;}}
   pts.push({x:px,y:py,z:p[2],size:(w<240?.7:1.1)+((1-p[2])/2)*(w<240?.7:1.4),alpha:.22+(1-p[2])*.33,index:i});
  }
  pts.sort((a,b)=>b.z-a.z);
  for(const p of pts){const color=state==='mute'?c.muted:p.index%11===0?c.b:p.index%5===0?c.c:c.a;ctx.fillStyle=hex(color,clamp(p.alpha,.2,.95));ctx.beginPath();ctx.arc(p.x,p.y,p.size,0,TAU);ctx.fill();}
  if(w>330&&state==='think'){ctx.strokeStyle=hex(c.a,.15);ctx.lineWidth=.6;ctx.beginPath();ctx.ellipse(cx,cy,r*1.27,r*.22,-.2,0,TAU);ctx.stroke();}
 }
 function wave(s,t,k,state){const{ctx,w,h,c}=s;const amp=Math.min(h*.28,w*.13)*(state==='mute'?.06:state==='idle'?.22:state==='think'?.42:state==='speak'?1:.75)*k;
  for(let j=0;j<5;j++){const g=ctx.createLinearGradient(0,0,w,0);g.addColorStop(0,hex(c.a,0));g.addColorStop(.25,hex(j%2?c.b:c.a,.25+j*.12));g.addColorStop(.75,hex(j%2?c.a:c.c,.25+j*.12));g.addColorStop(1,hex(c.a,0));ctx.strokeStyle=g;ctx.lineWidth=j===4?1.6:.8;ctx.beginPath();
   const steps=Math.max(40,Math.floor(w/3));for(let i=0;i<=steps;i++){const u=i/steps,envelope=Math.pow(Math.sin(u*Math.PI),2);const y=h*.5+(Math.sin(u*TAU*(1.5+j*.22)+t*(state==='think'?2:3.2)+j*.5)+.4*Math.sin(u*TAU*4-t*2))*amp*envelope;const x=u*w;i?ctx.lineTo(x,y):ctx.moveTo(x,y);}ctx.stroke();}
  if(h>70){ctx.fillStyle=hex(c.a,.55);for(let i=0;i<25;i++){const x=w*.15+i*w*.7/24,dy=Math.sin(i*.7+t*1.4)*amp*.4;ctx.beginPath();ctx.arc(x,h*.5+dy,1.1,0,TAU);ctx.fill();}}
 }
 function routes(s,t,k,state){const{ctx,w,h,c}=s;let nodes=[];
  const board=s.canvas.parentElement.closest('.trama-board');
  if(board){const br=board.getBoundingClientRect();nodes=['voice','request','result'].map(id=>{const n=board.querySelector(`[data-node="${id}"]`);if(!n)return null;const r=n.getBoundingClientRect();return {x:r.left-br.left,y:r.top-br.top,w:r.width,h:r.height};}).filter(Boolean);}
  else{nodes=[{x:w*.08,y:h*.33,w:w*.22,h:h*.28},{x:w*.39,y:h*.19,w:w*.25,h:h*.3},{x:w*.7,y:h*.49,w:w*.23,h:h*.25}];}
  for(let i=0;i<nodes.length-1;i++){const a=nodes[i],b=nodes[i+1],x1=a.x+a.w,y1=a.y+a.h/2,x2=b.x,y2=b.y+b.h/2,span=Math.max(25,Math.abs(x2-x1)*.5);ctx.beginPath();ctx.moveTo(x1,y1);ctx.bezierCurveTo(x1+span,y1,x2-span,y2,x2,y2);ctx.strokeStyle=hex(c.a,state==='mute'?.25:.5);ctx.lineWidth=1.2;ctx.stroke();
   if(state!=='mute'&&state!=='error'){for(let q=0;q<3;q++){const u=((t*(state==='think'?.28:.12)+q/3+i*.17)%1+1)%1;const v=1-u;const x=v*v*v*x1+3*v*v*u*(x1+span)+3*v*u*u*(x2-span)+u*u*u*x2,y=v*v*v*y1+3*v*v*u*y1+3*v*u*u*y2+u*u*u*y2;ctx.fillStyle=c.a;ctx.beginPath();ctx.arc(x,y,2.2,0,TAU);ctx.fill();}}
   for(const [x,y]of[[x1,y1],[x2,y2]]){ctx.fillStyle=c.panel;ctx.strokeStyle=c.a;ctx.beginPath();ctx.arc(x,y,3,0,TAU);ctx.fill();ctx.stroke();}
  }
  if(!board){nodes.forEach((n,i)=>{ctx.fillStyle=c.panel;ctx.strokeStyle=i===1?c.a:c.line;ctx.lineWidth=1;round(ctx,n.x,n.y,n.w,n.h,5);ctx.fill();ctx.stroke();ctx.fillStyle=hex(c.a,.7);round(ctx,n.x+n.w*.13,n.y+n.h*.2,n.w*.25,3,1);ctx.fill();ctx.fillStyle=hex(c.muted,.4);round(ctx,n.x+n.w*.13,n.y+n.h*.5,n.w*.64,2,1);ctx.fill();round(ctx,n.x+n.w*.13,n.y+n.h*.68,n.w*.45,2,1);ctx.fill();});}
 }
 function face(s,t,k,state){const{ctx,w,h,c}=s;const base=Math.min(w*.82,h*.72),bw=base,bh=base*.77,cx=w*.5+(s.pointer.x-.5)*3,cy=h*.49+Math.sin(t*1.7)*(state==='speak'?5:2)*k;
  const rot=(s.pointer.x-.5)*.07+Math.sin(t*1.1)*.02*k;
  ctx.save();ctx.translate(cx,cy);ctx.rotate(rot);const squash=state==='think'?1+.018*Math.sin(t*5)*k:state==='speak'?1+.035*Math.sin(t*7)*k:1;ctx.scale(squash,1/squash);
  ctx.fillStyle=hex(c.fg,.12);ctx.beginPath();ctx.ellipse(0,bh*.64,bw*.43,bh*.065,0,0,TAU);ctx.fill();
  ctx.strokeStyle=c.fg;ctx.lineWidth=2;ctx.beginPath();ctx.moveTo(0,-bh*.5);ctx.lineTo(0,-bh*.5-12);ctx.stroke();ctx.fillStyle=c.a;ctx.beginPath();ctx.arc(0,-bh*.5-15,4,0,TAU);ctx.fill();
  ctx.fillStyle=c.fg;round(ctx,-bw*.5,-bh*.5,bw,bh,Math.min(bw*.18,28));ctx.fill();
  // The companion is a procedural matrix, not a bitmap or third-party mascot.
  const cols=22,rows=14,stepX=bw*.81/cols,stepY=bh*.78/rows,left=-bw*.405,top=-bh*.39;
  const blink=state==='mute'?.14:(t%5>4.78?.14:1),eyeShiftX=(s.pointer.x-.5)*1.9,eyeShiftY=(s.pointer.y-.5)*1.1;
  const eyeY=5+eyeShiftY,eyeL=6.2+eyeShiftX,eyeR=15.3+eyeShiftX;
  for(let row=0;row<rows;row++)for(let col=0;col<cols;col++){
   let lit=false;const ex=Math.min(Math.abs(col-eyeL),Math.abs(col-eyeR)),ey=Math.abs(row-eyeY);
   if(state==='error'){for(const eye of[eyeL,eyeR]){const dx=Math.abs(col-eye);if(dx<2&&Math.abs(ey-dx)<.7)lit=true;}}
   else if(state==='speak'){if(ex<1.8&&Math.abs(row-(eyeY-.6+ex*.6))<.7)lit=true;}
   else if(ex<1.4&&ey<(state==='listen'?2.4:1.9)*blink)lit=true;
   if(state==='think'){if(row===10&&[8,11,14].includes(col)&&Math.floor(t*3)%3===[8,11,14].indexOf(col))lit=true;}
   else if(state==='speak'){if(Math.abs(col-10.5)<2.2&&Math.abs(row-10.4)<1+Math.abs(Math.sin(t*6))*1.3*k)lit=true;}
   else if(state==='error'){if(Math.abs(col-10.5)<2.5&&Math.abs(row-(11.2-Math.abs(col-10.5)*.4))<.6)lit=true;}
   else if(state==='mute'){if(Math.abs(col-10.5)<2.4&&row===10)lit=true;}
   else if(Math.abs(col-10.5)<3&&Math.abs(row-(10.6-Math.pow(col-10.5,2)*.13))<.55)lit=true;
   ctx.fillStyle=lit?c.bg:hex(c.bg,.12);ctx.beginPath();ctx.arc(left+col*stepX,top+row*stepY,Math.min(stepX,stepY)*.29,0,TAU);ctx.fill();
  }
  ctx.fillStyle=c.a;round(ctx,-bw*.39,bh*.5,bw*.18,bh*.07,3);ctx.fill();round(ctx,bw*.21,bh*.5,bw*.18,bh*.07,3);ctx.fill();
  if(state==='listen'){ctx.strokeStyle=hex(c.a,.6);ctx.lineWidth=1.5;for(const dir of[-1,1]){ctx.beginPath();ctx.arc(dir*bw*.56,0,9+3*Math.sin(t*3)*k,dir<0?Math.PI*.65:-Math.PI*.35,dir<0?Math.PI*1.35:Math.PI*.35);ctx.stroke();}}
  ctx.restore();
 }
 function hand(s,t,k){const{ctx,w,h,c}=s,active=s.canvas.dataset.handState==='active';
  const points=[[.48,.85],[.30,.71],[.19,.55],[.12,.42],[.16,.34],[.36,.52],[.33,.35],[.32,.20],[.34,.11],[.47,.48],[.47,.29],[.48,.13],[.50,.05],[.58,.51],[.63,.33],[.67,.20],[.69,.13],[.67,.58],[.76,.45],[.82,.35],[.85,.28]];
  const links=[[0,1],[1,2],[2,3],[3,4],[0,5],[5,6],[6,7],[7,8],[5,9],[9,10],[10,11],[11,12],[9,13],[13,14],[14,15],[15,16],[13,17],[17,18],[18,19],[19,20],[0,17]];
  const scale=Math.min(w*.47,h*.74),oy=h*.13;ctx.strokeStyle=hex(c.line,.7);ctx.lineWidth=.6;for(let i=1;i<8;i++){ctx.beginPath();ctx.moveTo(w*i/8,0);ctx.lineTo(w*i/8,h);ctx.stroke();}for(let i=1;i<6;i++){ctx.beginPath();ctx.moveTo(0,h*i/6);ctx.lineTo(w,h*i/6);ctx.stroke();}
  for(let hand=0;hand<2;hand++){
   const ox=hand===0?w*.06:w*.51,bob=active?Math.sin(t*1.4+hand)*3*k:0;
   const p=points.map(([x,y],i)=>{let xx=x,yy=y;if(hand===1&&i>8){yy=.5+(i%4)*.07;xx=.57+(i%4)*.04;}return[ox+xx*scale,oy+yy*scale+bob];});
   ctx.strokeStyle=hex(active?hand===0?c.a:c.b:c.muted,.8);ctx.lineWidth=1.3;
   for(const[a,b]of links){ctx.beginPath();ctx.moveTo(...p[a]);ctx.lineTo(...p[b]);ctx.stroke();}
   ctx.fillStyle=active?hand===0?c.a:c.b:c.muted;for(const v of p){ctx.beginPath();ctx.arc(...v,2,0,TAU);ctx.fill();}
   if(hand===1&&active){ctx.strokeStyle=hex(c.b,.35);ctx.beginPath();ctx.arc(p[8][0],p[8][1],9+3*Math.sin(t*3)*k,0,TAU);ctx.stroke();}
   ctx.fillStyle=c.muted;ctx.font='8px Consolas,monospace';ctx.fillText(hand===0?'LLAVE / PALMA':'ACTORA / ÍNDICE',ox+10,h*.83);
  }
 }
 const engines={materia:material,enjambre:swarm,trama:routes,routes,umbral:wave,mimo:face,hand};
 function draw(s,t,k,paused){if(!s.w||!s.h)return;const st=window.KalixStudio.getState();const state=s.canvas.dataset.fixedState||st.state;s.snap=paused||s.first;s.ctx.clearRect(0,0,s.w,s.h);(engines[s.engine]||wave)(s,t,k,state);s.first=false;s.canvas.dataset.frame=String(++frames);s.dirty=false;}
 function tick(now){raf=0;const st=window.KalixStudio.getState();const dt=clock?Math.min((now-clock)/1000,.1):0;clock=now;if(!st.paused&&!document.hidden)time+=dt*st.speed;const enough=force||!last||now-last>=1000/30;
  if(enough){const c=colors();for(const s of scenes){s.c=s.canvas.hasAttribute('data-local-colors')?(force?colors(s.canvas):s.c):c;if(force||s.dirty||(!st.paused&&s.visible))draw(s,time,st.energy,st.paused);}last=now;force=false;}
  if(!st.paused&&!document.hidden&&scenes.some(s=>s.visible))raf=requestAnimationFrame(tick);
 }
 function schedule(reset=false){force=true;if(reset){last=0;clock=0;}if(!raf&&!document.hidden)raf=requestAnimationFrame(tick);}
 function mount(){cancelAnimationFrame(raf);raf=0;observer?.disconnect();intersector?.disconnect();scenes=[];last=0;clock=0;
  observer=new ResizeObserver(entries=>{for(const e of entries){const s=scenes.find(x=>x.canvas===e.target);if(s)resize(s);}schedule();});
  intersector=new IntersectionObserver(entries=>{for(const e of entries){const s=scenes.find(x=>x.canvas===e.target);if(s){s.visible=e.isIntersecting;if(s.visible)s.dirty=true;}}schedule();});
  for(const canvas of app.querySelectorAll('canvas.app-canvas')){
   const ctx=canvas.getContext('2d');if(!ctx)continue;const s={canvas,ctx,engine:canvas.dataset.engine||window.KalixStudio.getState().concept,w:0,h:0,c:colors(),pointer:{x:.5,y:.5,inside:false},visible:true,dirty:true,first:true};
   resize(s);scenes.push(s);observer.observe(canvas);intersector.observe(canvas);
   // Assign properties rather than accumulating listeners when a modal remounts the renderer.
   canvas.onpointermove=e=>{const r=canvas.getBoundingClientRect();s.pointer={x:clamp((e.clientX-r.left)/Math.max(1,r.width),0,1),y:clamp((e.clientY-r.top)/Math.max(1,r.height),0,1),inside:true};if(window.KalixStudio.getState().paused)schedule();};
   canvas.onpointerleave=()=>{s.pointer={x:.5,y:.5,inside:false};if(window.KalixStudio.getState().paused)schedule();};
   if(s.engine==='mimo'){canvas.style.cursor='pointer';canvas.onclick=()=>window.KalixStudio.react();}
  }
  schedule(true);
 }
 document.addEventListener('kalix:render',mount);
 document.addEventListener('kalix:state',()=>schedule());
 document.addEventListener('kalix:palette',()=>schedule());
 document.addEventListener('kalix:pause',()=>{cancelAnimationFrame(raf);raf=0;schedule(true);});
 document.addEventListener('visibilitychange',()=>{if(document.hidden){cancelAnimationFrame(raf);raf=0;}else schedule(true);});
 app.addEventListener('pointermove',e=>{const rect=app.getBoundingClientRect();for(const s of scenes)if(s.engine==='mimo'){s.pointer={x:clamp((e.clientX-rect.left)/Math.max(1,rect.width),0,1),y:clamp((e.clientY-rect.top)/Math.max(1,rect.height),0,1),inside:true};}if(window.KalixStudio.getState().paused)schedule();});
 window.KalixMotion={stats:()=>({canvases:scenes.length,frames,time,paused:window.KalixStudio.getState().paused})};
 mount();
})();
