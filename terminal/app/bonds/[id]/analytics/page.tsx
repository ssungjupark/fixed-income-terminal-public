'use client';
import {use,useEffect,useRef,useState} from 'react';
import type {Analytics,BondTerm} from '../../../../lib/contracts';
import {Workspace,TermsPanel,api,fmt,today} from '../../workspace';

export default function Analyzer({params}:{params:Promise<{id:string}>}){
 const {id}=use(params);
 const [nav,setNav]=useState(new URLSearchParams()),[bond,setBond]=useState<BondTerm|null>(null),[result,setResult]=useState<Analytics|null>(null);
 const [settle,setSettle]=useState(''),[kind,setKind]=useState('yield_pct'),[value,setValue]=useState('6'),[face,setFace]=useState('100'),[shock,setShock]=useState('100');
 const [busy,setBusy]=useState(false),[error,setError]=useState('');
 const pending=useRef(0);
 useEffect(()=>{
   let current=true;
   const p=new URLSearchParams(location.search);p.delete('ticket');p.delete('method');p.delete('priced_dirty');setNav(p);
   api('/bonds/'+encodeURIComponent(id)+(p.get('version')?'?version_id='+p.get('version'):'')).then((b:BondTerm)=>{
     if(!current)return;
     setBond(b);p.set('version',String(b.version_id));p.set('selected',b.bond_id);p.set('namespace',b.namespace);p.set('bond_ccy',b.currency);setNav(new URLSearchParams(p));
     const d=p.get('as_of')||today();const valid=d>=b.issue&&d<b.maturity;
     setSettle(p.get('settlement')||(b.namespace==='synthetic'?b.issue:valid?d:b.issue));
     setKind(p.get('kind')||'yield_pct');setValue(p.get('value')||(b.namespace==='synthetic'?'6':String(b.coupon_pct)));
     setFace(p.get('face')||'100');setShock(p.get('shock')||'100');history.replaceState(null,'','?'+p);
   }).catch(e=>{if(current)setError(e.message)});
   return ()=>{current=false;pending.current++};
 },[id]);
 function invalidate(){pending.current++;setResult(null);setError('');setBusy(false);}
 async function run(){
   if(!bond)return;const ticket=++pending.current;setBusy(true);setResult(null);setError('');
   try{
     const data=await api('/analytics/price',{bond_id:id,version_id:bond.version_id,settlement:settle,input_kind:kind,value:Number(value),face:Number(face),shock_bp:Number(shock)});
     if(ticket!==pending.current)return;setResult(data);
     const p=new URLSearchParams(nav);for(const [k,v] of Object.entries({settlement:settle,kind,value,face,shock}))p.set(k,v);
     history.replaceState(null,'','?'+p);setNav(p);
   }catch(e){if(ticket===pending.current)setError((e as Error).message);}
   finally{if(ticket===pending.current)setBusy(false);}
 }
 const safeNav=new URLSearchParams(nav);
 if(!result)for(const key of ['kind','value','face','settlement','shock'])safeNav.delete(key);
 const strategyContext=new URLSearchParams(safeNav);
 for(const key of ['curve','scenario','curve_model','curve_day','snapshot','method','book_day','tab'])strategyContext.delete(key);
 if(bond){
   strategyContext.set('curve_market',bond.namespace==='synthetic'?'T06':bond.currency==='USD'?'US':'KR');
   strategyContext.set('settlement',settle);
 }
 if(result)strategyContext.set('priced_dirty',String(result.dirty));
 const holding=new URLSearchParams(strategyContext);
 holding.set('method','ytm');
 const ticket=new URLSearchParams(strategyContext);
 ticket.set('book_day',settle);
 ticket.set('ticket','price');
 if(bond)ticket.set('bond_ccy',bond.currency);
 const back=new URLSearchParams(nav);for(const k of ['kind','value','face','settlement','shock'])back.delete(k);
 return <Workspace title="채권 계산" sub="Bond Analytics" screen="ANL" params={safeNav}>
 <div className="bond-toolbar"><a className="button" href={'/bonds?'+back}>← 채권 검색</a>{result&&<>
 {result.face>0&&!['BANK_DISCOUNT','SIMPLE_INVESTMENT'].includes(result.profile)&&
  <a className="button" href={'/strategies?'+holding}>YTM 보유손익 분석 →</a>}
 {(bond?.currency==='USD'||bond?.namespace==='synthetic')&&<a className="button" href={'/strategies?'+strategyContext}>커브 전략 분석 →</a>}
 {result.face!==0&&result.clean>0&&<a className="button" href={'/portfolios?'+ticket}>모의 거래로 가져가기 →</a>}</>}<strong>{bond?.name||id}</strong><span className="badge neutral">{bond?.namespace==='synthetic'?'합성 검산채':'실제 발행조건'}</span></div>
 <div className="analysis-grid"><section className="panel"><div className="panel-heading"><h2>평가 조건</h2><span className="unit">세전 연구가격</span></div>
 <form className="fields" onSubmit={e=>{e.preventDefault();void run();}}>
 <label>결제일<input required type="date" value={settle} onChange={e=>{invalidate();setSettle(e.target.value)}}/></label>
 <label>계산 방향<select value={kind} onChange={e=>{invalidate();setKind(e.target.value);setValue('')}}><option value="yield_pct">YTM → 가격</option><option value="clean">Clean 가격 → YTM</option><option value="dirty">Dirty 가격 → YTM</option></select></label>
 <label>{kind==='yield_pct'?'입력 YTM · 연 %':'입력 가격 · 액면 100당'}<input required type="number" step="any" value={value} onChange={e=>{invalidate();setValue(e.target.value)}}/></label>
 <label>보유 액면 · {bond?.currency}<input required type="number" step="any" value={face} onChange={e=>{invalidate();setFace(e.target.value)}}/></label>
 <label>YTM 충격 · bp<input required type="number" step="any" value={shock} onChange={e=>{invalidate();setShock(e.target.value)}}/></label>
 <button className="primary" disabled={!bond||busy||bond.profile==='UNSUPPORTED'}>{busy?'계산 중…':'가격·위험 계산'}</button>
 <p className="table-note">{bond?.profile==='UNSUPPORTED'?'권리·쿠폰 관행이 확인되지 않아 평가를 보류합니다.':'입력 YTM은 연구 가정입니다. 실종목의 유통 단가 대사는 보류 중입니다.'}</p></form></section>
 <section className="panel"><div className="panel-heading"><h2>가격 및 민감도</h2><span className="unit">YTM 기준</span></div>{error&&<p role="alert" className="alert error">{error}</p>}
 {result?<><table className="result-table"><thead><tr><th>지표</th><th>결과</th><th>단위</th></tr></thead><tbody>{[
 ['Clean 가격',result.clean,'액면 100당'],['Dirty 가격',result.dirty,'액면 100당'],['경과이자',result.accrued,'액면 100당'],
 ['만기수익률',result.ytm_pct,'%'],['현재수익률',result.current_yield_pct,'%'],['Macaulay duration',result.macaulay,'년'],['Modified duration',result.modified,'년'],
 ['Convexity',result.convexity,'년²'],['YTM DV01',result.dv01_per100,'액면 100당 / bp'],['보유 DV01',result.dv01_position,result.currency+' / bp'],
 ['보유 평가액',result.position_value,result.currency],['+1bp 실제 손익',result.pnl_up_1bp,result.currency],['충격 후 Dirty 가격',result.shocked_dirty,'액면 100당'],[result.shock_bp+'bp 실제 손익',result.shock_pnl,result.currency]
 ].map(([label,v,unit])=><tr key={String(label)}><td>{label}</td><td>{fmt(v as number|null,6)}</td><td>{unit}</td></tr>)}</tbody></table>
 <p className="table-note">{result.profile} · {result.day_count} · {result.compounding} · {result.calendar} · {result.entitlement}</p></>:<p className="empty">결제일과 가격 또는 수익률을 입력하고 계산하세요.</p>}</section>
 <aside>{bond&&<TermsPanel bond={bond}/>}</aside></div>
 {result&&<section className="panel cashflows"><div className="panel-heading"><h2>미래 현금흐름</h2><span className="unit">{result.flows.length}회 · 액면 100당 {result.currency}</span></div><div className="table-wrap"><table><thead><tr>{['기산일','이자 종료일','지급일','쿠폰','원금','총 지급액','할인계수','현재가치'].map(h=><th key={h}>{h}</th>)}</tr></thead><tbody>{result.flows.map(f=><tr key={f.payment}><td>{f.start}</td><td>{f.end}</td><td>{f.payment}</td><td>{fmt(f.coupon)}</td><td>{fmt(f.principal)}</td><td>{fmt(f.amount)}</td><td>{fmt(f.discount_factor,7)}</td><td>{fmt(f.pv,6)}</td></tr>)}</tbody></table></div></section>}
 </Workspace>;
}
