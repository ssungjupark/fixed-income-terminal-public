import {cp,mkdir,readdir,copyFile} from 'node:fs/promises';
import path from 'node:path';
const dest='dist';
await mkdir(dest,{recursive:true});
for(const name of ['index.html','app.js','style.css','worker.js','data','engine'])await cp('site/'+name,path.join(dest,name),{recursive:true,filter:f=>!f.includes('__pycache__')});
await mkdir(dest+'/runtime',{recursive:true});
const files=await readdir('node_modules/pyodide');
for(const name of files.filter(n=>/^(pyodide\.(asm\.(js|mjs|wasm)|js|mjs)|python_stdlib\.zip|pyodide-lock\.json|.*LICENSE.*)$/.test(n)))await copyFile('node_modules/pyodide/'+name,dest+'/runtime/'+name);
