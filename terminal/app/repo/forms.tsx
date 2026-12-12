'use client';
import {useState,type FormEvent} from 'react';
import {fmt} from '../bonds/workspace';
import {Panel,Grid} from '../curves/lab';

export type Allocation={version_id:number;lot:number|null;face:string;dirty:string;haircut_pct:string;fx:string|null;currency?:string};
export type Repo={seq:number;closed:boolean;pending:string;cash_margin:string;collateral:Allocation[];terms:{end:string;day:string;direction:string;currency:string;counterparty:string;principal:string;rate_pct:string;basis:string}};
export type Lot={buy:number;version_id:number;available:string;face:string;name:string;currency:string};
export type Submit=(path:string,payload:object,post?:boolean)=>Promise<any>;
export const val=(f:FormData,k:string)=>String(f.get(k)??'');
export const num=(v:string|number|null|undefined)=>v==null?'—':fmt(v,2);
export function Field({name,label,initial='',type='number',required=true}:{name:string;label:string;initial?:string;type?:string;required?:boolean}){
 return <label>{label}<input name={name} type={type} step={type==='number'?'any':undefined} defaultValue={initial} required={required}/></label>
}

export function Ticket({day,lots,contracts,submit,busy,bonds}:{day:string;lots:Lot[];contracts:Repo[];submit:Submit;busy:boolean;bonds:{version_id:number;name:string;currency:string}[]}){
 const active=contracts.filter(c=>!c.closed);
 const [target,setTarget]=useState(''),[direction,setDirection]=useState('borrow'),[count,setCount]=useState(1);
 const [quote,setQuote]=useState<{signature:string;interest:string;redemption:string;opening_cash:string;net_income:string|null}|null>(null);
 const changing=active.find(r=>String(r.seq)===target);
 const dir=changing?.terms.direction||direction;
 async function send(e:FormEvent<HTMLFormElement>){
  e.preventDefault();const f=new FormData(e.currentTarget);
  const collateral=Array.from({length:count},(_,i)=>{
   const id=Number(val(f,'asset'+i)),lot=dir==='borrow'?lots.find(l=>l.buy===id):null;
   return {version_id:lot?.version_id??id,lot:lot?.buy??null,face:val(f,'face'+i),dirty:val(f,'dirty'+i),haircut_pct:val(f,'haircut'+i),fx:val(f,'fx'+i)||null};
  });
  const shared={day,collateral,reference:val(f,'reference'),snapshot_id:val(f,'snapshot_id')||null};
  if(changing){await submit('/allocations',{...shared,repo_seq:changing.seq},true);return}
  const body={...shared,end:val(f,'end'),direction,currency:val(f,'currency'),principal:val(f,'principal'),rate_pct:val(f,'rate'),basis:val(f,'basis'),counterparty:val(f,'counterparty'),threshold:val(f,'threshold'),mta:val(f,'mta'),asset_principal:val(f,'asset_principal')||null,asset_rate:val(f,'asset_rate')||null};
  const signature=JSON.stringify(body);
  if(quote?.signature===signature){await submit('',body,true);return}
  const data=await submit('/preview',body);if(data)setQuote({...data,signature})
 }
 return <Panel title="약정 · 담보 배정" unit="단가 / 액면 100"><form className="pt-fields" onChange={()=>setQuote(null)} onSubmit={send}>
 <label className="pt-wide">작업<select value={target} onChange={e=>setTarget(e.target.value)}><option value="">신규 약정</option>{active.map(r=><option value={r.seq} key={r.seq}>#{r.seq} {r.terms.counterparty} · 담보 전체 대체</option>)}</select></label>
 {!changing&&<><label>거래 방향<select value={direction} onChange={e=>setDirection(e.target.value)}><option value="borrow">RP · 현금 차입</option><option value="lend">역RP · 현금 대여</option></select></label><label>계약 통화<select name="currency"><option>KRW</option><option>USD</option></select></label>
 <Field name="counterparty" label="상대방" type="text"/><Field name="end" label="환매일" type="date"/>
 <Field name="principal" label="약정 원금"/><Field name="rate" label="약정 연금리 (%)"/><label>일수 기준<select name="basis"><option>ACT/365F</option><option>ACT/360</option></select></label>
 <Field name="threshold" label="마진 임계액" initial="0"/><Field name="mta" label="최소이체액 (MTA)" initial="0"/>
 {dir==='borrow'&&<><Field name="asset_principal" label="비교 운용원금 (선택)" required={false}/><Field name="asset_rate" label="비교 운용 연금리 (%)" required={false}/></>}</>}
 {Array.from({length:count},(_,i)=><fieldset className="pt-wide" key={i}><legend>담보 {i+1}</legend><div className="pt-fields">
 {dir==='borrow'?<label className="pt-wide">결제 매수 lot<select required name={'asset'+i}>{lots.map(l=><option key={l.buy} value={l.buy}>#{l.buy} {l.name} · {l.currency} · lot 잔여 {num(l.face)}</option>)}</select></label>:<label className="pt-wide">수취 종목 버전<input required type="number" name={'asset'+i} list="repo-terms"/><datalist id={i===0?'repo-terms':undefined}>{bonds.map(b=><option key={b.version_id} value={b.version_id}>{b.name} · {b.currency}</option>)}</datalist></label>}
 <Field name={'face'+i} label="배정 액면"/><Field name={'dirty'+i} label="기준일 Dirty 단가"/><Field name={'haircut'+i} label="헤어컷 (%)" initial="3"/><Field name={'fx'+i} label="담보통화 1당 계약통화" required={false}/></div></fieldset>)}
 <button type="button" onClick={()=>setCount(count+1)}>담보 추가</button>{count>1&&<button type="button" onClick={()=>setCount(count-1)}>마지막 행 제거</button>}
 <Field name="reference" label="적격성·가격·환율 근거" type="text"/><Field name="snapshot_id" label="당일 스냅숏 ID (선택)" type="text" required={false}/>
 {quote&&<p className="pt-note pt-wide">개시 현금 {num(quote.opening_cash)} · 약정 이자 {num(quote.interest)} · 환매액 {num(quote.redemption)}{quote.net_income!=null?' · 순조달 후 손익 '+num(quote.net_income):''}</p>}
 <button className="primary pt-wide" disabled={busy}>{changing?'담보 대체 확정':quote?'약정 확정':'현금흐름 미리보기'}</button></form></Panel>
}

export function Margins({active,day,submit,busy}:{active:Repo[];day:string;submit:Submit;busy:boolean}){
 return <Panel title="현금마진 전표" unit={day}><form className="pt-fields" onSubmit={async e=>{e.preventDefault();const f=new FormData(e.currentTarget);await submit('/margins',{day,repo_seq:Number(val(f,'repo')),action:val(f,'action'),amount:val(f,'amount'),reference:val(f,'reference')},true)}}>
 <label>약정<select required name="repo">{active.map(r=><option key={r.seq} value={r.seq}>#{r.seq} {r.terms.counterparty} · {r.terms.currency}</option>)}</select></label>
 <label>처리<select name="action"><option value="notice">콜 통지</option><option value="settle">콜 현금결제</option><option value="return">결제 마진 반환</option></select></label>
 <Field name="amount" label="금액 (계약 통화)"/><Field name="reference" label="전표 근거" type="text"/><button disabled={busy||!active.length}>마진 기록</button></form></Panel>
}

type Funding={first_shortage:string|null;rows:{day:string;opening:string;inflow:string;outflow:string;rollover:string;roll_repayment:string;closing:string;shortage:string;refs:string[]}[]};
type Simulation={funding:Funding|null;currency:string;reason:string|null;margins:{seq:number;collateral:{version_id:number;market:string|null;effective:string|null}[];exposure:string;effective:string|null;shortfall:string|null;call:string|null;additional_market:string|null;pending:string;settled:string;rollover:string|null}[]};
export function FundingForm({day,active,submit,busy}:{day:string;active:Repo[];submit:Submit;busy:boolean}){
 const [result,setResult]=useState<Simulation|null>(null);
 const assets=[...new Set(active.flatMap(r=>r.collateral.map(a=>a.version_id)))];
 async function run(e:FormEvent<HTMLFormElement>){
  e.preventDefault();const f=new FormData(e.currentTarget);
  const values=(items:(string|number)[],prefix:string)=>Object.fromEntries(items.filter(k=>val(f,prefix+k)).map(k=>[k,val(f,prefix+k)]));
  setResult(await submit('/stress',{day,currency:val(f,'currency'),horizon:Number(val(f,'horizon')),rollover_pct:val(f,'roll'),floor:val(f,'floor'),opening:val(f,'opening')||null,
   price_pct:val(f,'price'),haircut_pp:val(f,'hair'),rate_bp:val(f,'bp'),new_haircut:val(f,'newhair'),marks:values(assets,'mark'),fx:values(['KRW','USD'],'fx')}))
 }
 return <div className="pt-stack"><Panel title="마진 · 만기자금 시나리오" unit={day}><form className="pt-fields" onSubmit={run} onChange={()=>setResult(null)}>
 <label>자금 통화<select name="currency"><option>KRW</option><option>USD</option></select></label><Field name="horizon" label="전망 일수" initial="30"/>
 <Field name="floor" label="최소 현금 잔액" initial="0"/><Field name="opening" label="기초현금 가정 (공란은 장부)" required={false}/>
 <Field name="roll" label="차환율 (%)" initial="0"/><Field name="bp" label="차환금리 변화 (bp)" initial="0"/>
 <Field name="price" label="담보가격 변화 (%)" initial="0"/><Field name="hair" label="기존 헤어컷 변화 (%p)" initial="0"/>
 <Field name="newhair" label="추가 담보의 헤어컷 (%)" initial="3"/>
 {assets.map(v=><Field key={v} name={'mark'+v} label={'v'+v+' 당일 Dirty / 100'} required={false}/>)}
 {['KRW','USD'].map(c=><Field key={c} name={'fx'+c} label={c+' 1당 자금 통화 환율'} required={false}/>)}
 <button disabled={busy} className="primary pt-wide">마진 및 자금표 계산</button></form></Panel>
 {result&&<><Panel title="약정별 마진" unit={result.currency}><Grid headers={['약정','노출액','유효담보','현금등가 부족','콜 금액','추가 담보 시가','미결제 콜','결제 마진','차환']} rows={result.margins.map(r=>[r.seq,...[r.exposure,r.effective,r.shortfall,r.call,r.additional_market,r.pending,r.settled,r.rollover].map(num)])}/></Panel>
 <Panel title="담보별 스트레스 평가" unit={result.currency}><Grid headers={['약정','종목 조건 버전','환산 시가','헤어컷 적용 후','평가 상태']} rows={result.margins.flatMap(r=>r.collateral.map(a=>[r.seq,a.version_id,num(a.market),num(a.effective),a.market==null?'당일 단가·환율 확인':'평가']))}/></Panel>
 <Panel title="일별 만기자금"  unit={result.currency}><p className="pt-note">{result.reason||('최초 부족일 '+(result.funding?.first_shortage||'없음'))}</p>
 {result.funding&&<Grid headers={['일자','기초','확정 유입','확정 유출','신규 차환','차환 상환','기말','부족액','근거 전표']} rows={result.funding.rows.map(r=>[r.day,...[r.opening,r.inflow,r.outflow,r.rollover,r.roll_repayment,r.closing,r.shortage].map(num),r.refs.join(', ')])}/>}</Panel></>}</div>
}
