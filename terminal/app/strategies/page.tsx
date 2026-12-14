'use client';
import Trades from './trades';
import Holding from './holding';
import type {BondTerm} from '../../lib/contracts';
import {useEffect,useRef,useState} from 'react';
import {Lab,Panel,Grid,Lines,type CurveData} from '../curves/lab';
import {api,fmt} from '../bonds/workspace';

type Analysis={risk:{base:number;shocked:number;curve_pnl:number;spread_pnl:number;parallel_dv01:number;z_spread_bp:number;keys:{years:number;kr01:number;krd:number}[]};carry:{base:number;fixed_end:number;unchanged_end:number;receipts:number;carry:number;roll:number;shock:number;funding:number;cost:number;pnl:number;return_pct:number;breakeven:{yield_pct:number;move_bp:number}|null};horizon:string};
type Performance={strategy:string;gross_return_pct:number;end_keys:{years:number;krd:number;kr01:number}[];rows:{date:string;nav:number;cash:number}[];trades:{signal:string;execution:string;notional:number;cost:number}[];return_pct:number;costs:number;mdd_pct:number;turnover_pct:number;gaps:unknown[]};
function Desk({c,p}:{c:CurveData;p:URLSearchParams}){
 const korean=c.market==='KTB';
 const [terms,setTerms]=useState<BondTerm[]>([]);
 const [catalogError,setCatalogError]=useState('');
 const [chosen,setChosen]=useState('');
 const selected=chosen||p.get('selected');
 const chosenTerm=terms.find(t=>t.bond_id===chosen);
 useEffect(()=>{
  if(!korean||!c.approved)return;
  let active=true;
  const q=new URLSearchParams({namespace:'actual',currency:'KRW',limit:'100',as_of:c.day,cutoff:c.knowledge_cutoff!});
  api('/bonds?'+q).then(data=>{
   if(active)setTerms(data.rows.filter((b:BondTerm)=>b.profile==='KTB_ISSUE_MODEL'&&b.maturity>c.day));
  }).catch(e=>{if(active)setCatalogError(e.message)});
  return ()=>{active=false;};
 },[c.id]);
 const compatible=!!chosenTerm||selected&&p.get('version')&&(!p.has('bond_ccy')||p.get('bond_ccy')===c.currency)&&
  (p.get('namespace')||'actual')===c.namespace&&(!p.has('settlement')||p.get('settlement')===c.day);
 const [inputs,setInputs]=useState({tenor:'2',months:'12',horizon:'',funding_principal:'',funding_pct:'0',reinvest_pct:'0',cost:'0',spread_bp:'0',dirty:compatible&&p.get('settlement')===c.day?p.get('priced_dirty')||'':''});
 const [useBond,setUseBond]=useState(!!compatible);
 const startYear=Number(c.day.slice(0,4))-(c.day.slice(5,7)==='01'?1:0);
 const [period,setPeriod]=useState({start:startYear+'-01-01',end:c.day,short:'2',target:'5',tilt:'0',long:'8',fee_bp:'1'});
 const [analysis,setAnalysis]=useState<Analysis|null>(null),[perf,setPerf]=useState<Performance[]|null>(null),[busy,setBusy]=useState(false),[error,setError]=useState('');
 const [coverage,setCoverage]=useState<{first:string;last:string;excluded:string[]}|null>(null);
 const seq=useRef(0);
 async function run(periodRun=false){const n=++seq.current;setError('');setBusy(true);
 try{if(periodRun){setPerf(null);const v=await api('/backtests',{curve_id:c.id,...period,short:+period.short,target:+period.target,tilt:+period.tilt,long:+period.long,fee_bp:+period.fee_bp});if(n===seq.current){setPerf(v.results);setCoverage({first:v.first,last:v.last,excluded:v.excluded})}}
 else{setAnalysis(null);const data=await api('/strategies/compare',{curve_id:c.id,scenario_id:p.get('scenario'),tenor:+inputs.tenor,months:+inputs.months,horizon:inputs.horizon||null,funding_principal:inputs.funding_principal?+inputs.funding_principal:null,funding_pct:+inputs.funding_pct,reinvest_pct:+inputs.reinvest_pct,cost:+inputs.cost,spread_bp:inputs.dirty?0:+inputs.spread_bp,dirty:inputs.dirty?+inputs.dirty:null,...(useBond?{bond_id:selected,version_id:chosenTerm?.version_id||Number(p.get('version')),settlement:c.day}:{})});if(n===seq.current)setAnalysis(data)}
 }catch(e){if(n===seq.current)setError((e as Error).message)}finally{if(n===seq.current)setBusy(false)}}
 if(!c.approved)return <Panel title="할인곡선 평가 범위">
  <p className="pt-note">{c.reason} · 관측일 또는 시장을 변경하세요.</p>
  <div className="bond-toolbar"><a className="button" href="/bonds?currency=KRW">국고채 선택 후 YTM 보유손익 분석 →</a>
  <a className="button" href="/strategies?curve_market=US">미국 커브 전략 열기 →</a></div>
 </Panel>;
 const fields={tenor:'무이표 만기 (년)',months:'보유기간 (개월)',horizon:'또는 종료일',funding_principal:'조달원금 (기본 시작가)',funding_pct:'조달금리 %',reinvest_pct:'재투자금리 %',cost:'비용 / 액면 100',spread_bp:'Z-spread bp',dirty:'역산용 dirty 가격'};
 const labels={start:'시작일',end:'종료일',short:'단기 (년)',target:'기준 듀레이션 (년)',tilt:'확대·축소 (년)',long:'장기 (년)',fee_bp:'편도 거래비용 bp'};
 const a=analysis?.carry,r=analysis?.risk;
 const bookParams=new URLSearchParams({...Object.fromEntries(p),book_day:c.day,namespace:c.namespace,curve:c.id});
 if(chosenTerm&&useBond){
  for(const k of ['kind','value','face','shock','priced_dirty','ticket'])bookParams.delete(k);
  bookParams.set('selected',chosenTerm.bond_id);bookParams.set('version',String(chosenTerm.version_id));
  bookParams.set('settlement',c.day);bookParams.set('bond_ccy',chosenTerm.currency);
 }
 return <><div className="bond-toolbar"><a className="button" href={'/portfolios?'+bookParams}>이 커브로 모의 장부 열기 →</a></div><Panel title="보유기간 손익" unit={p.get('scenario')?'저장된 시나리오 적용':'기준 곡선 불변'}><form className="curve-tools" onSubmit={e=>{e.preventDefault();void run()}}>
 {selected&&!compatible&&<p className="table-note">선택 종목 {selected}의 시장 또는 결제일 {p.get('settlement')}과 곡선({c.currency} · {c.day})이 달라 가상 무이표채를 분석합니다.
  <a href={'/bonds/'+encodeURIComponent(selected)+'/analytics?'+p}> 결제일 변경 →</a></p>}
 {korean&&<label>분석 대상<select disabled={busy} value={useBond?selected||'':''} onChange={e=>{
   setChosen(e.target.value);setUseBond(!!e.target.value);setInputs({...inputs,dirty:''});setAnalysis(null);setError('');
  }}><option value="">가상 무이표채</option>
  {useBond&&selected&&!terms.some(t=>t.bond_id===selected)&&<option value={selected}>{selected}</option>}
  {terms.map(t=><option key={t.bond_id} value={t.bond_id}>{t.name} · {t.maturity}</option>)}</select></label>}
 {korean&&useBond&&<span className="table-note">{inputs.dirty?'Dirty 입력가에 맞춘 Z-spread 유지':'발행조건과 모형 할인곡선으로 평가'} · 액면 100당 KRW</span>}
 {catalogError&&<p role="alert">{catalogError}</p>}
 {!korean&&compatible&&<label>분석 대상<select disabled={busy} value={useBond?'bond':'zero'} onChange={e=>{setUseBond(e.target.value==='bond');setInputs({...inputs,dirty:''});setAnalysis(null)}}><option value="bond">{p.get('selected')} · v{p.get('version')}</option><option value="zero">가상 무이표채</option></select></label>}
 {(Object.keys(fields) as (keyof typeof fields)[]).filter(k=>k!=='tenor'||!useBond).map(k=><label key={k}>{fields[k]}<input disabled={busy||k==='spread_bp'&&!!inputs.dirty} type={k==='horizon'?'date':'number'} step="any" required={k!=='dirty'&&k!=='horizon'&&k!=='funding_principal'} value={inputs[k]} onChange={e=>{setAnalysis(null);setInputs({...inputs,[k]:e.target.value})}}/></label>)}
 <button className="primary" disabled={busy}>보유손익·위험 계산</button></form></Panel>
 {busy&&<p role="status">Python 엔진 계산 중…</p>}{error&&<p role="alert" className="alert error">{error}</p>}
 {a&&r&&<div className="curve-layout"><Panel title="캐리·롤다운 손익분해" unit={'액면 100당 · '+analysis?.horizon}><div className="curve-metrics"><span>순손익<b>{fmt(a.pnl,6)}</b></span><span>보유수익률<b>{fmt(a.return_pct,5)}%</b></span></div>
 <Grid headers={['항목','가격 / 손익']} rows={Object.entries({'시작 dirty':a.base,'고정 YTM 종료가':a.fixed_end,'불변 곡선 종료가':a.unchanged_end,'수취·재투자 현금':a.receipts,'캐리':a.carry,'롤다운':a.roll,'시나리오':a.shock,'조달비용':a.funding,'거래비용':a.cost}).map(([k,v])=>[k,fmt(v,7)])}/>
 <p className="table-note">손익분기 연복리 금리 {fmt(a.breakeven?.yield_pct??null)}% · 불변 곡선 대비 {fmt(a.breakeven?.move_bp??null,2)} bp</p></Panel>
 <Panel title="커브 위험" unit="액면 100 · ±1bp"><div className="curve-metrics"><span>평행 DV01<b>{fmt(r.parallel_dv01,7)}</b></span><span>Z-spread<b>{fmt(r.z_spread_bp,2)} bp</b></span></div><Grid headers={['만기 (년)','KRD (년)','KR01 / bp']} rows={r.keys.map(k=>[k.years,fmt(k.krd,6),fmt(k.kr01,7)])}/><p className="table-note">즉시 재가격 {fmt(r.base)} → {fmt(r.shocked)} · 금리 손익 {fmt(r.curve_pnl)} · 스프레드 손익 {fmt(r.spread_pnl)}</p></Panel></div>}
 {(korean||c.market==='US')&&<Panel title={korean?'국고채 전략 백테스트':'기간별 가상채권 전략'} unit="Bullet · Barbell · Ladder">
 <p className="table-note">{korean?'한국은행 ECOS 국고채 모형 할인곡선':'미 재무부 곡선'}으로 가상 무이표채를 매일 평가합니다. 월말 신호 후 다음 {korean?'한국':'미국'} 영업일의 모형가격으로 거래합니다. 최초 투자 전 현금 수익률은 0%입니다. 최신 개정 이력을 사용한 모의 성과입니다.</p>
 <form className="curve-tools" onSubmit={e=>{e.preventDefault();void run(true)}}>{(Object.keys(labels) as (keyof typeof labels)[]).map(k=><label key={k}>{labels[k]}<input required disabled={busy} type={k==='start'||k==='end'?'date':'number'} max={k==='start'||k==='end'?c.day:undefined} step="any"  value={period[k]} onChange={e=>{setPeriod({...period,[k]:e.target.value});setPerf(null)}}/></label>)}<button disabled={busy}>세 전략 비교</button></form>
 {perf&&coverage&&<><p className="table-note">{coverage.first} ~ {coverage.last} · 재가격 검증 제외 {coverage.excluded.length}일 · 초기 NAV 100</p><Grid headers={['전략','관측일','체결일 수','비용 전 %','순수익 %','MDD %','회전율 %','누적 비용','자료 공백 수']} rows={perf.map(x=>[x.strategy,x.rows.length,x.trades.length,fmt(x.gross_return_pct),fmt(x.return_pct),fmt(x.mdd_pct),fmt(x.turnover_pct),fmt(x.costs),x.gaps.length])}/><Lines unit="관측 순번" lines={perf.map(x=>({name:x.strategy,points:x.rows.map((v,i)=>[i+1,v.nav])}))}/><details className="master-import"><summary>체결 내역 및 일별 자산가치</summary>{perf.map(x=><div key={x.strategy}><h3>{x.strategy}</h3><Grid headers={['종료일 노드 (년)','포트폴리오 KRD','KR01 / bp']} rows={x.end_keys.map(k=>[k.years,fmt(k.krd,6),fmt(k.kr01,7)])}/><Grid headers={['월말 신호','체결일','체결액','비용']} rows={x.trades.map(t=>[t.signal,t.execution,fmt(t.notional),fmt(t.cost)])}/><Grid headers={['관측일','NAV','현금']} rows={x.rows.map(v=>[v.date,fmt(v.nav),fmt(v.cash)])}/></div>)}</details></>}</Panel>}</>
}
export default function Strategy(){
 const params=new URLSearchParams(location.search);
 if(params.get('method')==='transactions')return <Trades params={params}/>;
 if(params.get('method')==='ytm'&&params.get('selected'))return <Holding params={params}/>;
 return <Lab strategy>{(c,p)=><Desk key={c.id+'-'+p.get('scenario')} c={c} p={p}/>}</Lab>}
