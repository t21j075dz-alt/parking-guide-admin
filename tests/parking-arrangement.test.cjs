const test=require("node:test"),assert=require("node:assert/strict");
const {plan,overlaps,chooseSnap}=require("../parking-arrangement.js");
const space=(uid,x,y,w=20,h=40,rotation=0)=>({uid,x,y,width:w,height:h,rotation,objectType:"parkingSpace",spaceNumber:uid,status:"occupied"});
const layout=(objects)=>({canvas:{width:500,height:500},objects});
test("row retains reference, shares exact boundaries and preserves stored identity",()=>{
  const map=layout([space("ref",100,100),space("left",51,95,17,35),space("right",170,92,23,39)]);
  const before=JSON.stringify(map);
  const result=plan(map,"ref",["left","right"],"row");
  assert.equal(JSON.stringify(map),before);
  assert.deepEqual(result.changes,[{uid:"left",x:80,y:100,width:20,height:40,rotation:0},{uid:"right",x:120,y:100,width:20,height:40,rotation:0}]);
  assert.equal(overlaps({...map.objects[1],...result.changes[0]},map.objects[0]),false);
});
test("rotated row and column share edges on reference axes",()=>{
  const ref=space("ref",200,200,20,40,90),right=space("r",200,260),map=layout([ref,right]);
  let result=plan(map,"ref",["r"],"row");
  assert.equal(result.changes[0].rotation,90);
  assert.ok(Math.abs(result.changes[0].y-220)<1e-8);
  result=plan(layout([ref,space("c",130,200)]),"ref",["c"],"column");
  assert.ok(Math.abs(result.changes[0].x-160)<1e-8);
});
test("resizing only preserves center and angle",()=>{
  const ref=space("ref",20,20),target=space("t",200,100,10,20,15);
  assert.deepEqual(plan(layout([ref,target]),"ref",["t"],"size").changes[0],{uid:"t",x:195,y:90,width:20,height:40,rotation:15});
});
test("collision and out-of-bounds reject entire transaction",()=>{
  assert.equal(plan(layout([space("ref",100,100),space("target",200,100),space("fixed",120,100)]),"ref",["target"],"row").error,"overlap");
  assert.equal(plan(layout([space("ref",5,100),space("target",0,30)]),"ref",["target"],"row").error,"outside");
});
test("snap retains stable target until release threshold",()=>{
  const candidate=(key,distance,score)=>({key,distance,limit:8,score});
  assert.equal(chooseSnap([candidate("a",9,9),candidate("b",1,1)],"a").key,"a");
  assert.equal(chooseSnap([candidate("a",13,13),candidate("b",1,1)],"a").key,"b");
  assert.equal(chooseSnap([candidate("a",9,9)],null),null);
});
