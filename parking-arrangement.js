/* 駐車区画の一括配置。保存処理・DOMから独立し、入力のレイアウトを変更しない。 */
(function(root,factory){
  const api=factory();
  if(typeof module==="object"&&module.exports)module.exports=api;
  else root.ParkingArrangement=api;
})(typeof globalThis!=="undefined"?globalThis:this,()=>{
  "use strict";
  const center=o=>({x:o.x+o.width/2,y:o.y+o.height/2});
  const angle=o=>(Number(o.rotation)||0)*Math.PI/180;
  const radius=(o,a)=>(Math.abs(Math.cos(a))*o.width+Math.abs(Math.sin(a))*o.height)/2;
  function overlaps(a,b){
    const ac=center(a),bc=center(b),dx=bc.x-ac.x,dy=bc.y-ac.y;
    for(const axis of [angle(a),angle(a)+Math.PI/2,angle(b),angle(b)+Math.PI/2]){
      if(Math.abs(dx*Math.cos(axis)+dy*Math.sin(axis))>=radius(a,axis-angle(a))+radius(b,axis-angle(b))-1e-5)return false;
    }
    return true;
  }
  function fits(o,canvas){
    const p=center(o),rx=radius(o,-angle(o)),ry=radius(o,Math.PI/2-angle(o));
    return p.x-rx>=-1e-5&&p.y-ry>=-1e-5&&p.x+rx<=canvas.width+1e-5&&p.y+ry<=canvas.height+1e-5;
  }
  function plan(layout,referenceUid,targetUids,mode){
    if(!["size","row","column"].includes(mode))return {error:"mode"};
    const spaces=layout.objects.filter(o=>o.objectType==="parkingSpace");
    const ref=spaces.find(o=>o.uid===referenceUid);
    const wanted=new Set(targetUids);
    const targets=spaces.filter(o=>o.uid!==referenceUid&&wanted.has(o.uid));
    if(!ref||!targets.length||targets.length!==wanted.size||!(ref.width>0&&ref.height>0))return {error:"selection"};
    const base=center(ref),a=angle(ref),c=Math.cos(a),s=Math.sin(a);
    const project=(o,axis)=>{const p=center(o),dx=p.x-base.x,dy=p.y-base.y;return axis==="row"?dx*c+dy*s:dy*c-dx*s;};
    const placement=(o,x,y,rotation)=>({...o,x:x-ref.width/2,y:y-ref.height/2,width:ref.width,height:ref.height,rotation});
    let candidates;
    if(mode==="size"){
      candidates=targets.map(o=>{const p=center(o);return placement(o,p.x,p.y,o.rotation);});
    }else{
      // 基準枠を固定し、元の並び順を基準枠のローカル軸で保つ。
      const ordered=[ref,...targets].sort((x,y)=>project(x,mode)-project(y,mode)||String(x.uid).localeCompare(String(y.uid)));
      const anchor=ordered.indexOf(ref);
      const step=mode==="row"?ref.width:ref.height;
      candidates=ordered.flatMap((o,i)=>{
        if(o===ref)return [];
        const d=(i-anchor)*step;
        return [placement(o,base.x+d*(mode==="row"?c:-s),base.y+d*(mode==="row"?s:c),ref.rotation||0)];
      });
    }
    const fixed=spaces.filter(o=>!wanted.has(o.uid));
    for(let i=0;i<candidates.length;i++){
      const o=candidates[i];
      if(!fits(o,layout.canvas))return {error:"outside",uid:o.uid};
      const other=[...fixed,...candidates.slice(0,i)].find(p=>overlaps(o,p));
      if(other)return {error:"overlap",uid:o.uid,other:other.uid};
    }
    return {changes:candidates.map(({uid,x,y,width,height,rotation})=>({uid,x,y,width,height,rotation}))};
  }
  // 既に吸着した辺を離脱距離まで保持し、近い別の辺との切り替えを抑える。
  function chooseSnap(candidates,previous){
    const retained=previous&&candidates.find(c=>c.key===previous&&c.distance<=c.limit*1.5);
    if(retained)return retained;
    return candidates.filter(c=>c.distance<=c.limit).sort((a,b)=>a.score-b.score||a.key.localeCompare(b.key))[0]||null;
  }
  return {plan,overlaps,fits,chooseSnap};
});
