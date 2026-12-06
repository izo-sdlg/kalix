const {chromium}=require(process.env.KALIX_PLAYWRIGHT_MODULE||'playwright');
const {pathToFileURL}=require('node:url');
const path=require('node:path'),fs=require('node:fs'),assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({headless:true,channel:process.env.KALIX_BROWSER_CHANNEL||'msedge',timeout:20000});
 const report={vistas:5,experienciasNuevas:4,paletas:2,renderizados:0,errores:[],desbordamientos:[],recorridos:[],externas:[]};
 const output=()=>fs.writeFileSync(path.join(__dirname,'verificacion.json'),JSON.stringify(report,null,2));
 try{
  const page=await browser.newPage({viewport:{width:1500,height:1150},acceptDownloads:true});
  page.on('pageerror',e=>report.errores.push(e.message));page.on('request',r=>{if(!r.url().startsWith('file:')&&!r.url().startsWith('data:'))report.externas.push(r.url());});
  const url=pathToFileURL(path.join(__dirname,'index.html')).href;
  await page.goto(url);await page.waitForFunction(()=>window.KalixMotion?.stats().frames>0);
  const nav=async(id)=>{await page.locator(`#experiments [data-view="${id}"]`).click();await page.waitForFunction(id=>document.querySelector('#app').dataset.view===id,id);};
  const action=async(id)=>page.locator(`[data-action="${id}"]`).first().click();
  for(const view of ['mezcla','borde','encargos','memoria','taller']){
   await nav(view);await page.locator('#app').scrollIntoViewIfNeeded();
   if(await page.locator('#pause').getAttribute('aria-pressed')==='true')await page.locator('#pause').click();
   await page.waitForTimeout(180);const first=await page.locator('#app canvas').first().evaluate(n=>n.toDataURL());await page.waitForTimeout(250);assert.notEqual(await page.locator('#app canvas').first().evaluate(n=>n.toDataURL()),first,'motion '+view);
   await page.locator('#pause').click();await page.waitForTimeout(120);const still=await page.locator('#app canvas').first().evaluate(n=>n.toDataURL());await page.waitForTimeout(180);assert.equal(await page.locator('#app canvas').first().evaluate(n=>n.toDataURL()),still,'pause '+view);
   await page.locator('#app').screenshot({path:path.join(__dirname,`preview-${view}-nacar.png`)});
  }
  report.recorridos.push('Cinco composiciones con movimiento verificable y pausa');
  await page.emulateMedia({reducedMotion:'reduce'});
  for(const width of [1500,1100,768,390,320]){
   await page.setViewportSize({width,height:1150});
   for(const theme of ['nacar','glaciar']){
    await page.locator(`.theme-choices [data-theme="${theme}"]`).click();
    for(const view of ['mezcla','borde','encargos','memoria','taller']){
     await nav(view);const overflow=await page.evaluate(()=>({pagina:document.documentElement.scrollWidth>innerWidth+1,app:document.querySelector('#app').scrollWidth>document.querySelector('#app').clientWidth+2}));
     if(overflow.pagina||overflow.app)report.desbordamientos.push({width,theme,view,...overflow});report.renderizados++;
    }
   }
  }
  output();console.log('Composición:',report.renderizados,'vistas;',report.desbordamientos.length,'desbordamientos.');
  await page.setViewportSize({width:1500,height:1150});await page.locator('.theme-choices [data-theme="glaciar"]').click();
  for(const view of ['mezcla','borde','encargos','memoria','taller']){await nav(view);await page.locator('#app').screenshot({path:path.join(__dirname,`preview-${view}-glaciar.png`)});}
  await nav('borde');await action('context-doc:1');await action('select-passage:1');await action('context-action:questions');assert.equal(await page.locator('.lens-result li').count(),3);await action('pin');assert(await page.locator('.context-pinned').isVisible());await action('unpin');assert(await page.locator('.context-lens').isVisible());await action('pin');await action('context-mission');await page.waitForFunction(()=>document.querySelector('#app').dataset.view==='encargos');assert((await page.locator('.mission-brief').innerText()).includes('selección de fuentes'));
  report.recorridos.push('Contexto: selección, preguntas, colocación, deshacer y transferencia de materiales a un encargo');
  await action('edit-plan');await page.locator('#plan-0').fill('');await action('save-plan');assert(await page.locator('#plan-error').innerText());await page.locator('#plan-0').fill('Leer las ideas elegidas');await action('save-plan');assert((await page.locator('.plan-step').first().innerText()).includes('Leer las ideas elegidas'));
  await action('mission-start');await page.waitForFunction(()=>document.querySelectorAll('.plan-step.done').length===1);await action('mission-pause');const completed=await page.locator('.plan-step.done').count();await page.waitForTimeout(1300);assert.equal(await page.locator('.plan-step.done').count(),completed);await action('mission-resume');await action('mission-error');assert.equal(await page.locator('#app').getAttribute('data-state'),'error');await action('mission-resume');await page.waitForSelector('.delivery-stamp');await action('mission-review');assert.equal(await page.locator('.plan-step.done').count(),3);const delivery=page.waitForEvent('download');await action('download-deliverable');assert.equal((await delivery).suggestedFilename(),'guion-ecologia-demo.md');
  await page.locator('#app').screenshot({path:path.join(__dirname,'preview-entrega-glaciar.png')});
  report.recorridos.push('Encargo: edición validada, ejecución, pausa estable, bloqueo, recuperación, revisión y descarga');
  await nav('memoria');await page.locator('#memory-query').fill('mapa');await page.locator('#memory-form button[type=submit]').click();assert((await page.locator('.memory-folio').innerText()).includes('Dos caminos'));await action('source:0');assert(await page.locator('.modal-layer').isVisible());await page.keyboard.press('Escape');assert.equal(await page.locator('.modal-layer').count(),0);await action('memory-exclude');assert(await page.locator('[data-action="memory-resume"]').isDisabled());await action('memory-exclude');await action('memory-resume');assert(await page.locator('.resume-tray').isVisible());await action('memory-mission');await page.waitForFunction(()=>document.querySelector('#app').dataset.view==='encargos');assert((await page.locator('.mission-brief').innerText()).includes('10:10'));
  report.recorridos.push('Memoria: búsqueda, procedencia, exclusión reversible y reanudación con contexto');
  await nav('taller');await action('teach-step:open');assert((await page.locator('.ui-banner').innerText()).includes('Primero activa'));await action('teach-start');await action('teach-step:summarize');assert((await page.locator('.ui-banner').innerText()).includes('Abre primero'));await action('teach-step:open');await action('teach-step:summarize');await action('teach-step:save');assert.equal(await page.locator('.recipe-step:not(.pending)').count(),3);
  await action('step-up:2');await action('trial-start');assert((await page.locator('.ui-banner').innerText()).includes('El orden no funciona'));await action('step-down:1');await action('trial-start');await action('trial-pause');const highlighted=await page.locator('.recipe-step.active').count();await page.waitForTimeout(1100);assert.equal(await page.locator('.recipe-step.active').count(),highlighted);await action('trial-resume');await page.waitForFunction(()=>document.querySelector('[data-action="routine-save"]')&&!document.querySelector('[data-action="routine-save"]').disabled);
  await page.locator('#routine-name').fill('');await action('routine-save');assert((await page.locator('.ui-banner').innerText()).includes('Pon un nombre'));await page.locator('#routine-name').fill('Mi clase <lista>');await page.locator('#routine-trigger').selectOption('gesto');await action('routine-save');assert((await page.locator('.recipe-saved').innerText()).includes('Mi clase <lista>'));assert.equal(await page.locator('.recipe-saved lista').count(),0);await page.locator('#routine-name').fill('Prepara mi clase');await action('routine-save');
  await page.locator('#app').screenshot({path:path.join(__dirname,'preview-rutina-glaciar.png')});
  report.recorridos.push('Rutina: prerrequisitos, demostración, orden inválido, corrección, ensayo, pausa, nombre obligatorio y guardado seguro');
  await nav('mezcla');assert.equal(await page.locator('.hybrid-scene canvas').first().getAttribute('data-engine'),'enjambre');assert.equal(await page.locator('.pet-control canvas').getAttribute('data-engine'),'mimo');await page.locator('#pet-toggle').uncheck();assert.equal(await page.locator('.pet-dock').count(),0);await page.locator('#pet-toggle').check();await action('pet');assert(await page.locator('.pet-bubble.open').isVisible());
  report.recorridos.push('Mezcla elegida: composición Materia, presencia Enjambre, mascota independiente y dos paletas');
  await page.locator('#notes').fill('Me interesa la continuidad del trabajo.');await page.locator('[data-vote="combinar"]').click();await page.reload();assert.equal(await page.locator('#notes').inputValue(),'Me interesa la continuidad del trabajo.');const notesDownload=page.waitForEvent('download');await page.locator('#export').click();assert.equal((await notesDownload).suggestedFilename(),'kalix-decisiones-producto.json');report.recorridos.push('Notas por experiencia, voto y exportación');
  const reduced=await browser.newPage({reducedMotion:'reduce'});await reduced.goto(url);assert.equal(await reduced.locator('#pause').getAttribute('aria-pressed'),'true');await reduced.close();report.recorridos.push('Respeta movimiento reducido');
  await page.evaluate(()=>localStorage.clear());await page.goto(url+'#borde');await page.reload();await page.setViewportSize({width:390,height:1100});await page.locator('#app').screenshot({path:path.join(__dirname,'preview-movil.png')});
  await page.setViewportSize({width:1600,height:1200});await page.goto(pathToFileURL(path.join(__dirname,'comparativa.html')).href);await page.screenshot({path:path.join(__dirname,'comparativa.png'),fullPage:true});
  report.estado=report.errores.length||report.desbordamientos.length||report.externas.length?'fallido':'completo';output();console.log(JSON.stringify(report,null,2));assert.deepEqual(report.errores,[]);assert.deepEqual(report.desbordamientos,[]);assert.deepEqual(report.externas,[]);
 }catch(e){report.estado='interrumpido';report.fallo=e.message;output();throw e;}finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
