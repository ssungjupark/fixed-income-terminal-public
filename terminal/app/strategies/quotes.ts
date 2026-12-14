const endpoint='https://apis.data.go.kr/1160100/GetBondSecuritiesInfoService_V2/getBondPriceInfo_V2';
export const offsetDay=(day:string,delta:number)=>new Date(Date.parse(day)+86400000*delta).toISOString().slice(0,10);
type Row=Record<string,string>;
const fields=['basDt','mrktCtg','xpYrCnt','isinCd','itmsNm','clprPrc','clprBnfRt','trqu','hiprPrc','loprPrc'];

export async function fetchQuotes(key:string,code:string,market:string,start:string,end:string):Promise<Row[]>{
 const auth='금융위 채권시세정보 인증 실패 · 공공데이터포털의 활용 승인과 일반 인증키를 확인하세요.';
 const corrupt='시세 응답이 불완전합니다. 기간을 줄여 다시 조회하세요.';
 let total=-1;
 const rows:Row[]=[];
 try{
  if(/%[\dA-Fa-f]{2}/.test(key))key=decodeURIComponent(key);
 }catch{throw new Error(auth)}
 if(!key||/\s/.test(key))throw new Error(auth);
 for(let page=1;page<=30;page++){
  const params=new URLSearchParams({resultType:'json',numOfRows:'500',pageNo:String(page),
   beginBasDt:start.replaceAll('-',''),endBasDt:offsetDay(end,1).replaceAll('-',''),
   likeItmsNm:code,mrktCtg:market,serviceKey:key});
  let response;
  try{
   response=await fetch(endpoint+'?'+params,{credentials:'omit',redirect:'error',cache:'no-store',
    referrerPolicy:'no-referrer',signal:AbortSignal.timeout(25000)});
  }catch{throw new Error('공공데이터포털 연결 실패 · 네트워크와 브라우저의 외부 요청 허용 여부를 확인하세요.')}
  if([401,403].includes(response.status))throw new Error(auth);
  if(!response.ok)throw new Error('공공데이터포털 응답 오류 · HTTP '+response.status);
  const data=await response.json().catch(()=>null);
  const {header,body}=data?.response??{};
  if(!header)throw new Error(auth);
  const status=String(header.resultCode);
  if(status==='03'&&page===1)return [];
  if(['20','22'].includes(status))throw new Error('일일 API 사용량을 확인하세요.');
  if(['30','31','32','33'].includes(status))throw new Error(auth);
  if(!['00','0','0000'].includes(status))throw new Error('금융위 시세 조회 실패 · 요청 조건과 포털 공지를 확인하세요.');
  const count=Number(body?.totalCount);
  if(!Number.isSafeInteger(count)||count<0||count>5000||total!==-1&&count!==total||
    Number(body?.pageNo)!==page)throw new Error(corrupt);
  total=count;
  const items=body?.items?.item;
  const list=Array.isArray(items)?items:items?[items]:[];
  for(const item of list){
   if(!item?.mrktCtg||!/^\d{8}$/.test(String(item?.basDt))||typeof item.trqu==='number'&&!Number.isSafeInteger(item.trqu))throw new Error(corrupt);
   rows.push(Object.fromEntries(fields.map(f=>[f,String(item[f]??'').trim()])));
  }
  if(rows.length===total)return rows;
  if(!list.length||rows.length>total)throw new Error(corrupt);
 }
 throw new Error(corrupt);
}

export function parseRows(text:string):Row[]{
 const lines=text.trim().split(/\r?\n/);
 if(lines.length>5000)throw new Error('최대 5,000행을 입력하세요.');
 return lines.map((line,i)=>{
  const values=line.trim().split(/\s+/);
  const [day,itmsNm,mrktCtg,price,rate,volume,isinCd]=values;
  const numeric=/^(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d+)?$/;
  if(values.length!==7||!/^(\d{8}|\d{4}-\d{2}-\d{2})$/.test(day)||!numeric.test(price)||!numeric.test(volume))
    throw new Error((i+1)+'행의 일자·단가·거래량 또는 열 순서를 확인하세요.');
  return {basDt:day.replaceAll('-',''),itmsNm,mrktCtg,clprPrc:price.replaceAll(',',''),
    clprBnfRt:rate.replace(/%$/,''),trqu:volume.replaceAll(',',''),isinCd};
 });
}
