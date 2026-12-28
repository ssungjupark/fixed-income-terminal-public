import {connected,pairUrl} from '../strategies/privateFsc';
export {pairUrl};
export const allowed=connected;
export async function query(input:object,signal:AbortSignal){
 const res=await fetch('/api/fsc',{method:'POST',cache:'no-store',credentials:'same-origin',signal,headers:{'content-type':'application/json'},body:JSON.stringify({action:'credit',...input})});
 if(!res.ok)throw Error(res.status===401||res.status===403?'개인 연결이 만료됐습니다.':'금융위 시세를 가져오지 못했습니다. 다시 조회하세요.');
 return res.json();
}
