import {useEffect,useState} from 'react';
import {api,today} from '../bonds/workspace';
import {allowed,query} from '../credit/source';
import {Panel} from '../curves/lab';
import {Rows,n} from './desk';

type Line=(string|number|null)[];
type Daily={period:Line[];id:string;name:string;day:string;base:string|null;revision:number;model:string;count:number;credit:string;
 summary:Line[];slices:Line[];breakdown:Line[];funding:Line[];positions:Line[];flows:Line[];notes:string[];warnings:string[];
 downloads:{csv:string;xlsx:string}};
type Selection={portfolio_id:string;previous_id:string|null;id:string;day:string;status:string;namespace:string;name:string};
const prefix='fit.daily.g6.';
function show(rows:Line[]){
 return rows.map(row=>row.map(x=>x==null?'—':typeof x==='number'?n(x,Number.isInteger(x)?0:2):x))
}
function download(data:Daily,kind:'xlsx'|'csv'){
 const raw=atob(data.downloads[kind]),a=document.createElement('a');
 a.href=URL.createObjectURL(new Blob([Uint8Array.from(raw,c=>c.charCodeAt(0))],{type:'application/octet-stream'}));
 a.download='G6-'+data.day+'-'+data.id.slice(0,10)+'.'+kind;
 a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000)
}

export function Consolidated({entry}:{entry?:Selection}){
 const [day,setDay]=useState(entry?.day||today()),[data,set]=useState<Daily>(),[error,fail]=useState(''),[notice,say]=useState('');
 const [loading,busy]=useState(false),[saved,list]=useState<Daily[]>([]),[useTape,enable]=useState(true);
 function reload(){
  list(Object.keys(localStorage).filter(k=>k.startsWith(prefix)).map(k=>JSON.parse(localStorage.getItem(k)! ) as Daily)
    .filter(r=>r.base===(entry?.id||null)).sort((a,b)=>b.day.localeCompare(a.day)))
 }
 useEffect(()=>{try{reload()}catch{fail('브라우저 보고서 보관함을 확인하세요.')}},[]);
 async function build(){
  busy(true);fail('');say('');set(undefined);
  try{
   const events=JSON.parse(localStorage.getItem('fit.credit.paper.v1')||'[]');
   let quotes:any[]=[],priorQuotes:any[]=[],message='';
   if(events.length&&useTape){
    if(day>=today())message='당일 거래자료 공시 전 · 최종 체결금리 기준';
    else if(await allowed()){
     try{
      const tape=await query({day},new AbortController().signal);
      const codes=new Set(events.map((e:any)=>e.term?.isin));
      if(tape.day===day)quotes=tape.rows.filter((q:any)=>codes.has(q.isin)&&q.day===day);
      if(entry?.previous_id){
       const prev=(await api('/reports/'+entry.previous_id)).facts.day;
       if(events.some((e:any)=>e.day<=prev)){
        const prior=await query({day:prev},new AbortController().signal);
        if(prior.day===prev)priorQuotes=prior.rows.filter((q:any)=>codes.has(q.isin)&&q.day===prev)
       }
      }
      if(!quotes.length)message='일치하는 당일 거래 없음 · 최종 체결금리 기준';
     }catch{throw Error('거래 조회 실패 · 재시도하거나 당일 거래 적용을 끄고 체결금리로 평가하세요.')}
    }else message='개인 연결 없음 · 최종 체결금리 기준';
   }
   const report:Daily=await api('/reports/daily',{day,events,quotes,priorQuotes,close:entry?.id||null});
   set(report);say(message)
  }catch(e){fail((e as Error).message)}finally{busy(false)}
 }
 function save(r:Daily){
  try{
   if(!localStorage.getItem(prefix+r.id))localStorage.setItem(prefix+r.id,JSON.stringify(r));
   reload();say('이 브라우저에 마감본 저장 완료 · '+r.id.slice(0,12));fail('')
  }catch{fail('저장 공간 또는 브라우저 권한을 확인하세요.')}
 }
 if(entry&&(entry.namespace!=='actual'||entry.status!=='complete'))return <p className="pt-note">합성 장부와 부분 평가는 회사채 통합에서 제외합니다. 아래 기본 장부 보고서를 확인하세요.</p>;
 return <div className="pt-stack g6">
 <Panel title={entry?'통합 일마감 · 국고채 / 회사채 / RP':'회사채 단독 마감'} unit="G6 · KRW">
 <p className="pt-note">{entry?'아래 기본 장부의 저장된 마감과 이 브라우저의 회사채 전표를 결합합니다.':'국고채와 RP를 포함하려면 저장된 실종목 마감을 여세요. 회사채만 보유했다면 날짜를 정해 계산하세요.'} 회사채 유효 전표가 있으면 별도 출자금 10억원이 포함됩니다. 두 계정 간 자금 이전은 없습니다.</p>
 <div className="pt-toolbar">{entry?<strong>{day} · {entry.name}</strong>:<input aria-label="회사채 보고 기준일" type="date" max={today()} value={day} disabled={loading} onChange={e=>{setDay(e.target.value);set(undefined)}}/>}
 <label><input type="checkbox" checked={useTape} disabled={loading} onChange={e=>{enable(e.target.checked);set(undefined)}}/> 당일 거래 적용</label>
 <button className="primary" disabled={loading||!day||day>today()} onClick={build}>{loading?'대사 중…':entry?'통합 보고서 계산':'회사채 보고서 계산'}</button>
 <a className="button" href="/credit">회사채 모의 운용</a><a className="button" href={entry?'/repo?portfolio='+entry.portfolio_id+'&book_day='+day:'/repo'}>RP 데스크</a></div>
 {error&&<p className="pt-note" role="alert">{error}</p>}{notice&&<p className="pt-note" role="status">{notice}</p>}
 {saved.length>0&&<div className="pt-toolbar">마감본 {saved.map(s=><button key={s.id} disabled={loading} onClick={()=>{set(s);setDay(s.day);say('저장된 수치 재생 · 재조회 없음');fail('')}}>{s.day} · {s.id.slice(0,8)}</button>)}</div>}
 </Panel>
 {data&&<div className="pt-stack print-report daily-facts">
 <div className="pt-toolbar"><button onClick={()=>save(data)}>마감본 저장</button>
 <button onClick={()=>download(data,'csv')}>요약 CSV</button><button onClick={()=>download(data,'xlsx')}>요약 Excel</button>
 <button onClick={()=>window.print()}>인쇄 · PDF</button></div>
 <Panel title={data.day+' · '+data.name} unit="모의 운용 · 원">
 <div className="pt-results">{data.summary.map(([k,v])=><div key={String(k)}><small>{k}</small><strong>{n(v,v!==null&&!Number.isInteger(v)?2:0)}</strong></div>)}</div>
 {data.notes.map(x=><p className="pt-note" key={x}>{x}</p>)}
 {data.warnings.map(x=><p className="pt-note" key={x}><b>확인 필요</b> · {x}</p>)}</Panel>
 {data.period?.length>0&&<Panel title="직전 마감 대비"><Rows headers={['직전 마감','현재 마감','기본 손익','회사채 손익','합산 손익']} rows={show(data.period)}/></Panel>}
 <Panel title="계정별 자산 대사"><Rows headers={['계정','순출자금','현금','채권 평가','누적 순손익','순자산']} rows={show(data.slices)}/></Panel>
 <Panel title="누적 손익 기여"><Rows headers={['항목','기본 장부','회사채']} rows={show(data.breakdown)}/></Panel>
 <Panel title="통합 보유 내역"><Rows headers={['계정','종목','식별자','액면 원','평가액 원','DV01 원/bp','평가 근거']} rows={show(data.positions)}/></Panel>
 <Panel title="RP 및 미결제"><Rows headers={['항목','금액 원']} rows={show(data.funding)}/></Panel>
 <Panel title="향후 30일 계약 현금흐름" unit="추가 매매·차환 제외"><Rows headers={['일자','기본 증감','회사채 증감','기본 현금','회사채 현금']} rows={show(data.flows)}/></Panel>
 <Panel title="마감 근거"><p className="pt-note">통합 ID {data.id}<br/>기본 마감 {data.base||'미포함'} · {data.model}<br/>회사채 유효 전표 {data.count}건 · {data.credit}<br/>회사채는 분기 이표 가정 모형가이며 미관측분은 마지막 유효 체결금리를 유지합니다. 취소를 반영한 재작성 기준입니다. 개인 모의 운용 자료 · 재배포 금지. 저장본은 브라우저 데이터를 삭제하면 사라집니다.</p></Panel>
 </div>}
 </div>
}
