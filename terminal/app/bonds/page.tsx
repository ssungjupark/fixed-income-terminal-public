'use client';
import {useEffect,useState} from 'react';
import type {BondTerm} from '../../lib/contracts';
import {Workspace,TermsPanel,api,today,fmt,analyticsUrl} from './workspace';

import {connected,ownerQuotes} from '../strategies/privateFsc';
import {offsetDay} from '../strategies/quotes';

function OwnerTape({bond,asOf}:{bond:BondTerm;asOf:string}){
 const [auth,setAuth]=useState(false),[market,setMarket]=useState('KTS');
 const [last,setLast]=useState<{day:string;price:number;ytm:number;volume:string}|null>(null);
 const [note,setNote]=useState('');
 useEffect(()=>{
  let active=true;
  void connected().then(ok=>{if(active)setAuth(ok)});
  return ()=>{active=false};
 },[]);
 useEffect(()=>{
  if(!auth)return;
  const end=asOf<today()?asOf:offsetDay(today(),-1);
  const start=bond.issue>offsetDay(end,-730)?bond.issue:offsetDay(end,-730);
  setLast(null);setNote('시세 확인 중…');
  if(start>end){setNote('조회 가능한 거래일이 없습니다.');return}
  const ctrl=new AbortController();
  const timer=setTimeout(async()=>{
   try{
    const {rows}=await ownerQuotes(bond.bond_id,market,start,end,ctrl.signal);
    const r=await api('/analytics/ktb-trades',{source:'fsc',bond_id:bond.bond_id,version_id:bond.version_id,
     market,start,end,holding_days:30,min_previous_volume:0,cost_bp:1,basis:'price',rows});
    if(!ctrl.signal.aborted){setLast(r.quotes.at(-1));setNote('')}
   }catch(e){if(!ctrl.signal.aborted)setNote((e as Error).message)}
  },350);
  return ()=>{ctrl.abort();clearTimeout(timer)};
 },[bond,auth,asOf,market]);
 if(!auth)return null;
 const params=new URLSearchParams({method:'transactions',selected:bond.bond_id,venue:market});
 return <section className="panel">
  <div className="panel-heading"><h2>실거래 시세</h2><span className="unit">금융위 · 자동</span></div>
  <div className="bond-detail">
   <select aria-label="시세 시장" value={market} onChange={e=>setMarket(e.target.value)}><option value="KTS">국채전문 · KTS</option><option>일반채권</option></select>
   {last?<dl>{Object.entries({'거래일':last.day,'종가 · 원':fmt(last.price,2),'YTM':fmt(last.ytm,3)+'%','거래량 · 원천':BigInt(last.volume).toLocaleString('ko-KR')}).map(([k,v])=><div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>:<small>{note}</small>}
   <a className="button" href={'/strategies?'+params}>선택한 시장으로 백테스트 →</a>
  </div>
 </section>
}

export default function Screener(){
 const [p,setP]=useState<URLSearchParams|null>(null);
 const [rows,setRows]=useState<BondTerm[]>([]),[total,setTotal]=useState(0),[selected,setSelected]=useState(''),[busy,setBusy]=useState(true),[error,setError]=useState('');
 useEffect(()=>{const u=new URLSearchParams(location.search);if(!u.get('as_of'))u.set('as_of',today());if(!u.get('cutoff'))u.set('cutoff',new Date().toISOString());setP(u);setSelected(u.get('selected')||'');},[]);
 function change(key:string,value:string){
   const u=new URLSearchParams(p||undefined);if(value)u.set(key,value);else u.delete(key);if(key!=='offset')u.set('offset','0');
   if(key==='as_of'||key==='namespace'){
    for(const k of ['snapshot','curve','scenario','curve_market','curve_model','curve_day'])u.delete(k);
   }
   u.delete('version');
   u.delete('selected');setSelected('');
   window.history.replaceState(null,'','/bonds?'+u);setP(u);
 }
 function select(b:BondTerm){
   setSelected(b.bond_id);
   const u=new URLSearchParams(location.search);u.set('selected',b.bond_id);u.set('version',String(b.version_id));
   history.replaceState(null,'','/bonds?'+u);
 }
 useEffect(()=>{
   if(!p)return;
   const u=new URLSearchParams(p);u.set('limit','15');
   let current=true;setBusy(true);setError('');setRows([]);setTotal(0);
   api('/bonds?'+u).then(d=>{if(current){setRows(d.rows);setTotal(d.total);}}).catch(e=>{if(current)setError(e.message);}).finally(()=>{if(current)setBusy(false);});
   return ()=>{current=false};
 },[p]);
 const params=p||new URLSearchParams(),space=params.get('namespace')||'actual',offset=Number(params.get('offset')||0);
 const bond=rows.find(b=>b.bond_id===selected)||rows[0];
 const nav=new URLSearchParams(params);
 if(!bond||params.get('selected')!==bond.bond_id||params.get('version')!==String(bond.version_id)){
   for(const k of ['settlement','value','kind','face','shock','ticket','priced_dirty','bond_ccy','method','selected','version'])nav.delete(k);
 }
 if(bond){
  nav.set('selected',bond.bond_id);nav.set('version',String(bond.version_id));nav.set('bond_ccy',bond.currency);
 }
 return <Workspace title="채권 검색" sub="Bond Screener" screen="SCR" params={nav}>
 <div className="bond-toolbar"><div className="segmented">{[['actual','실제 발행채'],['synthetic','합성 검산채']].map(([v,n])=><button className={space===v?'on':''} key={v} onClick={()=>change('namespace',v)}>{n}</button>)}</div><span>공개 범위 · 한국 국고채 / 미국 국채 / 합성 검산 · {params.get('as_of')}</span></div>
 <div className="screen-grid"><section className="panel bond-filters"><div className="panel-heading"><h2>검색 조건</h2></div><div className="fields">
 <label>종목명 · 종목코드 · 발행인<input value={params.get('q')||''} onChange={e=>change('q',e.target.value)} placeholder="국고채 3년, 03625-2912, CUSIP"/></label>
 <label>조회 기준일<input type="date" value={params.get('as_of')||''} onChange={e=>{if(e.target.value)change('as_of',e.target.value)}}/></label>
 <label>통화<select value={params.get('currency')||''} onChange={e=>change('currency',e.target.value)}><option value="">전체 통화</option><option>KRW</option><option>USD</option></select></label>
 <label>채권 종류<input value={params.get('asset_type')||''} onChange={e=>change('asset_type',e.target.value)} placeholder="국고채, 미국 국채 등"/></label>
 {([['min_coupon','최소 표면금리 %','number'],['max_coupon','최대 표면금리 %','number'],['maturity_from','만기 시작일','date'],['maturity_to','만기 종료일','date']] as const).map(([k,n,t])=><label key={k}>{n}<input type={t} step="any" value={params.get(k)||''} onChange={e=>change(k,e.target.value)}/></label>)}
 </div></section>
 <section className="panel"><div className="panel-heading"><h2>검색 결과</h2><span className="badge neutral">{busy?'조회 중':total+'종목'}</span></div>
 {error&&<p role="alert" className="alert error">{error}</p>}<div className="table-wrap"><table><thead><tr><th>종목 / 식별자</th><th>통화</th><th>표면 %</th><th>만기일</th></tr></thead><tbody>{rows.map(b=><tr key={b.version_id} tabIndex={0} aria-selected={bond?.version_id===b.version_id} className={bond?.version_id===b.version_id?'selected':''} onClick={()=>select(b)} onKeyDown={e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();select(b)}}}><td><b>{b.name}</b><small>{b.bond_id}</small></td><td>{b.currency}</td><td>{fmt(b.coupon_pct,3)}</td><td>{b.maturity}</td></tr>)}</tbody></table></div>
 {!busy&&!error&&!rows.length&&<p className="empty">조회 조건에 맞는 발행조건이 없습니다. 기준일 또는 필터를 변경하세요.</p>}<div className="pager"><button disabled={!offset||busy} onClick={()=>change('offset',String(Math.max(0,offset-15)))}>이전</button><span>{total?offset+1:0}–{Math.min(total,offset+15)} / {total}</span><button disabled={offset+15>=total||busy} onClick={()=>change('offset',String(offset+15))}>다음</button></div></section>
 <aside>{bond&&<>{bond.source_id==='mofe_ktb_notice'&&<OwnerTape key={bond.bond_id} bond={bond} asOf={params.get('as_of')||today()}/>}<TermsPanel bond={bond}/><a className="analyze-link" href={analyticsUrl(bond,nav)}>채권 계산 열기　→</a></>}</aside></div>
 </Workspace>
}
