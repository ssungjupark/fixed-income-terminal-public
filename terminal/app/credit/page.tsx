'use client';
import {useState,useEffect,useRef} from 'react';
import {Workspace,fmt,today} from '../bonds/workspace';
import terms from './terms.json';
import {allowed,query,pairUrl} from './source';
import './credit.css';

type Term=typeof terms[number];
type Quote={day:string;name:string;isin:string;ytm:string|null;price:string;low:string;high:string;amount:string;volume:string};
type Item={t?:Term;q?:Quote;name:string};
type Tape={day:string|null;checked:string;excluded:number;rows:Quote[]};
const clean=(s:string)=>s.replace(/\s/g,'').toUpperCase();
const amount=(v:string|number)=>Number(v).toLocaleString('ko-KR');
const rate=(v:string|null|undefined)=>v?fmt(v,3)+'%':'—';
const id=(i:Item)=>i.q?.isin||i.name;
function connect(day:string,data?:Tape):Item[]{
 const quotes=data?.rows||[];
 const used=new Set<string>();
 const list:Item[]=terms.filter(t=>t.paid<=day).map(t=>{
  const hits=quotes.filter(q=>clean(q.name)===clean(t.name)&&q.day>=t.paid&&q.day<=t.maturity);
  const q=hits.length===1?hits[0]:undefined;
  if(q)used.add(q.isin);
  return {name:t.name,t,q}
 });
 for(const q of quotes)if(!used.has(q.isin))list.push({q,name:q.name});
 return list;
}
function History({item,day}:{item:Item;day:string}){
 const [rows,set]=useState<Quote[]>(),[error,fail]=useState('');
 const ref=useRef<HTMLDivElement>(null);
 useEffect(()=>{
  const ctrl=new AbortController();
  query({day,...(item.q?{isin:item.q.isin}:{name:item.name})},ctrl.signal).then((r:Tape)=>{
   if(!ctrl.signal.aborted)set(r.rows.filter(x=>!item.t||(clean(x.name)===clean(item.name)&&x.day>=item.t.paid&&x.day<=item.t.maturity)));
  }).catch(e=>{if(!ctrl.signal.aborted)fail(e.message)});
  return ()=>ctrl.abort()
 },[day,item.name,item.q?.isin]);
 useEffect(()=>{
  if(!rows?.length)return;
  let gone=false,dispose=()=>{};
  import('echarts').then(ec=>{
   if(gone||!ref.current)return;
   const c=ec.init(ref.current),data=rows.slice().reverse(),muted='#94a9bb';
   c.setOption({animation:false,grid:{left:62,right:52,top:38,bottom:30},tooltip:{trigger:'axis',confine:true,renderMode:'richText'},
    xAxis:{type:'category',data:data.map(x=>x.day),axisLabel:{color:muted,formatter:(x:string)=>x.slice(5)}},
    yAxis:[{type:'value',scale:true,name:'금리 %',axisLabel:{color:muted},splitLine:{lineStyle:{color:'#8294aa30'}}},{type:'value',name:'거래량 · 억',axisLabel:{color:muted},splitLine:{show:false}}],
    series:[{type:'bar',name:'거래량 · 억',yAxisIndex:1,color:'#6388bb75',data:data.map(x=>Number(x.volume)/1e8)},{type:'scatter',name:'종가 수익률 %',color:'#60c9ba',symbolSize:6,data:data.map(x=>x.ytm===null?null:Number(x.ytm))}]});
   const o=new ResizeObserver(()=>c.resize());o.observe(ref.current);dispose=()=>{o.disconnect();c.dispose()}
  });return ()=>{gone=true;dispose()}
 },[rows]);
 if(error)return <p role="alert">{error}</p>;
 if(!rows)return <p role="status">종목별 시세 조회 중…</p>;
 if(!rows.length)return <p>최근 180일 내 일치하는 장내 거래가 없습니다.</p>;
 return <><p>{rows[0].isin} · {rows.length}거래일 · 최근 {rows[0].day}</p>
 <div style={{height:213}} ref={ref} role="img" aria-label="종목별 거래금리와 거래량"/>
 <div className="table-wrap"><table><thead><tr><th>거래일</th><th>종가 %</th><th>종가</th><th>거래량</th></tr></thead><tbody>{rows.map(r=><tr key={r.day}><td>{r.day}</td><td>{rate(r.ytm)}</td><td>{r.price}</td><td>{amount(r.volume)}</td></tr>)}</tbody></table></div></>
}

export default function Credit(){
 const [day,date]=useState(''),[active,asof]=useState(''),[tape,set]=useState<Tape>(),[busy,load]=useState(true),[error,fail]=useState(''),[access,allow]=useState(false);
 const [tab,mode]=useState(0),[q,search]=useState(''),[sort,order]=useState('volume'),[selected,pick]=useState(''),[min,floor]=useState(''),[mat,term]=useState(''),[history,open]=useState('');
 const req=useRef<AbortController|null>(null);
 async function run(value:string){
  req.current?.abort();const c=new AbortController();req.current=c;
  load(true);fail('');set(undefined);pick('');open('');asof(value||today());
  try{
   const ok=await allowed();if(c.signal.aborted)return;allow(ok);
   if(!ok){mode(1);return}
   const data:Tape=await query({day:value},c.signal);
   if(c.signal.aborted)return;
   asof(data.day||value||today());set(data);
   if(!data.day)mode(1);
  }catch(e){if(!c.signal.aborted){fail((e as Error).message);mode(1)}}
  finally{if(!c.signal.aborted)load(false)}
 }
 useEffect(()=>{void run('');return ()=>req.current?.abort()},[]);
 const items=connect(active,tape);
 const tabs=[items.filter(x=>x.t&&x.q),items.filter(x=>x.t),items.filter(x=>x.q&&!x.t)];
 const visible=tabs[tab].filter(x=>clean(x.name+' '+(x.q?.isin||'')+' '+(x.t?.issuer||'')).includes(clean(q))&&(!min||!!x.q?.ytm&&Number(x.q.ytm)>=Number(min))&&(!mat||x.t?.maturity.startsWith(mat)));
 function value(i:Item){return sort==='maturity'?i.t?-Date.parse(i.t.maturity):-Infinity:Number(sort==='coupon'?i.t?.coupon??-Infinity:sort==='yield'?i.q?.ytm??-Infinity:i.q?.volume??-Infinity)}
 visible.sort((a,b)=>value(b)-value(a)||a.name.localeCompare(b.name,'ko'));
 const current=visible.find(x=>id(x)===selected)||visible[0],t=current?.t,r=current?.q;
 return <Workspace title="회사채 유통시장" sub="Credit Desk" screen="CRD" params={new URLSearchParams()}>
 <div className="credit">
 <section className="panel">
 <div className="cr-head"><b>KRX 일반채권 · 일별</b><label>거래일 <input aria-label="거래일" type="date" value={day} max={today()} onChange={e=>date(e.target.value)}/></label>
 <button disabled={busy||!day} onClick={()=>run(day)}>일자 조회</button><button className="primary" disabled={busy} onClick={()=>{date('');void run('')}}>↻ 최신 조회</button>
 <span>{busy?'원천 확인 중…':tape?.day?'거래일 '+tape.day:'공시 기준 '+active}</span></div>
 {error&&<p role="alert">{error}</p>}
 {!busy&&!access&&pairUrl&&<p>공시 발행조건은 바로 검색할 수 있습니다. 금융위 시세는 개인 연결 후 이용하세요.　<a className="button" href={pairUrl}>이 PC에서 연결 ↗</a></p>}
 {tape&&<p>금융위원회 채권시세정보 · {new Date(tape.checked).toLocaleString('ko-KR',{timeZone:'Asia/Seoul'})} KST 확인 · 장내 일별 종가 / 장외 호가 미포함 · 검증 제외 {tape.excluded}건 {tape.day?'':'· 선택일 자료 없음'}</p>}
 </section>
 <div className="cr-grid"><section className="panel">
 <div className="cr-head">{['회사채 거래','발행조건','기타 KR6 거래'].map((s,k)=><button key={k} aria-pressed={tab===k} onClick={()=>{mode(k);pick('');open('');floor('');term('')}}>{s} {tabs[k].length}</button>)}</div>
 <div className="cr-head"><input type="search" aria-label="종목 검색" placeholder="발행사 · 종목명 · 회차 · 거래 ISIN" value={q} onChange={e=>search(e.target.value)}/>
 <input aria-label="최소 금리" type="number" placeholder="금리 하한 %" step="any" value={min} onChange={e=>floor(e.target.value)}/>
 {tab!==2&&<select aria-label="만기" value={mat} onChange={e=>term(e.target.value)}><option value="">전체 만기</option>{[...new Set(terms.map(x=>x.maturity.slice(0,4)))].sort().map(y=><option key={y}>{y}</option>)}</select>}
 <select aria-label="정렬" value={sort} onChange={e=>order(e.target.value)}><option value="volume">거래량 ↓</option><option value="yield">거래금리 ↓</option><option value="maturity">만기일 ↑</option><option value="coupon">표면금리 ↓</option></select>
 <button onClick={()=>{search('');floor('');term('');order('volume')}}>초기화</button></div>
 <p>{visible.length}건 · {tab===2?'발행조건 미대사 · 금융채·신종자본증권 등 포함':tab===1?'KIND 투자설명서 확인분 · 만기 경과 포함':'발행사·회차와 납입일~만기일이 일치하는 종목'}</p>
 <div className="table-wrap"><table><thead><tr>{['종목 / ISIN','거래금리 %','종가','거래량','거래대금 원','표면 %','만기일'].map(k=><th key={k}>{k}</th>)}</tr></thead>
 <tbody>{visible.map(i=><tr key={id(i)} className={current===i?'selected':''} onClick={()=>{pick(id(i));open('')}}><td><button>{i.name}</button><small>{i.q?.isin||'당일 거래 미확인'}</small></td>
 <td><b>{rate(i.q?.ytm)}</b></td><td>{i.q?.price||'—'}</td><td>{i.q?amount(i.q.volume):'—'}</td><td>{i.q?amount(i.q.amount):'—'}</td><td>{i.t?fmt(i.t.coupon,3):'—'}</td><td>{i.t?.maturity||'—'}</td></tr>)}</tbody></table></div>
 {!visible.length&&!busy&&<p>조건에 맞는 종목이 없습니다. 발행조건 탭 또는 다른 거래일을 확인하세요.</p>}
 <p>장내 거래량은 금융위 trqu 원단위입니다. 수익률 미제공·0 보고는 — 로 표시합니다. 종목명 연결은 공백을 제외한 일치 기준이며 거래 ISIN은 원천 시세에서 확인합니다.</p>
 </section>
 <aside className="panel">{current&&<>
 <div className="panel-heading"><h2>{current.name}</h2><span className="unit">{t?'회사채':'조건 미확인'}</span></div>
 <dl>{[['거래일',r?.day],['종가 수익률',rate(r?.ytm)],['저가 / 고가',r?r.low+' / '+r.high:'—'],['발행사',t?.issuer],['회차',t?.series],['표면금리',t?fmt(t.coupon,3)+'%':'—'],['납입기일',t?.paid],['상환기일',t?.maturity],['권면총액',t?amount(t.amount)+'원':'—']].map(([k,v])=><div key={k}><dt>{k}</dt><dd>{v||'—'}</dd></div>)}</dl>
 {t&&<p><a href={t.url} target="_blank" rel="noreferrer">KIND 투자설명서 원문 ↗</a>{t.maturity<=active?' · 만기 도래':''}</p>}
 {access&&tape&&<><div className="cr-head"><button onClick={()=>open(history===id(current)?'':id(current))}>{history===id(current)?'이력 닫기':'180일 거래 이력 보기'}</button></div>
 {history===id(current)&&<History key={history+active} item={current} day={active}/>}</>}
 </>}</aside></div>
 <p>발행조건은 19개 발행사 투자설명서에서 확인한 표본입니다. 신용등급·개별 민평·장외 실시간 거래는 포함하지 않습니다. 영업일 다음 날 13시 이후 공시되는 일별 자료로, 최신 조회는 최근 8일 중 마지막 관측일을 사용합니다.</p>
 </div></Workspace>
}
