import {readFeed,checkSources} from './feed';

let worker:Worker|undefined;
let next=0;
const pending=new Map<number,{resolve:(v:any)=>void,reject:(e:Error)=>void}>();
function engine(){
 if(worker)return worker;
 worker=new Worker('/desk-worker.js',{type:'module'});
 worker.onmessage=({data})=>{
  const job=pending.get(data.id);if(!job)return;
  pending.delete(data.id);
  if(data.error)job.reject(new Error(data.error));else job.resolve(data.value);
 };
 worker.onerror=()=>{for(const job of pending.values())job.reject(new Error('Python 엔진을 시작하지 못했습니다. 다시 시도하세요.'));pending.clear();worker?.terminate();worker=undefined;};
 return worker;
}

async function marketInputs(body:any){
 let {feed}=await readFeed(body.release||null);
 if(!body.market_snapshot){
  try{feed=(await checkSources(feed)).feed;}catch{/* use dated official archive */}
 }
 const markets:Record<string,Record<string,number[][]>>={KR:{},US:{}};
 for(const [id,s] of Object.entries(feed.series)){
  if(!(s.source==='ecos'&&id.startsWith('KR_GOV')||s.source==='treasury'&&s.kind==='par_yield')||!s.months)continue;
  for(const [day,,,,,decimal] of s.points){
   (markets[s.market][day]??=[]).push([s.months/12,Number(decimal)]);
  }
 }
 return {version:feed.version,updated:feed.updated,markets};
}
export async function api(path:string,body?:any,key?:string){
 const feed=(path==='/snapshots'||path==='/strategies/rv'||path==='/credit/spreads')?await marketInputs(body):null;
 const id=++next,runner=engine();
 return new Promise<any>((resolve,reject)=>{
  pending.set(id,{resolve,reject});
  runner.postMessage({id,path,body,key,feed});
 });
}
