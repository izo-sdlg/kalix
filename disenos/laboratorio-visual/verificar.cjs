// Optional UI verification: KALIX_PLAYWRIGHT_MODULE may point to a Playwright install.
const { chromium } = require(process.env.KALIX_PLAYWRIGHT_MODULE || 'playwright');
const { pathToFileURL } = require('node:url');
const path = require('node:path');
const fs = require('node:fs');
const assert = require('node:assert/strict');

(async () => {
  const browser = await chromium.launch({ headless:true, channel:process.env.KALIX_BROWSER_CHANNEL || 'msedge', timeout:20000 });
  try {
    const page = await browser.newPage({ viewport:{width:1440,height:1100} });
    const errors=[];
    page.on('pageerror',e=>errors.push(e.message));
    const url=pathToFileURL(path.join(__dirname,'index.html')).href;
    await page.goto(url);
    const surfaces=await page.locator('#nav a').evaluateAll(nodes=>nodes.map(n=>n.dataset.view));
    const report={surfaces:surfaces.length,concepts:3,renders:0,checks:[],overflows:[],errors};
    for (const width of [1440,768,390,320]) {
      await page.setViewportSize({width,height:1100});
      for (const concept of ['orbita','lino','terminal']) {
        await page.locator(`[data-concept="${concept}"]`).first().click();
        for (const surface of surfaces) {
          await page.locator(`#nav [data-view="${surface}"]`).click();
          await page.waitForFunction(id=>location.hash==='#'+id && document.querySelector('#surface-title').textContent.length>0,surface);
          assert(await page.locator('#product').innerText());
          const overflow=await page.evaluate(()=>({body:document.documentElement.scrollWidth>innerWidth+1,product:document.querySelector('#product').scrollWidth>document.querySelector('#product').clientWidth+2}));
          if(overflow.body||overflow.product)report.overflows.push({width,concept,surface,...overflow});
          report.renders++;
        }
      }
    }
    fs.writeFileSync(path.join(__dirname,'verificacion.json'),JSON.stringify({...report,status:'recorridos-pendientes'},null,2));
    console.log('Barrido de diseños completado:',report.renders,'vistas;',report.overflows.length,'desbordamientos.');
    await page.setViewportSize({width:1440,height:1100});
    await page.locator('#nav [data-view="conversacion"]').click();
    for(const state of ['reposo','hablando','trabajando','silenciado','error','escuchando']) {
      await page.locator('#scenario').selectOption(state);
      assert.equal(await page.locator('#product').getAttribute('data-state'),state);
    }
    await page.locator('#command').fill('<hola> & prueba');
    await page.locator('#command-form button[type=submit]').click();
    assert.equal(await page.locator('#user-message').innerText(),'<hola> & prueba');
    assert.equal(await page.locator('#user-message > *').count(),0);
    await page.keyboard.press('F3');assert.equal(await page.locator('#product').getAttribute('data-state'),'silenciado');
    await page.keyboard.press('F3');
    report.checks.push('6 estados; orden por texto con escape de HTML; F3');
    await page.locator('#nav [data-view="macros"]').click();
    await page.locator('[data-act="start-record"]').click();
    await page.locator('[data-act="stop-record"]').click();
    await page.locator('[data-act="save-macro"]').click();
    assert(await page.locator('#macro-error').innerText());
    await page.locator('#macro-name').fill('Mi rutina de prueba');
    await page.locator('[data-act="save-macro"]').click();
    assert((await page.locator('.p-notice').innerText()).includes('Mi rutina de prueba'));
    report.checks.push('Macro: inicio, parada, nombre requerido, guardado simulado');
    await page.locator('#nav [data-view="gestos"]').click();
    for(const state of ['error','sinmano','pausa','activa']) await page.locator(`[data-act="gesture:${state}"]`).first().click();
    await page.locator('[data-act="gesture-click"]').click();
    assert((await page.locator('#gesture-last').innerText()).includes('Clic'));
    report.checks.push('4 estados de cámara y permiso; pellizco simulado');
    await page.locator('#nav [data-view="ia"]').click();
    await page.locator('#provider').selectOption('Ollama');
    assert((await page.locator('#provider-fields').innerText()).includes('Servidor'));
    await page.locator('[data-act="test-provider"]').click();
    assert((await page.locator('#provider-result').innerText()).includes('correcta'));
    await page.locator('[data-act="provider-error"]').click();
    assert((await page.locator('#provider-result').innerText()).includes('No pude'));
    report.checks.push('Proveedor local; éxito y fallo de conexión');
    await page.locator('#nav [data-view="voz"]').click();
    await page.locator('#stt-engine').selectOption('Google · por internet');
    assert(await page.locator('#whisper-fields').isHidden());
    await page.locator('#stt-engine').selectOption('Whisper · en este equipo');
    assert(await page.locator('#whisper-fields').isVisible());
    await page.locator('[data-act="calibrate:eco"]').click();
    assert((await page.locator('#calibration-result').innerText()).includes('eco'));
    report.checks.push('Campos condicionales STT y calibración de eco');
    await page.locator('#nav [data-view="servicios"]').click();
    await page.locator('[data-act="connect-google"]').click();
    await page.locator('[data-act="google-success"]').click();
    assert((await page.locator('#google-state').innerText()).includes('conectada'));
    await page.locator('[data-act="file:descargas"]').click();
    await page.locator('[data-act="pick:descargas:Documentos/Kalix"]').click();
    assert.equal(await page.locator('#path-descargas').innerText(),'Documentos/Kalix');
    report.checks.push('Conexión Google y selección de ruta simuladas');
    await page.locator('#nav [data-view="dialogos"]').click();
    for(const kind of ['confirmar','reiniciar','restablecer','error','archivo','color']) {
      await page.locator(`[data-act="dialog:${kind}"]`).click();
      assert(await page.locator('#dialog-preview .p-dialog').isVisible());
    }
    report.checks.push('6 familias de diálogos');
    await page.locator('#nav [data-view="bandeja"]').click();
    await page.locator('[data-act="phantom"]').first().click();
    assert((await page.locator('#phantom-state').innerText()).includes('activo'));
    report.checks.push('Modo fantasma');
    await page.locator('#notes').fill('Conservar la claridad.');
    await page.locator('[data-vote="me-gusta"]').click();
    await page.reload();
    assert.equal(await page.locator('#notes').inputValue(),'Conservar la claridad.');
    const download=page.waitForEvent('download');await page.locator('#exportar').click();
    assert.equal((await download).suggestedFilename(),'kalix-notas-diseno.json');
    report.checks.push('Persistencia de notas por diseño/pantalla y exportación JSON');
    // Restore a clean initial demo in screenshots, without the automated test notes.
    await page.evaluate(()=>localStorage.clear());
    await page.goto(url+'#conversacion');
    await page.reload();
    for(const concept of ['orbita','lino','terminal']) {
      await page.locator(`[data-concept="${concept}"]`).first().click();
      await page.screenshot({path:path.join(__dirname,`preview-${concept}.png`),fullPage:true});
    }
    await page.locator('[data-concept="orbita"]').first().click();
    await page.locator('#nav [data-view="gestos"]').click();
    await page.screenshot({path:path.join(__dirname,'preview-gestos.png'),fullPage:true});
    await page.setViewportSize({width:390,height:1000});
    await page.locator('#nav [data-view="conversacion"]').click();
    await page.screenshot({path:path.join(__dirname,'preview-movil.png'),fullPage:true});
    report.status=errors.length||report.overflows.length?'fallido':'completo';
    fs.writeFileSync(path.join(__dirname,'verificacion.json'),JSON.stringify(report,null,2));
    console.log(JSON.stringify(report,null,2));
    assert.deepEqual(errors,[],'Runtime errors');assert.deepEqual(report.overflows,[],'Overflow');
  } finally { await browser.close(); }
})().catch(e=>{console.error(e);process.exitCode=1;});
