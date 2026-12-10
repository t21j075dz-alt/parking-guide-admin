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
   let saved;
   await page.route('https://**/*',r=>{const u=r.request().url();
   if (u.includes('/parking_layouts?on_conflict=')){saved=r.request().postDataJSON();return r.fulfill({json:[]});}
   if(u.includes('/auth/v1/token'))return r.fulfill({json:{access_token:'test-admin',refresh_token:'test-refresh',expires_in:3600}});if(u.includes('/rpc/parking_admin_authorized'))return r.fulfill({json:true});if(u.includes('/rest/v1/parking_layouts?select='))return r.fulfill({json:saved?[saved]:[]});return r.abort();});
   await page.goto('http://127.0.0.1:'+server.address().port);
   assert.equal(await page.locator('#admin-login-screen').isVisible(),true);
   await page.locator('#cloud-email').fill('test@example.test');await page.locator('#cloud-password').fill('dummy');await page.locator('#admin-login-submit').click();await page.locator('#admin-login-screen').waitFor({state:'hidden'});
   await page.locator('[data-admin-mode=camera]').click();assert.equal(await page.locator('#camera-monitor').isVisible(),true);await page.locator('[data-admin-mode=monitor]').click();assert.equal(await page.locator('#live-monitor-panel').isVisible(),true);await page.locator('[data-admin-mode=map]').click();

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
   // カメラごとの選択、対象外、キャンセル、保存・再読込。
   await page.evaluate(()=>{
    getCurrentLayout().objects=Array.from({length:12},(_,i)=>({
      objectType:"parkingSpace",uid:"space_"+(i+1),spaceNumber:String(i+1),spaceGroup:"A",spaceType:"standard",
      status:"available",x:50+i%6*52,y:210+Math.floor(i/6)*130,width:45,height:84,rotation:i>=6?180:0,
      cameraCoverage:i===11?"outside":undefined
    }));render();
   });
   await page.locator('#admin-help').click();
   await page.locator('#help-dialog button').click();
   const openRanges=page.locator('.admin-camera-shortcuts [data-open-ranges]');
   await openRanges.click();
   await page.locator('#range-help').click();
   await page.locator('#help-dialog button').click();
   const rect=n=>page.locator('#range-map [data-uid=space_'+n+']');
   const a=await rect(1).boundingBox(),d=await rect(4).boundingBox();
   await page.mouse.move(a.x+2,a.y+2);
   await page.mouse.down();
   await page.mouse.move(d.x+d.width-2,d.y+d.height-2,{steps:6});
   await page.mouse.up();
   assert.match(await page.innerText('#range-count'),/4区画/);
   await page.click('#range-add');
   for(const n of [7,8,12]) await rect(n).click();
   assert.match(await page.innerText('#range-total'),/6 \/ 12/);
   await page.screenshot({path:'/tmp/range'+width+'.png'});
   await page.click('#range-save');
   await page.waitForSelector('#range-dialog',{state:'hidden',timeout:5000});
   assert.equal(saved.layout_data.cameraRanges.length,2);
   await page.reload();
   await page.waitForSelector('#admin-login-screen',{state:'hidden',timeout:5000});
   await openRanges.click();
   assert.match(await page.innerText('#range-total'),/6 \/ 12/);
   await page.click('#range-enabled');
   assert.match(await page.innerText('#range-total'),/2 \/ 12/);
   await page.click('#range-cancel');
   assert.equal(await page.evaluate(()=>getCurrentLayout().cameraRanges[0].enabled),true);
   await page.click('[data-admin-mode=monitor]');
   await page.screenshot({path:'/tmp/mon'+width+'.png'});
   await page.close();
  }
  assert.deepEqual(errors,[]);
  console.log('PASS: UI refinement desktop and mobile');
 } finally {if(browser)await browser.close();await new Promise(resolve=>server.close(resolve));}
})().catch(e=>{console.error(e);process.exitCode=1;});
