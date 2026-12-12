'use client';
import {useEffect,useState,useRef,type FormEvent} from 'react';
import {Workspace,api,today} from '../bonds/workspace';
import {Panel,Grid} from '../curves/lab';
import {Field,Ticket,FundingForm,Margins,num,val,type Lot,type Repo} from './forms';
import '../portfolios/portfolio.css';

const sampleFields=[
 ['principal','조달 원금','100000000'],['rate_pct','조달 연금리 (%)','3.65'],['days','약정 일수','7'],
 ['market','측정 시점 담보 시가','102000000'],['haircut_pct','헤어컷 (%)','3'],['threshold','마진 임계액','0'],
 ['mta','최소이체액','0'],['asset_principal','운용 원금','102000000'],['asset_rate','운용 연금리 (%)','4'],['opening','환매일 기초현금','20000000']
];
type Sample={interest:string;redemption:string;effective:string;shortfall:string;call:string;additional_market:string;net_income:string;cases:{pct:number;closing:string;shortage:string}[]};
function Example(){
 const [s,setS]=useState<Sample|null>(null),[error,setError]=useState('');
 useEffect(()=>{let active=true;api('/repo/example',{}).then(r=>{if(active)setS(r)}).catch(e=>{if(active)setError(e.message)});return()=>{active=false}},[]);
 async function run(e:FormEvent<HTMLFormElement>){
  e.preventDefault();setError('');const f=new FormData(e.currentTarget);
  try{setS(await api('/repo/example',{...Object.fromEntries(f),days:Number(val(f,'days'))}))}catch(e){setError((e as Error).message)}
 }
 return <div className="pt-grid"><div className="pt-stack"><Panel title="환매 및 담보 부족" unit="합성 T07 · KRW">
 <div className="pt-results">{[['약정 이자',s?.interest],['환매대금',s?.redemption],['유효담보',s?.effective],['현금등가 부족',s?.shortfall],['콜 금액',s?.call],['추가 담보 시가',s?.additional_market],['순조달 후 운용손익',s?.net_income]].map(([k,v])=><div key={k}><small>{k}</small><strong>{num(v)}</strong></div>)}</div></Panel>
 <Panel title="차환별 만기일 현금" unit="합성 T13 · KRW">{s&&<Grid headers={['원금 차환율','기말 현금','부족액']} rows={s.cases.map(c=>[c.pct+'%',num(c.closing),num(c.shortage)])}/>}
 <p className="pt-note">지정한 비율로 차환 자금을 확보한다고 가정한 만기일 비교입니다. 장부 시나리오에서는 해제되는 담보의 유효가치까지 차환 한도에 적용합니다.</p></Panel></div>
 <Panel title="검산 조건" unit="장부 저장 없음"><form className="pt-fields" onSubmit={run} onChange={()=>setS(null)}>
 {sampleFields.map(([k,label,initial])=><Field key={k} name={k} label={label} initial={initial}/>)}<label>일수 기준<select name="basis"><option>ACT/365F</option><option>ACT/360</option></select></label><button className="primary">다시 계산</button>
 {error&&<p role="alert">{error}</p>}</form></Panel></div>
}

type Book={id:string;name:string;base_ccy:string;namespace:string};
type Term={version_id:number;name:string;currency:string};
type Desk={lots:Lot[];repos:Repo[];portfolio:Book};
export default function RepoPage(){
 const [params,setParams]=useState(new URLSearchParams()),[books,setBooks]=useState<Book[]>([]),[id,setId]=useState(''),[day,setDay]=useState(''),[tab,setTab]=useState('내 약정');
 const [desk,setDesk]=useState<Desk|null>(null),[terms,setTerms]=useState<Term[]>([]),[error,setError]=useState(''),[notice,setNotice]=useState(''),[busy,setBusy]=useState(false),[revision,setRevision]=useState(0);
 const keys=useRef(new Map<string,string>());
 useEffect(()=>{let live=true;const p=new URLSearchParams(location.search);setParams(p);setDay(p.get('book_day')||p.get('as_of')||today());
 api('/portfolios').then((r:Book[])=>{if(live){setBooks(r);setId(p.get('portfolio')||r[0]?.id||'')}}).catch(e=>{if(live)setError(e.message)});return()=>{live=false}},[]);
 useEffect(()=>{let live=true;setDesk(null);setTerms([]);if(!id||!day)return;
 api('/portfolios/'+id+'/repos?day='+day).then(async r=>{if(live)setDesk(r);const b=await api('/bonds?limit=100&namespace='+r.portfolio.namespace+'&as_of='+day);if(live)setTerms(b.rows)}).catch(e=>{if(live)setError(e.message)});return()=>{live=false}},[id,day,revision]);
 async function submit(path:string,payload:object,record=false){
  setBusy(true);setError('');setNotice('');const url='/portfolios/'+id+'/repos'+path, sig=url+JSON.stringify(payload);
  if(record&&!keys.current.has(sig))keys.current.set(sig,crypto.randomUUID());
  try{const r=await api(url,payload,record?keys.current.get(sig):undefined);if(record){keys.current.delete(sig);setNotice('전표 #'+r.seq+' 저장 · 장부 v'+r.version);setRevision(v=>v+1)}return r}
  catch(e){setError((e as Error).message);return null}finally{setBusy(false)}
 }
 const active=desk?.repos.filter(r=>!r.closed)||[];
 return <Workspace title="RP 데스크" sub="Repo Desk" screen="RPO" params={params}>
 <nav className="pt-tabs" aria-label="RP 업무">{['내 약정','담보·마진','만기자금','합성 검산','시장'].map(t=><button key={t} aria-pressed={tab===t} onClick={()=>setTab(t)}>{t}</button>)}</nav>
 {error&&<p role="alert" className="alert error">{error}</p>}{notice&&<p role="status">{notice}</p>}
 {tab==='합성 검산'?<Example/>:tab==='시장'?<Panel title="기관·고객 RP 시장" unit="예탁결제원"><p className="pt-note">REPO정보서비스의 운영 응답과 금액 단위를 검증한 뒤 거래액·일평균잔액·통화별 잔액을 표시합니다. 현재 미연결입니다.</p></Panel>:<>
 <div className="pt-toolbar"><label>개인 장부<select disabled={busy} value={id} onChange={e=>{setId(e.target.value);setNotice('');setError('')}}><option value="">장부 선택</option>{books.map(b=><option key={b.id} value={b.id}>{b.name} · {b.namespace==='synthetic'?'합성':'실종목'} · {b.base_ccy}</option>)}</select></label>
 <label>기준일<input disabled={busy} type="date" value={day} onChange={e=>{if(e.target.value)setDay(e.target.value)}}/></label>
 <a className="button" href={id?'/portfolios/'+id+'?book_day='+day:'/portfolios'}>{id?'선택 장부 열기':'새 장부 만들기'}</a></div>
 {!id&&<Panel title="장부 선택"><p className="pt-note">개인 장부에 기초현금과 채권 매수를 기록하면 결제된 매수 lot를 담보로 배정할 수 있습니다. 예제는 <button onClick={()=>setTab('합성 검산')}>합성 검산</button>에서 바로 실행하세요.</p></Panel>}
 {desk&&<div key={id+day+revision}>{tab==='만기자금'?<FundingForm day={day} active={active} submit={submit} busy={busy}/>:tab==='담보·마진'?<div className="pt-stack">
 <Panel title="약정별 담보" unit="배정일 입력 단가"><Grid headers={['약정','종목 버전','lot','액면','Dirty 단가','헤어컷 %','결제 마진','미결제 콜']} rows={active.flatMap(r=>r.collateral.map(c=>[r.seq,c.version_id,c.lot??'수취',num(c.face),num(c.dirty),num(c.haircut_pct),num(r.cash_margin),num(r.pending)]))}/></Panel>
 <Margins day={day} active={active} submit={submit} busy={busy}/></div>:<div className="pt-grid"><div className="pt-stack">
 <Panel title="약정 원장" unit={day}><Grid headers={['전표','상대방','방향','상태','통화','원금','금리 %','기산일','환매일']} rows={desk.repos.map(r=>[r.seq,r.terms.counterparty,r.terms.direction==='borrow'?'차입':'대여',r.closed?'환매':'진행',r.terms.currency,num(r.terms.principal),num(r.terms.rate_pct),r.terms.day,r.terms.end])}/></Panel>
 <Panel title="결제된 매수 lot"><Grid headers={['매수 전표','종목','통화','잔여 액면','RP 미배정 액면']} rows={desk.lots.map(l=>[l.buy,l.name,l.currency,num(l.face),num(l.available)])}/></Panel></div>
 <Ticket day={day} lots={desk.lots} contracts={desk.repos} submit={submit} busy={busy} bonds={terms}/></div>}</div>}</>}
 </Workspace>
}
