import {cp,mkdir,readdir,copyFile,readFile,writeFile} from 'node:fs/promises';
import {execFileSync} from 'node:child_process';
import {build} from 'esbuild';
import path from 'node:path';
const dest='dist';
await mkdir(dest,{recursive:true});
for(const name of ['index.html','app.js','style.css','worker.js','data','engine'])await cp('site/'+name,path.join(dest,name),{recursive:true,filter:f=>!f.includes('__pycache__')});
await mkdir(dest+'/runtime',{recursive:true});
const files=await readdir('node_modules/pyodide');
for(const name of files.filter(n=>/^(pyodide\.(asm\.(js|mjs|wasm)|js|mjs)|python_stdlib\.zip|pyodide-lock\.json|.*LICENSE.*)$/.test(n)))await copyFile('node_modules/pyodide/'+name,dest+'/runtime/'+name);
await copyFile('site/index.html',dest+'/analysis.html');
await build({entryPoints:['terminal/main.tsx'],bundle:true,outdir:dest+'/terminal',format:'esm',splitting:true,jsx:'automatic',minify:true,chunkNames:'chunks/[name]-[hash]',define:{'process.env.NODE_ENV':'"production"'}});
let release=process.env.VERCEL_GIT_COMMIT_SHA||process.env.GITHUB_SHA||'';
if(!release){try{release=execFileSync('git',['rev-parse','HEAD'],{encoding:'utf-8',stdio:['ignore','pipe','ignore']}).trim()}catch{}}
const html=(await readFile('terminal/index.html','utf8')).replace('__RELEASE__',/^[0-9a-f]{40}$/.test(release)?release:'');
await writeFile(dest+'/index.html',html);
