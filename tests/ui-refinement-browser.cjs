// 外部通信は遮断。端末内のテストデータだけを操作する。
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),http=require('node:http');
(async()=>{
 const root=path.resolve(__dirname,'..');
 const server=http.createServer((req,res)=>{try{let file=path.join(root,new URL(req.url,'http://localhost').pathname);if(fs.statSync(file).isDirectory())file=path.join(file,'index.html');res.setHeader('Content-Type',({'.js':'text/javascript','.html':'text/html','.css':'text/css','.json':'application/json'})[path.extname(file)]||'application/octet-stream');res.end(fs.readFileSync(file));}catch{res.writeHead(404).end();}});
 await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
 let browser;
 try {
  browser=await chromium.launch({headless:true,...(process.env.CHROMIUM_PATH?{executablePath:process.env.CHROMIUM_PATH}:{}),args:['--no-sandbox']});
  const errors=[];
  for(const width of [390,1440]) {
   const page=await browser.newPage({viewport:{width,height:844}});
   page.on('pageerror',e=>errors.push(e.message));
   await page.route('https://**/*',r=>{const u=r.request().url();if(u.includes('/auth/v1/token'))return r.fulfill({json:{access_token:'test-admin',refresh_token:'test-refresh',expires_in:3600}});if(u.includes('/rpc/parking_admin_authorized'))return r.fulfill({json:true});if(u.includes('/rest/v1/parking_layouts?select='))return r.fulfill({json:[]});return r.abort();});
   await page.goto('http://127.0.0.1:'+server.address().port);
   assert.equal(await page.locator('#admin-login-screen').isVisible(),true);
   await page.locator('#cloud-email').fill('test@example.test');await page.locator('#cloud-password').fill('dummy');await page.locator('#admin-login-submit').click();await page.locator('#admin-login-screen').waitFor({state:'hidden'});
   await page.locator('[data-admin-mode=camera]').click();assert.equal(await page.locator('#camera-monitor').isVisible(),true);
   assert.deepEqual(await page.locator('#vision-profile option').evaluateAll(opts=>opts.map(o=>o.value)),['usb','camo']);
   assert.equal(await page.locator('#recording-demo-panel').isVisible(),false);
   await page.locator('[data-camera-source=recorded]').click();
   assert.equal(await page.locator('#camera-monitor').isVisible(),false);
   assert.equal(await page.locator('#recording-demo-panel').isVisible(),true);
   assert.deepEqual(await page.locator('#vision-profile option').evaluateAll(opts=>opts.map(o=>o.value)),['home_video','nikko_video']);
   assert.deepEqual(await page.locator('#vision-mode option').evaluateAll(opts=>opts.map(o=>o.value)),['image','video']);
   await page.evaluate(()=>{document.querySelector('#vision-profile').value='nikko_video';document.querySelector('#vision-media').value='sample.mp4';document.querySelector('#vision-publish').checked=true;});
   await page.locator('[data-camera-source=live]').click();assert.equal(await page.locator('#vision-mode').inputValue(),'live');
   assert.equal(await page.locator('#vision-publish').isChecked(),false);
   await page.locator('[data-camera-source=recorded]').click();assert.equal(await page.locator('#vision-profile').inputValue(),'nikko_video');assert.equal(await page.locator('#vision-media').inputValue(),'sample.mp4');
   await page.evaluate(()=>document.dispatchEvent(new CustomEvent('parking:vision-active',{detail:{locked:true,profile:'camo',mode:'live'}})));
   assert.equal(await page.locator('#vision-profile').inputValue(),'camo');assert.equal(await page.locator('[data-camera-source=recorded]').isDisabled(),true);
   await page.evaluate(()=>document.dispatchEvent(new CustomEvent('parking:vision-active',{detail:{locked:false}})));
   await page.locator('[data-admin-mode=monitor]').click();assert.equal(await page.locator('#live-monitor-panel').isVisible(),true);
   await page.locator('[data-camera-source=recorded]').click();assert.equal(await page.locator('#live-monitor-panel').isVisible(),false);assert.equal(await page.locator('#recording-demo-panel').isVisible(),true);
   await page.locator('[data-admin-mode=map]').click();

   await page.locator('#admin-tools-toggle').click();
   await page.locator('#admin-tool-search').fill('駐車区画');
   assert.equal(await page.locator('#admin-tool-search').isVisible(),true);
   await page.locator('#admin-tool-search').fill('存在しない機能XYZ');
   assert.equal(await page.locator('.tool-search [role=status]').isVisible(),true);
   await page.locator('#admin-tool-search').press('Escape');
   assert.equal(await page.locator('#admin-tool-search').inputValue(),'');
   assert.equal(await page.locator('#admin-tool-search').isVisible(),true);
   await page.locator('#admin-tools-panel-close').click();
   assert.equal(await page.locator('#admin-tools-panel').isVisible(),false);
   await page.locator('#admin-quick-space-add').click();
   assert.equal(await page.locator('.map-object[data-object-type="parkingSpace"]').count(),1);
   await page.locator('#undo-button').click();
   assert.equal(await page.locator('.map-object[data-object-type="parkingSpace"]').count(),0);
   await page.screenshot({path:'/tmp/admin-refinement-'+width+'.png'});
   await page.locator('[data-action=alignment]').click();
   assert.equal(await page.locator('#camera-map-alignment-dialog').isVisible(),true);
   assert.equal(await page.locator('.alignment-step-number').first().isVisible(),false);
   await page.locator('#alignment-close').click();

   assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+2),'horizontal overflow');
   await page.close();
  }
  assert.deepEqual(errors,[]);
  console.log('PASS: UI refinement desktop and mobile');
 } finally {if(browser)await browser.close();await new Promise(resolve=>server.close(resolve));}
})().catch(e=>{console.error(e);process.exitCode=1;});
