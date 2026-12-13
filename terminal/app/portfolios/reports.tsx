import {useEffect,useState} from 'react';
import {Workspace,api} from '../bonds/workspace';
import {Panel} from '../curves/lab';
import {Rows,n,labels,type Close} from './desk';

type Entry={id:string;day:string;revision:number;name:string;namespace:string;portfolio_id:string;status:string};
type Report={name:string;namespace:string;portfolio_id:string;facts:Close & {
 model:string;curve_id:string|null;snapshot_id:string|null;previous_id:string|null;
}};
const status=(value:string)=>value==='complete'?'확정':'부분 평가';
const space=(value:string)=>value==='synthetic'?'합성 검산':'실종목 모의 운용';

function Detail({report}:{report:Report}){
 const f=report.facts;
 return <div className="pt-stack">
  <div className="pt-toolbar"><a className="button" href="/reports">← 보고서 목록</a>
   <a className="button" href={'/portfolios/'+report.portfolio_id+'?tab=close&book_day='+f.day}>해당 장부의 일마감 →</a></div>
  <Panel title={report.name} unit={space(report.namespace)+' · '+f.day+' · 장부 v'+f.revision}>
   <div className="pt-results">{[
    ['마감 상태',status(f.status)],['NAV · '+f.base_ccy,n(f.nav)],['기간 손익 · '+f.base_ccy,n(f.period_pnl)],
    ['누적 TWR %',n(f.twr_pct,4)],['평가 종목',f.coverage.priced+' / '+f.coverage.held]
   ].map(([label,value])=><div key={label}><small>{label}</small><strong>{value}</strong></div>)}</div>
   <p className="pt-note">{f.performance_reason} · 기간 수익률 {n(f.period_return_pct,4)}% · 기간 초과수익 {n(f.excess_pp,4)}%p</p>
  </Panel>
  <Panel title="통화별 평가와 위험">
   <Rows headers={['통화','채권 평가액','현금','NAV','YTM DV01 / bp','시나리오 손익','기준통화 환율']}
    rows={Object.entries(f.totals).map(([c,t])=>[c,n(t.assets),n(t.cash),n(t.nav),n(t.dv01,6),n(t.stress),n(t.fx,6)])}/>
  </Panel>
  <Panel title="기간 손익 기여" unit={f.base_ccy}><Rows headers={['항목','손익 기여액']}
   rows={Object.entries(f.attribution||{}).map(([k,v])=>[labels[k]||k,n(v)])} empty={f.performance_reason}/></Panel>
  <Panel title="보유 종목과 평가 근거"><Rows headers={['종목 · 버전','통화','액면','Dirty 평가액','가격 근거','보류 사유']}
   rows={f.positions.map(v=>[v.name+' · v'+v.version_id,v.currency,n(v.face),n(v.value),v.price_source||'—',v.reason||'—'])}/></Panel>
  <Panel title="마감 근거"><p className="pt-note">마감 ID <code>{f.id}</code><br/>평가 모델 {f.model}<br/>
   스냅숏 {f.snapshot_id||'미지정'} · 커브 {f.curve_id||'미지정'} · 시나리오 {f.scenario_id||'미지정'}
   {f.previous_id&&<><br/><a href={'/reports#'+f.previous_id}>직전 마감 보고서 →</a></>}</p></Panel>
 </div>;
}
export default function Reports({closeId}:{closeId:string}){
 const [list,setList]=useState<Entry[]>([]),[report,setReport]=useState<Report|null>(null);
 const [busy,setBusy]=useState(true),[error,setError]=useState('');
 useEffect(()=>{
  let active=true;
  api(closeId?'/reports/'+encodeURIComponent(closeId):'/reports').then(value=>{
   if(active){if(closeId)setReport(value);else setList(value);}
  }).catch(e=>{if(active)setError(e.message);}).finally(()=>{if(active)setBusy(false);});
  return ()=>{active=false;};
 },[closeId]);
 return <Workspace title="운용 보고서" sub="Daily Close Report" screen="RPT" params={new URLSearchParams(location.search)}>
  {busy&&<p role="status">이 브라우저에 저장된 마감을 조회하고 있습니다…</p>}
  {error&&<p role="alert" className="alert error">{error} <a href="/reports">보고서 목록으로</a></p>}
  {report&&<Detail report={report}/>}
  {!busy&&!error&&!closeId&&<Panel title="저장된 일마감" unit={list.length+'건'}>
   {list.length?<div className="pt-links">{list.map(v=><a key={v.id} href={'/reports#'+v.id}>
    <b>{v.day} · {v.name}</b><small>{space(v.namespace)} · 장부 v{v.revision} · {status(v.status)} · {v.id.slice(0,10)} →</small></a>)}</div>:
    <p className="pt-note">이 브라우저에 저장된 일마감이 없습니다. <a href="/portfolios">모의 장부</a>의 ‘일마감·위험’에서 평가를 저장하면 보고서를 열 수 있습니다.</p>}
  </Panel>}
 </Workspace>;
}
