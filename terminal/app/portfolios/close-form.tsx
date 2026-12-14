'use client';
import {useState} from 'react';
import {api} from '../bonds/workspace';
import {Panel} from '../curves/lab';
import {Input,Select,Rows,n,labels,type Ledger,type Close,type Mark,type Job} from './desk';

export function ClosingForm({book,p,endpoint,job,frozen,setFrozen}:{book:Ledger;p:URLSearchParams;endpoint:string;job:Job;frozen:Close|null;setFrozen:(c:Close)=>void}){
 const [marks,setMarks]=useState<Record<number,Mark>>({}),[fx,setFx]=useState(''),[fxDay,setFxDay]=useState(book.day),[fxRef,setFxRef]=useState('');
 const [benchmark,setBenchmark]=useState(''),[level,setLevel]=useState(''),[benchCCY,setBenchCCY]=useState(book.portfolio.base_ccy);
 const matchesCurve=p.get('curve_market')!=='KR'&&p.get('curve_day')===book.day&&
  (p.get('curve_market')==='T06'?'synthetic':'actual')===book.portfolio.namespace;
 const [curve,setCurve]=useState(matchesCurve?p.get('curve')||'':'');
 const [scenario,setScenario]=useState(matchesCurve?p.get('scenario')||'':'');
 const [snap,setSnap]=useState(matchesCurve&&book.portfolio.namespace==='actual'?p.get('snapshot')||'':'');
 const [history,setHistory]=useState(book.closes);
 const base=book.portfolio.base_ccy, foreign=base==='KRW'?'USD':'KRW';
 const blank:Mark={day:book.day,basis:'clean',price:'',ai:'0',reference:''};
 function field(v:number,k:keyof Mark,x:string){setMarks(old=>({...old,[v]:{...blank,...old[v],[k]:x}}))}
 async function run(){
 const body={day:book.day,marks:Object.entries(marks).filter(([,m])=>m.price).map(([v,m])=>({...m,version_id:Number(v)})),fx:fx?[{currency:foreign,day:fxDay,reference:fxRef,rate:fx}]:[],benchmark:level?{name:benchmark,level,day:book.day,currency:benchCCY,basis:'total_return'}:null,curve_id:curve||null,scenario_id:scenario||null,snapshot_id:snap||null};
 const out:Close=await api(endpoint+'/valuations',body);setFrozen(out);
 setHistory(old=>[{id:out.id,day:out.day,revision:out.revision},...old.filter(x=>x.id!==out.id)]);
 }
 return <div className="pt-grid"><div className="pt-stack">{frozen?<><Panel title="일마감 평가" unit={frozen.day+' · 장부 v'+frozen.revision}><div className="pt-results">
 {Object.entries({'마감 상태':frozen.status==='complete'?'확정':'부분 평가',['NAV · '+frozen.base_ccy]:n(frozen.nav),'평가 종목':frozen.coverage.priced+' / '+frozen.coverage.held,'기간 손익':n(frozen.period_pnl),'누적 TWR %':n(frozen.twr_pct,4)}).map(([k,v])=><div key={k}><small>{k}</small><strong>{v}</strong></div>)}</div>
 <p className="pt-note">{frozen.performance_reason} · 기간 수익률 {n(frozen.period_return_pct,4)}% · 기간 초과수익 {n(frozen.excess_pp,4)}%p · 누적 초과수익 {n(frozen.cumulative_excess_pp,4)}%p</p></Panel>
 <Panel title="통화별 손익 대사"><Rows headers={['통화','자산','현금','미수','미지급','RP 차입','역RP 대여','마진(순액)','RP 경과이자(순액)','NAV','실현','미실현','이자','비용','대사 차이']} rows={Object.entries(frozen.totals).map(([c,t])=>[c,...['assets','cash','receivable','payable','repo_debt','repo_loan','repo_margin','repo_accrued','nav','realized','unrealized','interest','fees','reconciliation'].map(k=>n(t[k]))])}/>{frozen.attribution&&<Rows headers={['기간 손익 기여','기준통화']} rows={Object.entries(frozen.attribution).map(([k,v])=>[labels[k],n(v)])}/>}</Panel>
 <Panel title="보유·누락 자료" unit="각 종목의 통화"><Rows headers={['종목 · 버전','통화','액면','Dirty 평가액','근거 / 보류 사유']} rows={frozen.positions.map(v=>[v.name+' · v'+v.version_id,v.currency,n(v.face),n(v.value),v.reason||v.price_source||'—'])}/></Panel>
 <Panel title="만기·등급별 익스포저"><Rows headers={['통화','잔존만기','등급','액면','평가액']} rows={frozen.exposures.map(v=>[v.currency,v.maturity,v.rating,n(v.face),n(v.value)])}/></Panel>
 <Panel title="위험 및 스트레스" unit={frozen.scenario_id?'저장 시나리오':'기준 평가'}><Rows headers={['통화','YTM DV01 / bp','채권가중 듀레이션','NAV 기준 듀레이션','시나리오 손익']} rows={Object.entries(frozen.totals).map(([c,t])=>[c,n(t.dv01,6),n(t.bond_duration,4),n(t.nav_duration,4),n(t.stress)])}/>
 <Rows headers={['종목','통화','YTM DV01','시나리오 기여']} rows={frozen.positions.map(v=>[v.name,v.currency,n(v.dv01,6),n(v.stress)])}/>
 {frozen.positions.some(v=>v.kr01?.length)&&<details className="pt-note"><summary>종목별 노드 KR01</summary><Rows headers={['종목','통화','노드 (년)','KR01 / bp']} rows={frozen.positions.flatMap(v=>(v.kr01||[]).map(k=>[v.name,v.currency,k.years,n(k.amount,6)]))}/></details>}
 <p className="pt-note">마감 ID <code>{frozen.id}</code> · <a href={'/reports#'+frozen.id}>일마감 운용 보고서 열기 →</a></p></Panel></>:<Panel title="마감 결과"><p className="pt-note">오른쪽에서 기준일 평가를 실행하거나 저장된 마감을 선택하세요. 통화별 원장은 평가가와 환율이 빠진 경우에도 조회할 수 있습니다.</p></Panel>}
 <Panel title="저장된 마감"><div className="pt-links">{history.map(h=><button key={h.id} onClick={()=>void job(async()=>setFrozen(await api('/valuations/'+h.id)))}>{h.day} · 장부 v{h.revision}<code>{h.id.slice(0,12)} →</code></button>)}</div></Panel></div>
 <Panel title="일마감 입력" unit={book.day}><form className="pt-fields" onSubmit={e=>{e.preventDefault();void job(run)}}>
 {book.positions.filter(v=>Number(v.face)>0).map(v=>{const m=marks[v.version_id]||blank;return <fieldset className="pt-wide" key={v.version_id}><legend>{v.name} · v{v.version_id} · {v.currency}</legend><div className="pt-fields">
 <Select title="평가 단가 기준" value={m.basis} onChange={x=>field(v.version_id,'basis',x)} options={[['clean','Clean'],['dirty','Dirty']]}/>
 <Input title="평가 단가 / 100" type="number" value={m.price} onChange={x=>field(v.version_id,'price',x)}/><Input title="평가 경과이자 / 100" type="number" value={m.ai} onChange={x=>field(v.version_id,'ai',x)}/>
 <Input title="가격 관측일" type="date" value={m.day} onChange={x=>field(v.version_id,'day',x)}/><Input title="평가가 근거" required={!!m.price} value={m.reference} onChange={x=>field(v.version_id,'reference',x)}/></div></fieldset>})}
 <details className="pt-wide" open={!!curve||!!scenario}><summary>커브 · 시나리오 · 스냅숏</summary><div className="pt-stack"><Input title="승인 커브 ID" value={curve} onChange={setCurve}/><Input title="시나리오 ID" value={scenario} onChange={setScenario}/><Input title="스냅숏 ID" value={snap} onChange={setSnap}/></div></details>
 <details className="pt-wide"><summary>환율 · 총수익 벤치마크</summary><div className="pt-fields"><Input title={foreign+' 1당 '+base} type="number" value={fx} onChange={setFx}/><Input title="환율 관측일" type="date" value={fxDay} onChange={setFxDay}/><Input title="환율 근거" required={!!fx} value={fxRef} onChange={setFxRef}/><Input title="총수익지수 이름" required={!!level} value={benchmark} onChange={setBenchmark}/><Input title="기준일 지수 수준" type="number" value={level} onChange={setLevel}/><Select title="지수 통화" value={benchCCY} onChange={setBenchCCY} options={[['KRW','KRW'],['USD','USD']]}/></div></details>
 <button className="primary pt-wide">평가 및 일마감 저장</button></form></Panel></div>
}
