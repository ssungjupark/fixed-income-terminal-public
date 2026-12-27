'use client';
import {useState,useRef,useEffect,type ReactNode} from 'react';
import {Workspace,today,fmt} from '../bonds/workspace';
import {loader,connectUrl} from './loader';
import './rv.css';
import {PaperDesk} from './book';
import {api} from '../bonds/workspace';

const standard={market:'KTS',start:'',end:'',a:'KTB-04125-3109-0500',b:'KTB-04500-5609-3000',window:20,entry:1.5,exit:.25,hold:20,fee:1,funding:.5,borrow:.25,volume:0};
const fields=[['window','통계 표본 수',5,120],['entry','진입 |Z|',.01,8],['exit','청산 Z 폭',0,5],['hold','보유 기한 · 일',1,365],['fee','편도 비용 bp',0,500],['funding','순조달 연 %',-10,50],['borrow','대차 연 %',0,50],['volume','최소 거래량',0,9007199254740991]] as const;
const ago=(n:number)=>new Date(Date.parse(today())-n*86400000).toISOString().slice(0,10);
const num=(n:number|null|undefined,d=2)=>n==null?'—':fmt(n,d);
const pct=(v:number|null)=>v==null?'—':fmt(v,4)+'%';
const short=(s:string)=>s?.match(/\((\d+-\d+)\)/)?.[1]||s;
const checked=(s:string)=>s?.includes('T')?new Date(s).toLocaleString('ko-KR',{timeZone:'Asia/Seoul'}):s;

function Block({title,unit,children}:{title:string;unit?:string;children:ReactNode}){
 return <section className="panel"><div className="panel-heading"><h2>{title}</h2><span className="unit">{unit}</span></div>{children}</section>
}
function Table({headers,rows}:{headers:string[];rows:ReactNode[][]}){
 return <div className="table-wrap"><table><thead><tr>{headers.map(h=><th key={h}>{h}</th>)}</tr></thead><tbody>{rows.map((row,i)=><tr key={i}>{row.map((cell,j)=><td key={j}>{cell}</td>)}</tr>)}</tbody></table></div>
}
function Chart({data,mode,entry}:{data:any[];mode:'scatter'|'z'|'nav'|'gap';entry:number}){
 const ref=useRef<HTMLDivElement>(null);
 useEffect(()=>{
  let closed=false,dispose=()=>{};
  import('echarts').then(ec=>{
   if(closed||!ref.current)return;
   const chart=ec.init(ref.current),dots=mode==='scatter';
   const color='#63c8bd',muted='#91a9bd',grid={lineStyle:{color:'#8294aa30'}};
   const name={scatter:'괴리 bp',z:'페어 Z',nav:'순자산 지수',gap:'괴리 bp'}[mode];
   const lines=mode==='z'?[entry,0,-entry]:mode==='nav'?[100]:[0];
   chart.setOption({animation:false,grid:{left:62,right:30,top:32,bottom:40},tooltip:{trigger:dots?'item':'axis',renderMode:'richText',confine:true,
    ...(dots?{formatter:(v:any)=>v.name+'\n잔존 '+num(v.value[0])+'년 · '+num(v.value[1])+' bp'}:{valueFormatter:(x:any)=>num(x,4)})},
    xAxis:{type:dots?'value':'category',axisLabel:{color:muted,hideOverlap:true,formatter:dots?'{value}년':(s:string)=>s.slice(5)},splitLine:grid,data:dots?undefined:data.map(r=>r.day)},
    yAxis:{type:'value',scale:true,axisLabel:{color:muted},splitLine:grid},
    series:[{type:dots?'scatter':'line',name,showSymbol:data.length<3,symbolSize:dots?11:5,connectNulls:false,color,
     areaStyle:mode==='nav'?{opacity:.09}:undefined,
     markLine:{symbol:'none',silent:true,label:{show:false},lineStyle:{color:muted,opacity:.65},data:lines.map(yAxis=>({yAxis}))},
     label:{show:dots,position:'top',color:muted,formatter:'{b}'},labelLayout:{hideOverlap:true},
     data:dots?data.filter(r=>r.q).map(r=>({name:short(r.name),value:[r.q.years,r.q.gap],itemStyle:{color:r.label==='저평가 후보'?color:r.label==='고평가 후보'?'#efa556':muted}})):data.map(r=>r[mode])}]});
   const o=new ResizeObserver(()=>chart.resize());o.observe(ref.current);dispose=()=>{o.disconnect();chart.dispose()};
  });
  return ()=>{closed=true;dispose()};
 },[data,mode,entry]);
 return <div className="rv-chart" ref={ref} role="img" aria-label={{scatter:'만기별 상대가치',gap:'종목 괴리 추이',z:'페어 Z 추이',nav:'순자산 추이'}[mode]}/>
}
function Metrics({items}:{items:[string,string][]}){
 return <div className="rv-stats">{items.map(([k,v])=><div key={k}><span>{k}</span><strong>{v}</strong></div>)}</div>
}
function Backtest({result,p}:{result:any;p:typeof standard}){
 const q=result.pair;
 if(!q?.common)return <p>선택한 두 종목의 유효한 공통 거래일이 없습니다. 종목 또는 기간을 바꿔 주세요.</p>;
 const last=q.rows.at(-1);
 return <>
 {q.stale>0&&<p className="rv-flag" role="note">평가 공백 · {last.day} 이후 조회 종료일 {p.end}까지 {q.stale}영업일 동안 두 종목의 유효한 공통 시세가 없습니다. 손익과 낙폭은 {last.day}까지만 계산했습니다.</p>}
 <Metrics items={[[ '순손익률 · 총액면 대비',pct(q.net_pct)],['최대 낙폭',pct(q.mdd)],['실현손익 · 원',num(q.realized,0)],['미청산 평가 · 원',num(q.open?.mark_pnl,0)],['청산 횟수',q.trades.length+'회'],['최종 페어 Z',num(last.z)]]}/>
 <p>평가 구간 {q.rows[0].day} ~ {last.day} · 구간 내 최장 관측 공백 {q.longest_gap}영업일 · 공통 거래 {q.common}일 중 곡선 일치 {q.priced}일 · 기간 내 공통 시세 없음 {q.missing}영업일 · 진입 만료 {q.expired}건 · {q.order?q.order.day+' '+q.order.reason+' 대기':'대기 주문 없음'}</p>
 {q.net_pct==null&&<p className="rv-flag">{q.priced<=p.window?'표본이 부족합니다. 이전 '+p.window+'개 공통 관측 후부터 신호를 계산합니다.':'조건을 충족해 체결된 거래가 없습니다.'}</p>}
 {q.open&&<p className="rv-flag">미청산 · {q.open.entry} 매수 {short(q.open.long)} {num(q.open.long_face,0)}원 / 매도 {short(q.open.short)} {num(q.open.short_face,0)}원 · 마지막 공통 종가로 평가, 청산 비용 미포함</p>}
 <div className="rv-duo"><Block title="괴리 차이 Z" unit={'A − B · 진입 ±'+p.entry}><Chart data={q.rows} mode="z" entry={p.entry}/></Block>
 <Block title="비용 차감 후 지수" unit="총액면 1억 원 · 시작 100">{q.net_pct==null?<p>체결 후 표시됩니다.</p>:<Chart data={q.rows} mode="nav" entry={p.entry}/>}</Block></div>
 {q.trades.length>0&&<Block title="청산 내역" unit="액면·손익 원 / 단가 1만 원당 / DV01 원·bp">
 <Table headers={['진입 신호','체결 → 청산','매수 / 매도','액면','진입 단가','청산 단가','순 DV01','가격손익','순이표','매매비용','조달·대차','순손익','청산 신호','사유']} rows={q.trades.map((t:any)=>[t.signal,<>{t.entry}<small>{t.exit}</small></>,<>{short(t.long)}<small>{short(t.short)}</small></>,<>{num(t.long_face,0)}<small>{num(t.short_face,0)}</small></>,<>{num(t.long_price)}<small>{num(t.short_price)}</small></>,<>{num(t.long_exit)}<small>{num(t.short_exit)}</small></>,num(t.net_dv01,4),num(t.price_pnl,0),num(t.coupon,0),num(t.fees,0),num(t.funding,0),<b>{num(t.pnl,0)}</b>,t.exit_signal,t.reason])}/></Block>}
 {q.sensitivity?.length>0&&<Block title="매매비용 민감도" unit="같은 신호·액면 · 순조달 및 대차 비용 유지">
 <Table headers={['편도 비용','매매비용 합계 · 원','순손익 · 원','총액면 대비','최대 낙폭']} rows={q.sensitivity.map((s:any)=>[s.fee===p.fee?<b>{s.fee} bp · 적용</b>:s.fee+' bp',num(s.cost,0),num(s.net,0),pct(s.net_pct),pct(s.mdd)])}/>
 <p>양쪽 종목의 체결 대금마다 비용을 차감합니다. 0 bp에서도 조달·대차 비용은 반영하며 미청산 포지션은 진입 비용만 포함합니다.</p></Block>}
 <details><summary>일별 대사표 · 신호와 체결</summary><Table headers={['거래일','A 종가','B 종가','A 거래량','B 거래량','YTM 차 bp','괴리 차 bp','Z','지수','이벤트']} rows={[...q.rows].reverse().map((r:any)=>[r.day,num(r.a_price),num(r.b_price),r.a_vol,r.b_vol,num(r.spread),num(r.gap),num(r.z),num(r.nav,4),r.action])}/></details>
 </>
}

export default function RV(){
 const [p,set]=useState(standard),[applied,save]=useState(standard),[d,show]=useState<any>(),[selected,select]=useState(''),[error,fail]=useState(''),[busy,progress]=useState(''),[params,setParams]=useState(new URLSearchParams());
 const load=useRef(loader()),started=useRef(false);
 async function submit(v:typeof standard,refresh=false){
  fail('');
  if(!v.start||!v.end||v.end<v.start||v.end>=today()||Date.parse(v.end)-Date.parse(v.start)>730*86400000)return fail('어제까지 최대 730일 차이의 기간을 지정하세요.');
  if(v.entry<=v.exit||v.a===v.b)return fail('두 종목을 다르게 선택하고 진입 Z를 청산 Z보다 크게 설정하세요.');
  progress('개인 연결 확인 중');
  try{
   const data=await load.current(v,refresh,progress);
   show(data);save(v);select(v.a);
  }catch(e){fail(e instanceof Error?e.message:'원천 조회에 실패했습니다.')}
  finally{progress('')}
 }
 useEffect(()=>{
  if(started.current)return;started.current=true;
  setParams(new URLSearchParams(location.search));
  const id=new URLSearchParams(location.search).get('ticket');
  if(id){
   api('/rv-books').then((items:any[])=>{
    const t=items.find(x=>x.id===id);if(!t)throw Error('저장된 거래가 없습니다.');
    const v={...t.settings,end:ago(1)};set(v);void submit(v);
   }).catch(e=>fail(e.message));
  }else{
   const v={...standard,start:ago(365),end:ago(1)};set(v);void submit(v);
  }
 },[]);
 const focus=d?.screen.find((x:any)=>x.id===selected)||d?.screen[0];
 const dirty=JSON.stringify(p)!==JSON.stringify(applied);
 const field=(k:'a'|'b')=><label>종목 {k.toUpperCase()}<select aria-label={'종목 '+k.toUpperCase()} value={p[k]} onChange={e=>set({...p,[k]:e.target.value})}>
 {(!d||!d.screen.some((x:any)=>x.id===p[k]))&&<option value={p[k]}>{p[k]}{d?' · 기간 외':''}</option>}
 {d?.screen.map((x:any)=><option key={x.id} value={x.id}>{x.name} · {x.count}일</option>)}</select></label>;
 return <Workspace title="국고채 상대가치" sub="Relative Value" screen="RV" params={params}><div className="rv">
 <form className="panel" onSubmit={e=>{e.preventDefault();void submit(p,(e.nativeEvent as SubmitEvent).submitter?.getAttribute('value')==='update')}}>
 <fieldset disabled={!!busy}>
 <div className="rv-form"><label>거래 시장<select value={p.market} onChange={e=>set({...p,market:e.target.value})}><option value="KTS">국채전문 · KTS</option><option>일반채권</option></select></label>
 {(['start','end'] as const).map(k=><label key={k}>{k==='start'?'시작일':'종료일'}<input type="date" required max={p.end&&k==='start'?p.end:ago(1)} value={p[k]} onChange={e=>set({...p,[k]:e.target.value})}/></label>)}
 {field('a')}{field('b')}<button className="primary" type="submit">분석 실행</button><button type="submit" value="update">↻ 원천 갱신</button></div>
 <details><summary>백테스트 조건 · 이전 {p.window}개 관측 · 진입 ±{p.entry} / 청산 {p.exit} · 편도 {p.fee} bp</summary>
 <div className="rv-settings">{fields.map(([k,title,min,max])=><label key={k}>{title}<input type="number" required min={min} max={max} step={['hold','window','volume'].includes(k)?1:'any'} value={p[k]} onChange={e=>set({...p,[k]:e.target.valueAsNumber})}/></label>)}</div></details>
 </fieldset></form>
 {busy&&<p role="status">{busy}</p>}
 {error==='연결 필요'?<Block title="개인 시세 연결" unit="금융위원회 채권시세정보"><p>금융위 시세는 개인 연결이 있는 브라우저에서만 조회합니다. 로컬 터미널이 실행 중인 PC에서 연결한 뒤 상대가치를 다시 여세요.</p><p><a className="button" href={connectUrl}>이 PC에서 연결</a>　<a href="/curves?curve_market=KTB">공개 국고채 곡선 보기 →</a></p></Block>:error&&<p role="alert">{error}</p>}
 {d&&<>
 {(dirty||error||busy)&&<p className="rv-flag">아래는 마지막으로 계산된 결과입니다. {applied.market} · {applied.start} ~ {applied.end}</p>}
 {!dirty&&!error&&!busy&&<PaperDesk key={d.fingerprint} p={applied} d={d} load={load.current} params={params}/>}
 <Block title="종목별 고평가 · 저평가" unit={applied.market+' / '+d.asof+' 기준 · 실제 거래'}>
 <p>금융위 최종 거래 {d.latest_quote} · 한국은행 ECOS {d.latest_curve} · 8개 만기 일치 {d.curve_days}일 · 유효 종목 {d.screen.filter((x:any)=>x.q).length} / {d.screen.length} · 검증 제외 {d.screen.reduce((s:number,x:any)=>s+x.excluded,0)}건</p>
 <Table headers={['종목 / ISIN','구분','잔존 년','종가','거래량','시장 %','모형 %','괴리 bp','Z','판정','최근 거래','페어 선택']} rows={d.screen.map((x:any)=>{
 const r=x.q;return [<><button type="button" aria-pressed={focus===x} onClick={()=>select(x.id)}>{x.name}</button><small>{x.isin||x.id}</small></>,r?.kind||'—',num(r?.years),num(r?.price),r?.volume||'—',num(r?.ytm,3),num(r?.fair,3),<b>{num(r?.gap)}</b>,num(r?.z),<span className={x.label==='저평가 후보'?'rv-cheap':x.label==='고평가 후보'?'rv-rich':''}>{x.label}</span>,x.recent||'—',<>{(['a','b'] as const).map(k=><button type="button" key={k} aria-pressed={x.id===p[k]} onClick={()=>set({...p,[k]:x.id})}>{k.toUpperCase()}</button>)}</>]
 })}/>
 <p>종목명을 누르면 괴리 이력이 바뀝니다. A와 B를 지정하고 분석을 실행하세요. 거래량은 금융위 trqu 원단위입니다.</p>
 </Block>
 <div className="rv-duo"><Block title="잔존만기별 괴리" unit="시장 − 모형 · bp"><Chart data={d.screen} mode="scatter" entry={applied.entry}/></Block>
 <Block title={short(focus.name)+' · 괴리 추이'} unit={focus.history.length+'일 / bp'}>{focus.history.length?<Chart data={focus.history} mode="gap" entry={applied.entry}/>:<p>유효 거래 없음</p>}</Block></div>
 <details><summary>지표물·경과물 비교 · 동일 거래일 / 발행 만기 {d.matched.length}건</summary>
 {d.matched.length?<Table headers={['거래일','발행 만기','경과물','지표물','경과 − 지표 bp']} rows={d.matched.map((r:any)=>[r.day,r.tenor+'년',r.off,r.on,num(r.bp)])}/>:<p>금융위 KTS에서 같은 날 지표·경과 구분이 모두 확인된 동일 만기 조합만 표시합니다.</p>}</details>
 <Block title="DV01 중립 · 평균회귀 백테스트" unit={applied.market+' · '+applied.start+' ~ '+applied.end}>
 <p>A {applied.a}　/　B {applied.b} · 신호 후 최소 2영업일 경과 시 공통 종가 체결</p>
 <Backtest result={d} p={applied}/></Block>
 <details><summary>산출 근거 · 시세 조회 시각 · 모형 한계</summary>
 <p>{d.model} · 한국은행 ECOS 817Y002의 1·2·3·5·10·20·30·50년 금리를 표준채로 환산해 할인계수를 구하고 개별 채권 현금흐름을 평가합니다. 공식 무이표 곡선이 아닙니다. 가격 재현 최대 오차 {Number(d.max_error).toExponential(2)} / 100.</p>
 <p>괴리는 시장 YTM − 모형 YTM입니다. 직전 {applied.window}개 유효 관측의 평균과 표본 표준편차로 Z를 산출합니다. 양의 괴리와 높은 Z는 저평가 후보, 음의 괴리와 낮은 Z는 고평가 후보입니다. 거래가 없는 날에는 값을 채우지 않습니다.</p>
 <p>페어는 개별 판정과 별도로 A와 B의 괴리 차이를 표준화합니다. 양의 진입선 이상이면 A 매수·B 매도, 음의 진입선 이하면 반대입니다. 신호일 양쪽 거래량이 {applied.volume} 이상일 때 신호일 DV01로 액면을 배분합니다. 5영업일을 넘긴 진입은 취소합니다. 회귀 기준 통과 또는 {applied.hold}일 경과가 공통 거래일에 확인되면 청산 신호를 냅니다. 청산에도 같은 공시 시차를 둡니다.</p>
 <p>Dirty 종가 가정 · 결제일 기준 순이표와 가격손익에서 매수·매도 각각 편도 {applied.fee}bp, 매수 순조달 연 {applied.funding}%, 매도 대차 연 {applied.borrow}%를 차감합니다. 지수는 고정 총액면 기준이며 투자자본 수익률이 아닙니다. 공통 시세 사이의 낙폭, 차입 가능성, 호가와 실제 체결 가능성은 반영하지 못합니다. 최신 수정치 기반의 과거 모의 결과로 당시 공시본을 보장하지 않습니다.</p>
 <p>계산 식별값 {d.fingerprint}</p>
 <Table headers={['종목','시세 확인 KST','유효 거래일','제외']} rows={d.screen.map((x:any)=>[x.name,checked(x.checked)||'—',x.count,x.excluded])}/></details>
 </>}
 </div></Workspace>
}
