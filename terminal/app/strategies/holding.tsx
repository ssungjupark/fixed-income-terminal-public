import {useEffect,useState} from 'react';
import {Workspace,api,fmt} from '../bonds/workspace';
import {Panel,Grid} from '../curves/lab';

type Result={
 currency:string;settlement:string;horizon:string;maturity:string;profile:string;
 base:number;ytm_pct:number;fixed_end:number;shocked_end:number;cash:number;
 carry:number;shock:number;funding:number;cost:number;pnl:number;return_pct:number;position_pnl:number;
 receipts:{payment:string;coupon:number;principal:number;reinvestment:number}[];
};

export default function Holding({params}:{params:URLSearchParams}){
 const bond=params.get('selected')!;
 const back=new URLSearchParams(params);
 back.delete('method');
 const [fields,setFields]=useState({
  months:'12',horizon:'',shock_bp:params.get('shock')||'0',funding_pct:'0',reinvest_pct:'0',cost:'0'
 });
 const [result,setResult]=useState<Result|null>(null);
 const [error,setError]=useState('');
 const [busy,setBusy]=useState(false);
 const labels={months:'보유기간 (개월)',horizon:'또는 종료일',shock_bp:'기말 YTM 충격 (bp)',
  funding_pct:'조달 연금리 (%)',reinvest_pct:'재투자 연금리 (%)',cost:'비용 / 액면 100'};
 async function run(){
  setBusy(true);setError('');setResult(null);
  try{
   const value=await api('/analytics/holding',{
    bond_id:bond,version_id:Number(params.get('version')),settlement:params.get('settlement'),
    input_kind:params.get('kind'),value:Number(params.get('value')),face:Number(params.get('face')),
    months:fields.horizon?12:Number(fields.months),horizon:fields.horizon||null,shock_bp:Number(fields.shock_bp),
    funding_pct:Number(fields.funding_pct),reinvest_pct:Number(fields.reinvest_pct),cost:Number(fields.cost)
   });
   setResult(value);
  }catch(e){setError((e as Error).message);}finally{setBusy(false);}
 }
 useEffect(()=>{void run();},[]);
 return <Workspace title="운용 전략" sub="Holding Period" screen="STR" params={back}>
  <div className="bond-toolbar"><a className="button" href={'/bonds/'+encodeURIComponent(bond)+'/analytics?'+back}>← 채권 계산</a>
   <strong>{bond} · v{params.get('version')}</strong><span>{params.get('namespace')==='synthetic'?'합성 검산':'실제 발행조건'} · 결제일 {params.get('settlement')}</span>
   <a className="button" href={'/strategies?'+back}>커브 전략 · 백테스트 →</a>
  </div>
  <Panel title="YTM 보유손익 분석" unit="세전 · 액면 100당">
   <form className="curve-tools" onSubmit={e=>{e.preventDefault();void run()}}>
    {(Object.keys(labels) as (keyof typeof labels)[]).map(k=><label key={k}>{labels[k]}
     <input disabled={busy||k==='months'&&!!fields.horizon} required={k!=='horizon'} type={k==='horizon'?'date':'number'}
      step={k==='months'?1:'any'} min={k==='months'?1:undefined} value={fields[k]}
      onChange={e=>{setResult(null);setError('');setFields({...fields,[k]:e.target.value});}}/></label>)}
    <button className="primary" disabled={busy}>보유손익 계산</button>
   </form>
   <p className="table-note">결제일 YTM을 고정한 캐리와 기말 YTM 충격을 분리합니다. 조달은 시작 Dirty 가격 전액, 재투자는 수취일 이후 ACT/365 단리입니다. 보유기간이 만기를 넘으면 만기일에 상환합니다.</p>
  </Panel>
  {busy&&<p role="status">발행조건으로 현금흐름을 계산하고 있습니다…</p>}
  {error&&<p role="alert" className="alert error">{error}</p>}
  {result&&<div className="curve-layout">
   <Panel title="보유기간 손익" unit={result.settlement+' → '+result.horizon}>
    <div className="curve-metrics">
     <span>보유 손익 · {result.currency}<b>{fmt(result.position_pnl,4)}</b></span>
     <span>순수익률<b>{fmt(result.return_pct,5)}%</b></span><span>시작 YTM<b>{fmt(result.ytm_pct,5)}%</b></span>
    </div>
    <Grid headers={['항목','액면 100당']} rows={Object.entries({
     '시작 Dirty':result.base,'YTM 고정 종료가':result.fixed_end,'충격 후 종료가':result.shocked_end,
     '수취·재투자 현금':result.cash,'캐리':result.carry,'기말 금리 충격 손익':result.shock,
     '조달비용':result.funding,'거래비용':result.cost,'순손익':result.pnl
    }).map(([k,v])=>[k,fmt(v,6)])}/>
   </Panel>
   <Panel title="기간 중 지급 내역" unit={result.currency+' / 액면 100'}>
    {result.receipts.length?<Grid headers={['지급일','쿠폰','원금','재투자 이자']}
     rows={result.receipts.map(r=>[r.payment,fmt(r.coupon,6),fmt(r.principal),fmt(r.reinvestment,6)])}/>:
     <p className="empty">보유기간 중 지급일이 없습니다.</p>}
    <p className="table-note">{result.profile} · 보유 액면 {params.get('face')} {result.currency} · 결제일 지급 제외, 종료일 지급 포함</p>
   </Panel>
  </div>}
 </Workspace>;
}
