let ready;
async function initialize(){
 const runtime=new URL('./runtime/',self.location.href).href;
 const {loadPyodide}=await import(runtime+'pyodide.mjs');
 const py=await loadPyodide({indexURL:runtime});py.FS.mkdirTree('/work/engine');
 for(const file of ['__init__','market','curves','bonds','strategy','public']){
  const r=await fetch('./engine/'+file+'.py');if(!r.ok)throw Error('금융 엔진을 불러올 수 없습니다');
  py.FS.writeFile('/work/engine/'+file+'.py',await r.text());
 }
 const response=await fetch('./data/markets.json');if(!response.ok)throw Error('스냅숏 조회 실패');
 py.globals.set('snapshot_text',await response.text());py.runPython("import sys; sys.path.insert(0,'/work'); from engine.public import initialize,dispatch; initialize(snapshot_text); del snapshot_text");
 return py.globals.get('dispatch');
}
self.onmessage=async({data})=>{try{const run=await(ready??=initialize());self.postMessage({id:data.id,result:JSON.parse(run(data.action,JSON.stringify(data.inputs)))})}
 catch(e){ready=undefined;self.postMessage({id:data.id,error:(e.message||'계산 오류').split('\n').filter(Boolean).pop().replace(/^\w+Error: /,'')})}};
