import {loadPyodide} from '/runtime/pyodide.mjs';

let ready;
async function initialize(){
 const py=await loadPyodide({indexURL:'/runtime/',packageBaseUrl:new URL('/runtime/',location.href).href});
 const response=await fetch('/desk.json');
 if(!response.ok)throw Error('계산 모듈을 불러올 수 없습니다.');
 const files=await response.json();
 for(const [name,source] of Object.entries(files)){
  const target='/desk/'+name;
  py.FS.mkdirTree(target.slice(0,target.lastIndexOf('/')));
  py.FS.writeFile(target,source);
 }
 await py.loadPackage('pydantic');
 py.runPython("import sys,json;sys.path.insert(0,'/desk');from dispatch import dispatch");
 return py;
}
function database(){
 return new Promise((resolve,reject)=>{
  const req=indexedDB.open('fixed-income-research',1);
  req.onupgradeneeded=()=>req.result.createObjectStore('workspace');
  req.onsuccess=()=>resolve(req.result);
  req.onerror=()=>reject(req.error);
 });
}
async function access(db,bytes){
 return new Promise((resolve,reject)=>{
  const tx=db.transaction('workspace',bytes?'readwrite':'readonly');
  const store=tx.objectStore('workspace');
  const op=bytes?store.put(bytes,'book-v1'):store.get('book-v1');
  tx.oncomplete=()=>resolve(op.result);
  tx.onabort=()=>reject(tx.error||new Error('브라우저 저장 실패'));
 });
}
async function run(data){
 const py=await(ready??=initialize().catch(e=>{ready=undefined;throw e}));
 if(/^\/(curves|scenarios|strategies|backtests|valuations)(\/|$)/.test(data.path)||data.path.endsWith('/valuations')&&(data.body?.curve_id||data.body?.scenario_id))await py.loadPackage('scipy');
 return navigator.locks.request('fixed-income-desk',async()=>{
  const db=await database(),file='/desk/workspace.sqlite';
  try{
   const bytes=await access(db);
   if(bytes)py.FS.writeFile(file,bytes);else if(py.FS.analyzePath(file).exists)py.FS.unlink(file);
   const raw=py.globals.get('dispatch');
   let result;
   try{result=JSON.parse(raw(JSON.stringify({path:data.path,body:data.body,key:data.key}),data.feed?JSON.stringify(data.feed):'',true));}
   finally{raw.destroy();}
   if(result.catalogChanged||(data.body!==undefined&&!['/analytics/ktb-trades','/strategies/rv','/credit/spreads','/credit/book','/reports/daily'].includes(data.path))||data.body?.settings?.paper?.commit||data.path.startsWith('/curves/'))await access(db,py.FS.readFile(file));
   return result.value;
  }finally{db.close();}
 });
}
self.onmessage=async({data})=>{
 try{self.postMessage({id:data.id,value:await run(data)});}
 catch(e){self.postMessage({id:data.id,error:String(e.message||e).trim().split('\n').at(-1)});}
};
