// Deterministic controller UI test without a real Google account or browser.
const assert=require("node:assert/strict");
const fs=require("node:fs");
const vm=require("node:vm");
const path=require("node:path");
const root=path.join(__dirname,"..");
const html=fs.readFileSync(path.join(root,"index.html"),"utf8");
const source=fs.readFileSync(path.join(root,"admin-vision-control.js"),"utf8");
const ids=[...html.matchAll(/\bid="([^"]+)"/g)].map(m=>m[1]);
class Element {
  constructor(id){
    this.id=id;this.value="";this.hidden=false;this.disabled=false;
    this.checked=false;this.textContent="";this.options=[];this.events={};this.style={};
  }
  addEventListener(name,fn){(this.events[name]??=[]).push(fn)}
  async emit(name){await Promise.all((this.events[name]||[]).map(fn=>fn({target:this})));}
  replaceChildren(...children){this.options=children;this.value=children[0]?.value||"";}
  add(option){this.options.push(option);}
  append(...children){this.options.push(...children);}
  hasAttribute(name){return this[name]!==undefined&&this[name]!=="";}
  removeAttribute(name){delete this[name];}
  pause(){}
  load(){}
  closest(){return new Element("parent")}
  dispatchEvent(e){return this.emit(e.type)}
}
(async()=>{
  const elements=Object.fromEntries(ids.map(id=>[id,new Element(id)]));
  const get=id=>elements[id]||null;
  get("vision-profile").value="home_video";
  get("vision-mode").value="video";
  get("drive-upload-target").value="home_video";
  get("drive-recordings-panel").open=true;
  get("vision-camera-backend").options=["dshow","msmf","auto"].map(value=>({value}));
  const body={dataset:{adminLocked:"false",adminMode:"experiment"}};
  const requests=[],observers=[];
  let failSecond=true, failStatus=false, failList=false;
  const row={id:"a-record",facility_id:"home-test-001",camera_id:"home-video-camera-01",
    file_name:"研究動画.mp4",file_size:100,view_url:"https://drive.google.com/file/d/abc/view"};
  const folder={id:"folder1",name:"Parking Research - 録画データ",url:"https://drive.google.com/drive/folders/folder1",shared:false};
  const ticket="p".repeat(43);
  const responses={
    session:{token:"local"},status:{running:false,mode:"",profile:"",exit:null,log:[],
      profiles:{home_video:{registered:false},usb:{registered:false},camo:{registered:false},nikko_video:{registered:false}}},
    "cameras/status":{scanning:false,backends:["dshow","msmf","auto"],defaultBackend:"dshow",error:""},
    "drive/status":{connected:true,email:"test@example.invalid",folder,quota:{}},
    "drive/list":{rows:[row]},"drive/playback":{id:ticket,url:"/api/vision/drive/media/"+ticket},
    "drive/playback-close":{ok:true},
    "drive/pick":{paths:["C:\\video\\first.mp4","C:\\video\\second.mp4"]}
  };
  const context={
    document:{getElementById:get,createElement:tag=>new Element(tag),body,hidden:false,addEventListener(){}},
    location:{origin:"http://127.0.0.1:8765"},window:{},
    state:{remoteAccessToken:"test"},refreshAdminAccess:async()=>"test",
    getCurrentLayout:()=>({facilityId:"home-test-001",objects:[]}),
    fetch:async(url,opts)=>{
      const action=url.replace("/api/vision/","");
      requests.push([action,opts.body?JSON.parse(opts.body):null]);
      if(action==="drive/status"&&failStatus)return {ok:false,json:async()=>({error:"HTTP 403 / accessNotConfigured"})};
      if(action==="drive/list"&&failList)return {ok:false,json:async()=>({error:"Supabase list failed"})};
      if(action==="drive/upload"){
        const payload=JSON.parse(opts.body);
        if(failSecond&&payload.path.endsWith("second.mp4"))return {ok:false,json:async()=>({error:"mock transfer failure"})};
        const uploaded={...payload,id:"uploaded-"+payload.path,file_name:payload.path.split(/[\\/]/).pop(),file_size:100};
        responses["drive/list"].rows.push(uploaded);
        return {ok:true,json:async()=>({row:uploaded})};
      }
      if(!(action in responses))throw Error("Unexpected "+action);
      return {ok:true,json:async()=>responses[action]};
    },
    Option:class {constructor(text,value){this.text=text;this.value=value;}},
    MutationObserver:class {constructor(fn){this.fn=fn;}observe(node){if(node===body)observers.push(this.fn);}},
    confirm:()=>true,
    AbortSignal,URL,Date,console,setTimeout:()=>0,setInterval:()=>0,clearInterval(){},
    Event:class{constructor(type){this.type=type}}
  };
  vm.createContext(context);vm.runInContext(source,context);
  await new Promise(resolve=>setImmediate(resolve));
  await get("drive-recordings-panel").emit("toggle");
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(get("drive-folder-link").href,folder.url);
  assert.equal(get("drive-folder-box").hidden,false);
  assert.equal(get("drive-list").options.length,2);
  get("drive-list").value=row.id;
  await get("drive-list").emit("change");
  assert.equal(get("drive-view-link").href,row.view_url);
  assert.equal(get("drive-play").disabled,false);
  await get("drive-play").emit("click");
  assert.equal(get("drive-player-box").hidden,false);
  assert.equal(get("drive-player").src,responses["drive/playback"].url);
  assert.deepEqual(requests.find(r=>r[0]==="drive/playback")[1],{facility_id:row.facility_id,camera_id:row.camera_id,id:row.id});
  await get("drive-player-close").emit("click");
  assert.equal(get("drive-player-box").hidden,true);
  assert(requests.some(r=>r[0]==="drive/playback-close"));
  // Opening upload mode with a different map/profile must not change the analysis input.
  get("vision-media").value="preserved.mp4";
  get("drive-upload-target").value="nikko_video";
  body.dataset.adminMode="upload";
  observers.forEach(fn=>fn());
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(get("vision-profile").value,"home_video");
  assert.equal(get("vision-media").value,"preserved.mp4");
  assert.equal(get("drive-upload").disabled,true);
  await get("drive-pick").emit("click");
  assert.deepEqual(requests.find(r=>r[0]==="drive/pick")[1],{multiple:true});
  assert.equal(get("drive-queue-count").textContent,"選択した動画：2本");
  assert.equal(get("drive-queue-list").options[0].textContent,"first.mp4");
  assert.equal(get("drive-upload").disabled,false);
  failStatus=true;
  await get("drive-refresh").emit("click");
  assert.equal(get("drive-connection-error").hidden,false);
  assert.match(get("drive-upload-blocked").textContent,/accessNotConfigured/);
  assert.equal(get("drive-upload").disabled,true);
  assert.equal(get("drive-queue-count").textContent,"選択した動画：2本");
  await get("drive-pick").emit("click");
  assert.match(get("drive-connection-error").textContent,/accessNotConfigured/);
  failStatus=false;failList=true;
  await get("drive-refresh").emit("click");
  assert.equal(get("drive-upload").disabled,true);
  assert.match(get("drive-upload-blocked").textContent,/Supabase list failed/);
  failList=false;
  await get("drive-refresh").emit("click");
  assert.equal(get("drive-connection-error").hidden,true);
  assert.equal(get("drive-upload").disabled,false);
  await get("drive-upload").emit("click");
  let uploads=requests.filter(r=>r[0]==="drive/upload");
  assert.equal(uploads.length,2);
  assert.equal(uploads[0][1].facility_id,"nikko-test-001");
  assert.equal(uploads[0][1].camera_id,"nikko-recording-01");
  assert.equal(get("drive-queue-count").textContent,"選択した動画：1本");
  assert.match(get("drive-message").textContent,/1\/2本を登録/);
  assert.equal(get("drive-queue-list").options[0].textContent,"second.mp4");
  failSecond=false;
  await get("drive-upload").emit("click");
  uploads=requests.filter(r=>r[0]==="drive/upload");
  assert.equal(uploads.length,3);
  assert.equal(get("drive-queue-count").textContent,"選択した動画：0本");
  assert.equal(get("drive-upload").disabled,true);
  assert.equal(get("drive-upload-history-count").textContent,"2本");
  assert.equal(get("vision-media").value,"preserved.mp4");
  assert.equal(get("vision-profile").value,"home_video");
  assert.match(html,/data-admin-mode="upload"[^>]*>動画アップロード/);
  assert.equal(new Set(ids).size,ids.length);
  console.log("Drive UI: folder, playback, independent upload target, batch upload, failure/retry and history passed.");
})().catch(error=>{console.error(error);process.exitCode=1;});
