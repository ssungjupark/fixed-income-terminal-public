import {useEffect,useState} from 'react';
import {pairUrl} from './source';

type Report={end:string;scope:string;checked:string;receipt:string;leverage:number|null;liquidity:number|null;margin:number|null;amounts:Record<string,number>};
type Data={day:string;issuer:string;count:number;buckets:number[];year:number;total:number;next:{name:string;date:string;value:number}[];report:Report|null;missing?:boolean};
const num=(v?:number|null)=>v==null?'—':v.toLocaleString('ko-KR',{maximumFractionDigits:2});
const pct=(v:number|null)=>v==null?'—':num(v)+'%';
const accounts=[['assets','자산총계'],['debt','부채총계'],['equity','자본총계'],['cash','현금 및 현금성자산'],['sales','누적 매출액'],['profit','누적 영업이익'],['cfo','누적 영업현금흐름']];

export function Issuer({isin}:{isin:string}){
 const [data,set]=useState<Data>(),[error,fail]=useState(false),[seq,retry]=useState(0);
 useEffect(()=>{
  const c=new AbortController();
  const timer=setTimeout(async()=>{
   try{
    const res=await fetch((pairUrl?'/api/issues':'/api/v1/credit/issuer')+'?isin='+encodeURIComponent(isin),{signal:c.signal});
    if(!res.ok)throw Error();
    const value=await res.json();
    if(!value.missing&&!Array.isArray(value.buckets))throw Error();
    if(!c.signal.aborted)set(value);
   }catch{if(!c.signal.aborted)fail(true)}
  },400);
  return ()=>{clearTimeout(timer);c.abort()};
 },[isin,seq]);
 const r=data?.report;
 return <section className="issuer">
  <div className="panel-heading"><h2>기업 신용분석</h2><span>{data?.issuer}</span></div>
  {error?<p>자료 조회 실패 <button onClick={()=>{fail(false);retry(seq+1)}}>재시도</button></p>:
   !data?<p>법인 대조 및 공시 조회 중…</p>:data.missing?<p>법인 식별정보 부족 · 자동 연결 제외</p>:<>
   <p>금융위 · {data.day} · 원화 일반회사채 {data.count}건</p>
   <dl>
    <div><dt>12개월 이내 만기도래</dt><dd style={{color:'#79d5c5',fontWeight:700}}>{num(data.year)} 억원</dd></div>
    {data.buckets.map((v,i)=><div key={i} style={{alignItems:'center'}}>
     <dt>{['3개월 이내','3~6개월','6~12개월','1~2년','2년 초과'][i]}</dt>
     <meter style={{width:'28%',marginLeft:'auto'}} max={Math.max(1,...data.buckets)} value={v}/>
     <dd style={{minWidth:78}}>{num(v)}</dd></div>)}
    <div><dt>발행액 합계</dt><dd>{num(data.total)} 억원</dd></div>
   </dl>
   <p>해당 법인 발행액 기준 · 중도상환과 콜옵션을 반영하지 않아 실제 미상환액과 다를 수 있습니다.</p>
   <details style={{padding:'0 14px 12px'}}><summary style={{cursor:'pointer'}}>가까운 만기 {data.next.length}건 · 억원</summary>
    <dl>{data.next.map((n,i)=><div key={i}><dt>{n.date}<br/>{n.name}</dt><dd>{num(n.value)}</dd></div>)}</dl>
   </details>
   <div className="panel-heading"><h2>OpenDART 재무지표</h2>{r&&<a target="_blank" rel="noreferrer" href={'https://dart.fss.or.kr/dsaf001/main.do?rcpNo='+r.receipt}>공시 원문 ↗</a>}</div>
   {r?<><p>{r.end} · {r.scope} · 억원 · 확인 {r.checked}</p>
    <dl>{[['부채비율',pct(r.leverage)],['유동비율',pct(r.liquidity)],['영업이익률',pct(r.margin)],...accounts.map(([k,label])=>[label,num(r.amounts[k])])].map(([label,val])=><div key={label}><dt>{label}</dt><dd>{val}</dd></div>)}</dl>
    <p>손익·현금흐름은 기초부터 누적 · 미확인 항목은 — 표시. 연결재무제표는 종속기업을 포함합니다.</p></>:<p>법인 대조 또는 최근 공시 수치 확인 불가 · 재무지표 제외</p>}
  </>}
 </section>
}
