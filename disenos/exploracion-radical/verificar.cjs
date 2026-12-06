const {chromium}=require(process.env.KALIX_PLAYWRIGHT_MODULE||'playwright');
const {pathToFileURL}=require('node:url');
const path=require('node:path'),fs=require('node:fs'),assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({headless:true,channel:process.env.KALIX_BROWSER_CHANNEL||'msedge',timeout:20000});
 const report={conceptos:5,superficies:14,paletas:15,renderizados:0,errores:[],desbordamientos:[],movimiento:[],recorridos:[],peticionesExternas:[]};
 const output=()=>fs.writeFileSync(path.join(__dirname,'verificacion.json'),JSON.stringify(report,null,2));
 try{
  const page=await browser.newPage({viewport:{width:1500,height:1100},acceptDownloads:true});
  page.on('pageerror',e=>report.errores.push(e.message));
  page.on('request',r=>{if(!r.url().startsWith('file:')&&!r.url().startsWith('data:'))report.peticionesExternas.push(r.url());});
  const url=pathToFileURL(path.join(__dirname,'index.html')).href;
  await page.goto(url);await page.waitForFunction(()=>window.KalixMotion?.stats().frames>0);
  const concepts=['materia','enjambre','trama','umbral','mimo'];
  for(const c of concepts){
   await page.locator(`#concepts [data-concept="${c}"]`).click();
   await page.locator('#surface').selectOption('inicio');
   await page.locator('#state').selectOption('listen');
   await page.locator('#app').scrollIntoViewIfNeeded();
   if(await page.locator('#pause').getAttribute('aria-pressed')==='true')await page.locator('#pause').click();
   await page.waitForTimeout(180);
   const first=await page.locator('#app canvas').first().evaluate(n=>n.toDataURL());
   await page.waitForTimeout(420);
   const moving=await page.locator('#app canvas').first().evaluate(n=>n.toDataURL());
   assert.notEqual(first,moving,c+' must animate');
   await page.locator('#pause').click();await page.waitForTimeout(100);
   const still=await page.locator('#app canvas').first().evaluate(n=>n.toDataURL());
   await page.waitForTimeout(200);
   assert.equal(await page.locator('#app canvas').first().evaluate(n=>n.toDataURL()),still,c+' must pause');
   await page.locator('#state').selectOption('think');await page.waitForTimeout(100);
   assert.notEqual(await page.locator('#app canvas').first().evaluate(n=>n.toDataURL()),still,c+' must react to state');
   report.movimiento.push({concepto:c,anima:true,pausa:true,cambiaPorEstado:true});
   await page.locator('#state').selectOption('idle');
   await page.locator('#app').screenshot({path:path.join(__dirname,`preview-${c}.png`)});
  }
  output();console.log('Cinco motores: movimiento, pausa y cambios de estado verificados.');
  const surfaceIds=await page.locator('#surface option').evaluateAll(n=>n.map(x=>x.value));
  // Motion was checked above. Freeze entry transitions for stable layout measurements.
  await page.emulateMedia({reducedMotion:'reduce'});
  for(const width of [1500,1000,768,390,320]){
   await page.setViewportSize({width,height:1100});
   for(const c of concepts){
    await page.locator(`#concepts [data-concept="${c}"]`).click();
    for(const s of surfaceIds){
     await page.locator('#surface').selectOption(s);
     await page.waitForFunction(id=>location.hash==='#'+id||id==='inicio'&&location.hash==='',s);
     assert(await page.locator('#app').innerText());
     const overflow=await page.evaluate(()=>({pagina:document.documentElement.scrollWidth>innerWidth+1,app:document.querySelector('#app').scrollWidth>document.querySelector('#app').clientWidth+2}));
     if(overflow.pagina||overflow.app)report.desbordamientos.push({width,concepto:c,superficie:s,...overflow});
     report.renderizados++;
    }
   }
  }
  output();console.log(report.renderizados,'renderizados;',report.desbordamientos.length,'desbordamientos.');
  await page.setViewportSize({width:1500,height:1100});
  for(const c of concepts){await page.locator(`#concepts [data-concept="${c}"]`).click();for(let p=0;p<3;p++){await page.locator(`[data-palette="${p}"]`).click();assert.equal(await page.locator(`[data-palette="${p}"]`).getAttribute('aria-pressed'),'true');}}
  report.recorridos.push('15 combinaciones de color');
  await page.locator('#concepts [data-concept="materia"]').click();await page.locator('#surface').selectOption('inicio');
  for(const s of ['idle','listen','think','speak','error','mute']){await page.locator('#state').selectOption(s);assert.equal(await page.locator('#app').getAttribute('data-state'),s);}
  await page.locator('#command').fill('<b>prueba</b> & señal');await page.locator('#command-form button[type=submit]').click();
  await page.waitForFunction(()=>document.querySelector('#response-text')?.textContent.includes('<b>'));
  assert.equal(await page.locator('#response-text > *').count(),0);
  await page.keyboard.press('F3');assert.equal(await page.locator('#app').getAttribute('data-state'),'mute');
  report.recorridos.push('6 estados, respuesta de texto segura, atajo F3');
  await page.locator('#concepts [data-concept="umbral"]').click();
  await page.locator('#launcher-query').fill('estudiante');assert.equal(await page.locator('.command-item').count(),1);
  await page.locator('#launcher-query').press('Enter');
  assert((await page.locator('.inline-feedback').innerText()).includes('estudiante'));
  await page.locator('#launcher-query').fill('');await page.locator('#launcher-query').press('ArrowDown');assert.equal(await page.locator('.command-item[data-selected=true] strong').innerText(),'Modo estudiante');
  report.recorridos.push('Lanzador: búsqueda, selección por flechas y Enter');
  await page.locator('#concepts [data-concept="trama"]').click();
  const handle=page.locator('[data-drag="request"]');const pos=await page.locator('[data-node=request]').boundingBox();await handle.focus();await handle.press('ArrowLeft');const moved=await page.locator('[data-node=request]').boundingBox();assert(moved.x<pos.x);
  const box=await handle.boundingBox();await page.mouse.move(box.x+20,box.y+12);await page.mouse.down();await page.mouse.move(box.x+45,box.y+50,{steps:8});await page.mouse.up();const dragged=await page.locator('[data-node=request]').boundingBox();assert(dragged.y>moved.y);
  report.recorridos.push('Trama: movimiento de nodos con ratón y teclado');
  await page.locator('#surface').selectOption('macros');await page.locator('[data-action="start-record"]').click();await page.locator('[data-action="stop-record"]').click();await page.locator('[data-action="save-macro"]').click();assert(await page.locator('#macro-error').innerText());await page.locator('#macro-name').fill('Rutina de ejemplo');await page.locator('[data-action="save-macro"]').click();assert((await page.locator('.inline-feedback').innerText()).includes('Rutina de ejemplo'));
  report.recorridos.push('Macro: inicio, parada, validación y guardado de ejemplo');
  await page.locator('#surface').selectOption('gestos');for(const s of ['error','empty','paused','active'])await page.locator(`[data-action="gesture:${s}"]`).first().click();await page.locator('[data-action="gesture-click"]').click();assert((await page.locator('#gesture-result').innerText()).includes('reconocido'));
  report.recorridos.push('Gestos: cuatro estados y pellizco con permiso');
  await page.locator('#surface').selectOption('ia');await page.locator('#provider').selectOption('Ollama');assert((await page.locator('#provider-fields').innerText()).includes('Servidor'));await page.locator('[data-action="provider-test"]').click();await page.locator('[data-action="provider-error"]').click();assert((await page.locator('#provider-result').innerText()).includes('No pude'));
  await page.locator('#surface').selectOption('voz');await page.locator('#stt').selectOption('Google · internet');assert(await page.locator('#whisper-options').isHidden());await page.locator('[data-action="calibrate:echo"]').click();assert((await page.locator('#calibration').innerText()).includes('Eco'));
  report.recorridos.push('IA y voz: campos condicionales, error recuperable y calibración');
  await page.locator('#surface').selectOption('servicios');await page.locator('[data-action="google-connect"]').click();await page.locator('[data-action="google-done"]').click();assert((await page.locator('#google-result').innerText()).includes('conectada'));
  await page.locator('[data-action="file:downloads"]').click();await page.locator('[data-action="pick:downloads:Documentos/Kalix"]').click();assert.equal(await page.locator('#path-downloads').innerText(),'Documentos/Kalix');
  report.recorridos.push('Servicios: ruta y cuenta de ejemplo');
  await page.locator('#surface').selectOption('dialogos');for(const s of ['confirm','restart','reset','error','files','color']){await page.locator(`[data-action="dialog:${s}"]`).click();assert(await page.locator('#dialog-stage .dialog-box').isVisible());}
  await page.locator('#surface').selectOption('bandeja');await page.locator('[data-action="phantom"]').click();assert((await page.locator('#phantom-status').innerText()).includes('oculta'));
  report.recorridos.push('6 diálogos y modo fantasma');
  await page.locator('#note').fill('Conservar el movimiento y combinar el HUD.');await page.locator('[data-vote="mezclar"]').click();await page.reload();assert.equal(await page.locator('#note').inputValue(),'Conservar el movimiento y combinar el HUD.');const download=page.waitForEvent('download');await page.locator('#export-button').click();assert.equal((await download).suggestedFilename(),'kalix-cinco-futuros.json');
  report.recorridos.push('Notas por concepto/superficie, voto y exportación');
  const reduced=await browser.newPage({reducedMotion:'reduce',viewport:{width:1100,height:900}});await reduced.goto(url);assert.equal(await reduced.locator('#pause').getAttribute('aria-pressed'),'true');await reduced.close();report.recorridos.push('Respeta prefers-reduced-motion al iniciar');
  const gallery=await browser.newPage({viewport:{width:1400,height:1150}});
  gallery.on('pageerror',e=>report.errores.push(e.message));
  await gallery.goto(pathToFileURL(path.join(__dirname,'animaciones.html')).href);
  await gallery.waitForFunction(()=>window.KalixMotion?.stats().canvases===5&&window.KalixMotion.stats().frames>0);
  await gallery.locator('#state').selectOption('speak');await gallery.waitForTimeout(200);await gallery.locator('#pause').click();await gallery.waitForTimeout(100);
  const galleryFrame=await gallery.locator('canvas').evaluateAll(nodes=>nodes.map(n=>n.toDataURL()));await gallery.waitForTimeout(200);assert.deepEqual(await gallery.locator('canvas').evaluateAll(nodes=>nodes.map(n=>n.toDataURL())),galleryFrame);
  for(const width of [1400,768,390,320]){await gallery.setViewportSize({width,height:1100});assert(await gallery.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));}
  await gallery.setViewportSize({width:1400,height:1150});await gallery.screenshot({path:path.join(__dirname,'preview-animaciones.png'),fullPage:true});await gallery.close();
  report.recorridos.push('Comparación simultánea: 5 motores, paletas propias, pausa y 4 anchos');
  for(const c of concepts){await page.goto(url+'?concept='+c+'#inicio');assert.equal(await page.locator('#app').getAttribute('data-concept'),c);}
  report.recorridos.push('Enlaces directos a los cinco conceptos');
  await page.evaluate(()=>localStorage.clear());await page.goto(url+'#inicio');await page.reload();
  await page.locator('#concepts [data-concept="mimo"]').click();await page.locator('#surface').selectOption('hud');await page.locator('#app').screenshot({path:path.join(__dirname,'preview-hud-mimo.png')});
  await page.locator('#concepts [data-concept="trama"]').click();await page.locator('#surface').selectOption('apariencia');await page.locator('#app').screenshot({path:path.join(__dirname,'preview-ajustes-trama.png')});
  await page.locator('#concepts [data-concept="materia"]').click();await page.locator('#surface').selectOption('inicio');
  await page.setViewportSize({width:390,height:1100});await page.locator('#app').scrollIntoViewIfNeeded();await page.locator('#app').screenshot({path:path.join(__dirname,'preview-movil.png')});
  await page.setViewportSize({width:1600,height:1200});await page.goto(pathToFileURL(path.join(__dirname,'comparativa.html')).href);await page.screenshot({path:path.join(__dirname,'comparativa.png'),fullPage:true});
  report.estado=report.errores.length||report.desbordamientos.length||report.peticionesExternas.length?'fallido':'completo';output();console.log(JSON.stringify(report,null,2));
  assert.deepEqual(report.errores,[]);assert.deepEqual(report.desbordamientos,[]);assert.deepEqual(report.peticionesExternas,[]);
 }catch(e){report.estado='interrumpido';report.fallo=e.message;output();throw e;}finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
