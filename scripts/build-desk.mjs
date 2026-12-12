import {createHash} from 'node:crypto';
import {mkdir,readFile,writeFile,readdir,copyFile} from 'node:fs/promises';
import path from 'node:path';

const modules={};
async function collect(dir) {
 for(const file of await readdir(dir,{withFileTypes:true})){
  const full=path.join(dir,file.name);
  if(file.isDirectory() && file.name!=='__pycache__')await collect(full);
  if(file.isFile() && /\.(py|sql|json)$/.test(file.name))modules[path.relative('desk',full).split(path.sep).join('/')]=await readFile(full,'utf8');
 }
}
await collect('desk');
const feed=JSON.parse(await readFile('site/data/terminal.json','utf8'));
modules['holidays.json']=JSON.stringify(feed.closures.US);
await writeFile('dist/desk.json',JSON.stringify(modules));
await copyFile('terminal/desk-worker.js','dist/desk-worker.js');

const {packages}=JSON.parse(await readFile('node_modules/pyodide/pyodide-lock.json','utf8'));
const {version}=JSON.parse(await readFile('node_modules/pyodide/package.json','utf8'));
const wheels=new Map();
function include(name){
 const pkg=packages[name.replaceAll('_','-')];
 if(wheels.has(pkg.name))return;
 wheels.set(pkg.name,pkg);
 pkg.depends.forEach(include);
}
['scipy','pydantic'].forEach(include);
await mkdir('dist/runtime',{recursive:true});
await Promise.all([...wheels.values()].map(async pkg=>{
 const file='dist/runtime/'+pkg.file_name;
 const matches=data=>createHash('sha256').update(data).digest('hex')===pkg.sha256;
 try{if(matches(await readFile(file)))return;}catch{}
 const url='https://cdn.jsdelivr.net/pyodide/v'+version+'/full/'+pkg.file_name;
 const response=await fetch(url,{signal:AbortSignal.timeout(120000)});
 if(!response.ok)throw Error('Python package '+pkg.name+' '+response.status);
 const bytes=Buffer.from(await response.arrayBuffer());
 if(!matches(bytes))throw Error('Invalid package digest '+pkg.name);
 await writeFile(file,bytes);
}));
