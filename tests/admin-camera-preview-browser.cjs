// Browser integration with a synthetic local controller, not a physical camera.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("playwright");

(async () => {
  const root = path.resolve(__dirname, "..");
  const executablePath = process.env.CHROMIUM_PATH || undefined;
  const browser = await chromium.launch({headless:true, executablePath, args:["--no-sandbox"]});
  try {
    const page = await browser.newPage();
    const errors = [];
    page.on("pageerror", e => errors.push(e.message));
    const html = fs.readFileSync(path.join(root,"index.html"),"utf8")
      .replace(/<script\b[^>]*>[\s\S]*?<\/script>/gi,"")
      .replace(/<link\b[^>]*>/gi,"");
    const png = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jvX8AAAAASUVORK5CYII=","base64");
    const candidate = {number:1,backend:"dshow",width:640,height:480};
    const profiles = {usb:{registered:true,camera:1,backend:"dshow",cameraId:"home-camera-01",zones:1},
      camo:{registered:false}, home_video:{registered:false},nikko_video:{registered:false}};
    const requests = [];
    let scanned=false, preview=null;
    await page.route("http://127.0.0.1:8765/**",async route => {
      const pathname = new URL(route.request().url()).pathname;
      if (pathname==="/") return route.fulfill({contentType:"text/html",body:html});
      const action=pathname.replace("/api/vision/","");
      requests.push(action);
      const body=route.request().postDataJSON();
      let data;
      if (action==="session") data={token:"local-token"};
      else if(action==="status") data={running:false,profile:"",mode:"",exit:null,log:[],profiles,preview:false};
      else if(action==="cameras/status") data={scanning:false,candidates:scanned?[candidate]:[],
        defaultBackend:"dshow",backends:["dshow","msmf","auto"],preview,error:""};
      else if(action==="cameras/scan"){
        assert.equal(body.backend,"dshow");scanned=true;data={scanning:true,candidates:[]};
      } else if(action==="cameras/preview"){
        assert.deepEqual(body,{profile:"usb",number:1,backend:"dshow"});
        preview={id:"a".repeat(32)};data=preview;
      } else if(action.startsWith("cameras/frame/")){
        if(!preview)return route.fulfill({status:404,json:{error:"waiting"}});
        return route.fulfill({contentType:"image/png",body:png});
      } else if(action==="cameras/stop"){preview=null;data={ok:true};}
      else if(action==="start"){assert.equal(preview,null);data={ok:true};}
      else return route.fulfill({status:404,json:{error:"unexpected"}});
      return route.fulfill({json:data});
    });
    await page.goto("http://127.0.0.1:8765/");
    await page.evaluate(()=>{
      window.state={remoteAccessToken:"test"};
      window.refreshAdminAccess=async()=>"test";
      window.getCurrentLayout=()=>({facilityId:"home-test-001",objects:[{uid:"space_a",objectType:"parkingSpace"}]});
      window.ParkingCameraLabels={name:()=>"A1"};
      document.body.dataset.adminLocked="false";
      document.body.dataset.adminMode="camera";
      document.getElementById("vision-control-panel").open=true;
      document.getElementById("vision-mode").value="live";
    });
    await page.addScriptTag({path:path.join(root,"admin-vision-control.js")});
    await page.waitForFunction(()=>document.getElementById("vision-camera-select").options.length===2 &&
      !document.getElementById("vision-camera-select").disabled);
    assert(requests.includes("cameras/scan"));
    await page.selectOption("#vision-camera-select","1");
    await page.waitForFunction(()=>!document.getElementById("vision-camera-frame").hidden);
    assert.equal(await page.locator("#vision-external").isEnabled(),true);
    await page.locator("#vision-external").check();
    await Promise.all([page.waitForResponse(r=>r.url().endsWith("/api/vision/start")),page.locator("#vision-start").click()]);
    await page.waitForFunction(()=>document.getElementById("vision-camera-frame").hidden);
    assert(requests.indexOf("cameras/stop") < requests.indexOf("start") && requests.includes("start"));
    assert.deepEqual(errors,[]);
    console.log("Camera browser test passed: auto discovery, selection, raw frame, release before start.");
  } finally {await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
