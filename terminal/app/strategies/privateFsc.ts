export type PersonalPrint=Record<string,string>;
export const pairUrl='http://127.0.0.1:8000/api/v1/vercel/link';

export async function connected(){
 try{
  const r=await fetch('/api/fsc',{cache:'no-store',credentials:'same-origin',signal:AbortSignal.timeout(9000)});
  return r.ok&&(await r.json()).connected===true;
 }catch{return false}
}

async function request(payload:object,signal?:AbortSignal){
 const r=await fetch('/api/fsc',{method:'POST',headers:{'content-type':'application/json'},
  cache:'no-store',credentials:'same-origin',redirect:'error',body:JSON.stringify(payload),signal:signal||AbortSignal.timeout(38000)});
 if(r.status===401||r.status===403)throw new Error('개인 연결이 만료됐습니다. 이 PC에서 다시 연결하세요.');
 if(!r.ok)throw new Error(r.status===400?'조회 기간과 종목을 확인하세요.':'금융위 시세를 확인할 수 없습니다. 잠시 후 다시 조회하세요.');
 return r.json();
}
export async function disconnect(){
 await request({action:'disconnect'});
 location.reload();
}
export async function ownerQuotes(bond:string,market:string,start:string,end:string,signal?:AbortSignal,emptyOk=false){
 const result=await request({bond,market,start,end},signal);
 const rows:PersonalPrint[]=result.rows;
 if(!Array.isArray(rows)||(!emptyOk&&!rows.length))throw new Error('조회된 시세가 없습니다. 기간 또는 시장을 변경하세요.');
 return {rows,time:new Date(result.checked).toLocaleString('ko-KR',{timeZone:'Asia/Seoul'})};
}
