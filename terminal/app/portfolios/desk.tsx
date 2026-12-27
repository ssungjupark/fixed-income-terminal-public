'use client';
import {useEffect,useRef,useState } from 'react';
import {Tickets} from '../rv/book';
import {Workspace,api,fmt,today} from '../bonds/workspace';
import {Panel,Grid} from '../curves/lab';
import type {BondTerm} from '../../lib/contracts';
import {ClosingForm} from './close-form';
import './portfolio.css';

type Book={id:string;name:string;base_ccy:string;namespace:string;version:number};
type CashRow={day:string;ref:string;currency:string;amount:string;account?:string};
type Pos={bond_id:string;name:string;version_id:number;currency:string;face:string;free:string;settled:string;pledged:string;cost:string;maturity:string;value?:string;dirty?:string;price_source?:string;dv01?:string;reason?:string;stress?:string;kr01?:{years:number;amount:string}[]};
type Events={seq:number;kind:string;day:string;body:Record<string,string>;reversal_of:number|null};
type Match={sale:string;buy:number;face:string;cost:string;version_id:number};
export type Ledger={portfolio:Book;revision:number;day:string;balances:Record<string,Record<string,string>>;positions:Pos[];events:Events[];matches:Match[];journal:CashRow[];cash_schedule:CashRow[];closes:{id:string;day:string;revision:number}[]};
export type Close={id:string;day:string;base_ccy:string;revision:number;status:string;nav:string|null;period_pnl:string|null;twr_pct:string|null;period_return_pct:string|null;excess_pp:string|null;cumulative_excess_pp:string|null;performance_reason:string;coverage:{priced:number;held:number};totals:Record<string,Record<string,string|null>>;positions:Pos[];journal:CashRow[];matches:Match[];exposures:{currency:string;maturity:string;rating:string;face:string;value:string|null}[];attribution:Record<string,string>|null;scenario_id:string|null};
export type Mark={price:string;ai:string;basis:string;day:string;reference:string};
export const n=(v:number|string|null|undefined,d=2)=>fmt(v??null,d);
export const labels:Record<string,string>={cash:'현금',book:'채권 원가',payable:'결제 미지급',receivable:'결제 미수',capital:'외부 자금',interest:'이자',realized:'실현손익',unrealized:'미실현손익',fees:'수수료',coupon_due:'쿠폰 미수',repo_debt:'RP 차입부채',repo_loan:'역RP 대여채권',repo_margin:'현금마진',coupon_pass:'대체지급 미지급',fx:'환산손익',residual:'대사 차이'};
const kinds:Record<string,string>={repo:'RP 약정',repo_margin:'현금마진',repo_replace:'담보 대체',cash:'입출금',trade:'거래',reserve:'담보 예약',reverse:'취소',amend:'정정'};
export function Input({title,value,onChange,type='text',required=false}:{title:string;value:string;onChange:(v:string)=>void;type?:string;required?:boolean}){
 return <label>{title}<input type={type} step={type==='number'?'any':undefined} required={required} value={value} onChange={e=>onChange(e.target.value)}/></label>
}
export function Select({title,value,onChange,options}:{title:string;value:string;onChange:(v:string)=>void;options:string[][]}){
 return <label>{title}<select value={value} onChange={e=>onChange(e.target.value)}>{options.map(([v,label])=><option key={v} value={v}>{label}</option>)}</select></label>
}
export function Rows({headers,rows,empty='해당 내역이 없습니다.'}:{headers:string[];rows:(string|number)[][];empty?:string}){
 return rows.length?<Grid headers={headers} rows={rows}/>:<p className="pt-note">{empty}</p>
}
const ccys=[['KRW','KRW'],['USD','USD']];
export function Portfolios({id}:{id?:string}){
 const [params,setParams]=useState<URLSearchParams|null>(null),[books,setBooks]=useState<Book[]>([]),[name,setName]=useState(''),[ns,setNs]=useState('actual'),[ccy,setCcy]=useState('KRW'),[error,setError]=useState(''),[busy,setBusy]=useState(false);
 useEffect(()=>{const p=new URLSearchParams(location.search);setParams(p);if(p.get('bond_ccy')==='USD')setCcy('USD');setNs(p.get('namespace')==='synthetic'?'synthetic':'actual');if(!id)api('/portfolios').then(setBooks).catch(e=>setError(e.message));},[id]);
 const p=params||new URLSearchParams();
 return <Workspace title="모의 장부" sub="Portfolio" screen="PTF" params={p}>{error&&<p role="alert" className="alert error">{error}</p>}
 <Tickets id={id}/>
 {id?(params&&<BookDesk key={id} id={id} p={params}/>):<div className="pt-grid"><Panel title="내 장부" unit="개인 모드"><div className="pt-links">{books.map(b=><a key={b.id} href={'/portfolios/'+b.id+'?'+p}><b>{b.name}</b><small>{b.namespace==='actual'?'실종목':'합성 검산'} · {b.base_ccy} · v{b.version} →</small></a>)}</div>{!books.length&&<p className="pt-note">새 장부를 만들고 기초 현금을 입력하세요.</p>}</Panel><Panel title="새 장부"><form className="pt-fields" onSubmit={async e=>{e.preventDefault();setBusy(true);try{const b=await api('/portfolios',{name,base_ccy:ccy,namespace:ns});window.dispatchEvent(new CustomEvent('terminal-navigate',{detail:'/portfolios/'+b.id+'?'+p}))}catch(err){setError((err as Error).message);setBusy(false)}}}>
 <Input title="장부명" required value={name} onChange={setName}/><Select title="기준통화" value={ccy} onChange={setCcy} options={ccys}/><Select title="종목 구분" value={ns} onChange={setNs} options={[['actual','실제 발행조건 · 모의 거래'],['synthetic','합성 검산']]}/><button disabled={busy} className="primary">장부 만들기</button></form></Panel></div>}
 </Workspace>
}

function BookDesk({id,p}:{id:string;p:URLSearchParams}){
 const endpoint='/portfolios/'+id;
 const [day,setDay]=useState(p.get('book_day')||p.get('settlement')||p.get('curve_day')||p.get('as_of')||today()),[book,setBook]=useState<Ledger|null>(null),[tab,setTab]=useState(p.get('tab')==='close'?'일마감·위험':'보유·거래');
 const [frozen,setFrozen]=useState<Close|null>(null),[error,setError]=useState(''),[notice,setNotice]=useState(''),[busy,setBusy]=useState(false),[counter,refresh]=useState(0);
 const keys=useRef(new Map<string,string>());
 useEffect(()=>{let live=true;setBook(null);setFrozen(null);setError('');api(endpoint+'?day='+day).then(r=>{if(live){setBook(r);setCurrency(r.portfolio.base_ccy)}}).catch(e=>{if(live)setError(e.message)});return()=>{live=false}},[endpoint,day,counter]);
 async function job(action:()=>Promise<void>){setBusy(true);setError('');setNotice('');try{await action()}catch(e){setError((e as Error).message)}finally{setBusy(false)}}
 async function send(path:string,payload:unknown){
  const sig=path+JSON.stringify(payload);if(!keys.current.has(sig))keys.current.set(sig,crypto.randomUUID());
  const r=await api(endpoint+path,payload,keys.current.get(sig));keys.current.delete(sig);setNotice('전표 #'+r.seq+' 기록 · 장부 v'+r.version);refresh(v=>v+1);
 }
 const [cash,setCash]=useState(''),[currency,setCurrency]=useState('KRW'),[target,setTarget]=useState(''),[reason,setReason]=useState('');
 return <><div className="pt-toolbar"><div className="pt-name"><a href={'/portfolios?'+p}>← 장부 목록</a><h2>{book?.portfolio.name||'장부 조회'}</h2></div><span className="badge">{book?.portfolio.namespace==='synthetic'?'합성 검산':'실종목 모의 운용'} · {book?.portfolio.base_ccy}</span><a className="button" href={'/repo?'+new URLSearchParams({...Object.fromEntries(p),portfolio:id,book_day:day})}>RP 데스크 →</a><label>장부 기준일<input type="date" value={day} disabled={busy} onChange={e=>{if(e.target.value)setDay(e.target.value)}}/></label></div>
 <nav className="pt-tabs" aria-label="장부 보기">{['보유·거래','전표·FIFO','현금흐름','일마감·위험'].map(t=><button key={t} aria-pressed={tab===t} onClick={()=>setTab(t)}>{t}</button>)}</nav>
 {error&&<p role="alert" className="alert error">{error}</p>}{notice&&<p role="status">{notice}</p>}
 {book&&<fieldset disabled={busy} style={{border:0,padding:0,margin:0,minWidth:0}}>
 {tab==='보유·거래'&&<div className="pt-grid"><div className="pt-stack"><Panel title="기준일 보유종목" unit={'장부 v'+book.revision}><Rows headers={['종목 · 버전','통화','경제적 액면','결제 액면','매도 가능','담보 배정','clean 원가']} rows={book.positions.map(v=>[v.name+' · v'+v.version_id,v.currency,n(v.face),n(v.settled),n(v.free),n(v.pledged),n(v.cost)])}/></Panel>
 <Panel title="통화별 원장 잔액"><Rows headers={['통화','현금','미수','미지급 (대변 잔액)','채권 원가']} rows={Object.entries(book.balances).map(([c,a])=>[c,n(a.cash||0),n(a.receivable||0),n(a.payable||0),n(a.book||0)])}/></Panel>
 <Panel title="외부 현금 입출금"><form className="pt-fields" onSubmit={e=>{e.preventDefault();void job(()=>send('/cashflows',{day,currency,amount:cash}))}}><Select title="통화" value={currency} onChange={setCurrency} options={ccys}/><Input title="금액 · 출금은 음수" type="number" value={cash} onChange={setCash} required/><button className="pt-wide">입출금 기록</button></form></Panel></div>
 <TradeForm key={day+'-'+book.revision} book={book} p={p} send={send} job={job} endpoint={endpoint}/></div>}
 {tab==='전표·FIFO'&&<div className="pt-stack"><Panel title="입력·정정 이력" unit="입력 버전 순"><Rows headers={['전표','종류','효력일','종목/통화','수량/금액','원전표','근거·사유']} rows={book.events.map(e=>[e.seq,kinds[e.kind],e.day,e.body.bond_id||e.body.currency||'—',e.body.face||e.body.amount||e.body.principal||'—',e.reversal_of??'—',e.body.reason||e.body.reference||'—'])}/></Panel>
 <div className="pt-grid"><Panel title="복식 전표" unit="차변 + / 대변 −"><Rows headers={['일자','발생 근거','통화','계정','금액']} rows={book.journal.map(j=>[j.day,j.ref,j.currency,labels[j.account!]||j.account!,n(j.amount)])}/></Panel><div className="pt-stack"><Panel title="FIFO 매칭"><Rows headers={['매도/상환','매수 전표','액면','clean 원가']} rows={book.matches.map(m=>[m.sale,m.buy,n(m.face),n(m.cost)])}/></Panel><Panel title="연결 취소 전표"><form className="pt-fields" onSubmit={e=>{e.preventDefault();void job(()=>send('/trades/'+target+'/reversals',{reason}))}}><Input title="원전표 번호" type="number" value={target} onChange={setTarget} required/><Input title="취소 사유" value={reason} onChange={setReason} required/><button className="pt-wide">반대 전표 기록</button></form></Panel></div></div></div>}
 {tab==='현금흐름'&&<Panel title="예정 결제·이표·상환" unit={'기준일 '+day+' 이후'}><Rows headers={['예정일','거래/권리 근거','통화','현금 변동']} rows={book.cash_schedule.map(j=>[j.day,j.ref,j.currency,n(j.amount)])}/></Panel>}
 {tab==='일마감·위험'&&<ClosingForm book={book} p={p} endpoint={endpoint} job={job} frozen={frozen} setFrozen={setFrozen}/>}
 </fieldset>}</>
}

export type Job=(f:()=>Promise<void>)=>Promise<void>;
type Send=(path:string,body:unknown)=>Promise<void>;
function TradeForm({book,p,send,job,endpoint}:{book:Ledger;p:URLSearchParams;send:Send;job:Job;endpoint:string}){
 const [bonds,setBonds]=useState<BondTerm[]>([]),[version,setVersion]=useState(p.get('version')||''),[side,setSide]=useState('buy'),[settle,setSettle]=useState(book.day),[basis,setBasis]=useState('clean'),[face,setFace]=useState('100'),[price,setPrice]=useState(''),[ai,setAi]=useState('0'),[fee,setFee]=useState('0'),[ref,setRef]=useState(''),[change,setChange]=useState(''),[reason,setReason]=useState(''),[err,setErr]=useState('');
 const [preview,setPreview]=useState<{sig:string;cash_change:string;currency:string;fee:string}|null>(null);
 useEffect(()=>{let active=true;async function fetchTerms(){const r=await api('/bonds?namespace='+book.portfolio.namespace+'&limit=100&as_of='+book.day);let rows:BondTerm[]=r.rows;
 if(p.get('selected')&&p.get('version')&&!rows.some(b=>String(b.version_id)===p.get('version'))){const pinned:BondTerm=await api('/bonds/'+encodeURIComponent(p.get('selected')!)+'?version_id='+p.get('version'));if(pinned.namespace===book.portfolio.namespace)rows=[pinned,...rows]}
 if(active){setBonds(rows);setVersion(v=>rows.some(b=>String(b.version_id)===v)?v:String(rows[0]?.version_id||''))}}
 fetchTerms().catch(e=>{if(active)setErr(e.message)});return()=>{active=false}},[book,p]);
 const bond=bonds.find(b=>String(b.version_id)===version);
 const fromPrice=p.get('ticket')==='price'&&bond&&bond.bond_id===p.get('selected')&&
  String(bond.version_id)===p.get('version')&&settle===p.get('settlement')&&p.has('value');
 async function applyPrice(){
  if(!fromPrice)return;
  const result=await api('/analytics/price',{bond_id:bond.bond_id,version_id:bond.version_id,settlement:settle,
   input_kind:p.get('kind'),value:Number(p.get('value')),face:Number(p.get('face')),shock_bp:0});
  setBasis('clean');setPrice(result.clean.toFixed(8));setAi(result.accrued.toFixed(8));
  setFace(String(Math.abs(result.face)));setSide(result.face<0?'sell':'buy');
  setRef('연구가격 · YTM '+result.ytm_pct.toFixed(6)+'% · '+settle);setPreview(null);
 }
 function clearQuote(){
  setPrice('');setAi('');setRef('');setPreview(null);
 }
 const payload={day:book.day,settle,bond_id:bond?.bond_id,version_id:Number(version),side,face,price,ai,fee,basis,reference:ref};const sig=JSON.stringify(payload);
 return <Panel title="모의 거래 티켓" unit="가격·경과이자 / 액면 100"><form className="pt-fields" onSubmit={e=>{e.preventDefault();void job(async()=>{if(change){await send('/trades/'+change+'/corrections',{...payload,reason});return}
 if(preview?.sig===sig){await send('/trades',payload);return}const r=await api(endpoint+'/trades/preview',payload);setPreview({...r,sig})})}}>
 <div className="pt-wide"><Select title="종목 · 조건 버전" value={version} onChange={v=>{clearQuote();setVersion(v)}} options={bonds.map(b=>[String(b.version_id),b.name+' · '+b.bond_id+' · v'+b.version_id])}/></div>
 {fromPrice&&<button type="button" className="pt-wide" onClick={()=>void job(applyPrice)}>채권 계산값 적용 · 가격, 경과이자, 액면</button>}
 <Select title="방향"  value={side} onChange={setSide} options={[['buy','매수'],['sell','매도']]}/><Input title="결제일" type="date" value={settle} onChange={v=>{clearQuote();setSettle(v)}} required/>
 <Input title="거래 액면" type="number" value={face} onChange={setFace} required/><Select title="단가 기준" value={basis} onChange={setBasis} options={[['clean','Clean'],['dirty','Dirty']]}/>
 <Input title="거래 가격" type="number" value={price} onChange={setPrice} required/><Input title="경과이자" type="number" value={ai} onChange={setAi} required/>
 <Input title="수수료 · 거래 통화" type="number" value={fee} onChange={setFee} required/><Input title="가격 근거" value={ref} onChange={setRef} required/>
 <details className="pt-wide"><summary>기존 거래 정정</summary><Input title="정정할 전표 번호" type="number" value={change} onChange={setChange}/><Input title="정정 사유" value={reason} onChange={setReason} required={!!change}/></details>
 {err&&<p role="alert">{err}</p>}{preview?.sig===sig&&!change&&<p className="pt-wide">결제 현금 {n(preview.cash_change)} {preview.currency} · 수수료 {n(preview.fee)}</p>}
 <button disabled={!bond} className="primary pt-wide">{change?'정정 전표 기록':preview?.sig===sig?'거래 확정':'결제액 미리보기'}</button></form></Panel>
}
