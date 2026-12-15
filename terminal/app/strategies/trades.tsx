'use client';
import {useEffect,useRef,useState,type FormEvent} from 'react';
import {Workspace,api,fmt,today} from '../bonds/workspace';
import {Grid,Panel,Lines} from '../curves/lab';
import type {BondTerm} from '../../lib/contracts';
import {connected,disconnect,ownerQuotes,pairUrl} from './privateFsc';
import {fetchQuotes,offsetDay,parseRows} from './quotes';

type Quote={day:string;settle:string;price:number;ytm:number;volume:string;diff:{dirty:number;clean:number};action:string;nav:number|null};
type Report={isin:string;quotes:Quote[];missing:number;zero:number;status:string;summary:null|{
 entry:string;exit:string;target:string;net_pct:number;mdd:number;pnl:number;income:number;costs:number}};
type Sample={rows:Record<string,string>[];time:string};

export default function Trades({params}:{params:URLSearchParams}){
 const [bonds,setBonds]=useState<BondTerm[]>([]),[selected,setSelected]=useState(params.get('selected')||'KTB-04125-3109-0500');
 const form=useRef<HTMLFormElement>(null);
 const [owner,setOwner]=useState<boolean|null>(null);
 const [source,setSource]=useState('checking'),[market,setMarket]=useState(params.get('venue')==='일반채권'?'일반채권':'KTS');
 const [start,setStart]=useState(offsetDay(today(),-90)),[end,setEnd]=useState(offsetDay(today(),-1));
 const [busy,setBusy]=useState(false),[error,setError]=useState('');
 const [report,setReport]=useState<Report|null>(null),[sample,setSample]=useState<Sample|null>(null);
 const secret=useRef<HTMLInputElement>(null),manual=useRef<HTMLTextAreaElement>(null);
 const bond=bonds.find(b=>b.bond_id===selected);
 const first=bond&&bond.issue>start?bond.issue:start;
 useEffect(()=>{
  let live=true;
  void connected().then(ok=>{if(live){setOwner(ok);setSource(ok?'owner':'fsc')}});
  return ()=>{live=false};
 },[]);
 useEffect(()=>{
  if(source!=='owner'||!bond||!first||!end||first>end)return;
  const timer=setTimeout(()=>form.current?.requestSubmit(),350);
  return ()=>clearTimeout(timer);
 },[source,bond,first,end,market]);
 useEffect(()=>{
  api('/bonds?currency=KRW&namespace=actual&limit=100').then(data=>{
   const catalog:BondTerm[]=data.rows.filter((b:BondTerm)=>b.source_id==='mofe_ktb_notice'&&b.maturity>today()&&b.issue<today());
   if(!catalog.length)throw new Error('조회 가능한 국고채 발행조건이 없습니다.');
   setBonds(catalog);
   if(!catalog.some(b=>b.bond_id===selected)){
    setSelected(catalog[0].bond_id);
    if(params.get('selected'))setError('선택한 종목을 사용할 수 없습니다. 조회할 국고채를 확인하세요.');
   }
  }).catch(e=>setError(e.message));
 },[]);
 function clear(){setReport(null);setSample(null);setError('');if(secret.current)secret.current.value='';}
 async function run(e:FormEvent<HTMLFormElement>){
  e.preventDefault();
  if(!bond||busy||owner===null)return;
  const controls=new FormData(e.currentTarget);
  setBusy(true);setError('');setReport(null);
  try{
   let data=sample;
   if(!data){
    const value=secret.current?.value.trim()||'';
    if(secret.current)secret.current.value='';
    if(first>end||offsetDay(first,730)<end)throw new Error('조회 기간은 발행일부터 어제까지 최대 730일입니다.');
    if(source==='owner'){
     data=await ownerQuotes(bond.bond_id,market,first,end);
    }else{
    const rows=source==='manual'?parseRows(manual.current!.value):await fetchQuotes(value,bond.bond_id.slice(4,14),market,first,end);
    if(!rows.length)throw new Error('조회된 시세가 없습니다. 종목과 기간을 확인하세요.');
    data={rows,time:new Date().toLocaleString('ko-KR',{timeZone:'Asia/Seoul'})};
    }
    setSample(data);
   }
   setReport(await api('/analytics/ktb-trades',{source:source==='owner'?'fsc':source,market,start:first,end,bond_id:bond.bond_id,
    version_id:bond.version_id,holding_days:Number(controls.get('days')),cost_bp:Number(controls.get('cost')),
    min_previous_volume:Number(controls.get('volume')),basis:controls.get('basis'),rows:data.rows}));
  }catch(e){setError((e as Error).message)}
  finally{setBusy(false)}
 }
 const s=report?.summary,quotes=report?.quotes??[];
 return <Workspace title="국고채 실거래 백테스트" sub="KTB · Issue Backtest" screen="STR" params={params}>
  <div className="bond-toolbar"><a className="button" href="/strategies?curve_market=KTB">← 모형 전략 비교</a><a className="button" href="/bonds?currency=KRW">발행조건 검색</a></div>
  <form ref={form} onSubmit={run} autoComplete="off">
   <Panel title="종목별 종가·거래량" unit="세전 · 단일 종목">
    <fieldset className="curve-tools" disabled={busy} style={{border:0,minWidth:0}} onChange={clear}>
     <label>국고채 종목<select value={selected} onChange={e=>setSelected(e.target.value)} style={{maxWidth:'75vw'}}>
      {bonds.map(t=><option key={t.bond_id} value={t.bond_id}>{t.name}</option>)}</select></label>
     <label>시장<select value={market} onChange={e=>setMarket(e.target.value)}><option value="KTS">국채전문 · KTS</option><option>일반채권</option></select></label>
     <label>시작일<input type="date" required min={bond?.issue} max={end} value={first} onChange={e=>setStart(e.target.value)}/></label>
     <label>종료일<input type="date" required min={first} max={offsetDay(today(),-1)} value={end} onChange={e=>setEnd(e.target.value)}/></label>
     <label>시세 원천<select disabled={owner===null} value={source} onChange={e=>setSource(e.target.value)}>{owner===null&&<option value="checking">연결 확인 중…</option>}{owner&&<option value="owner">금융위 · 자동 연결</option>}<option value="fsc">방문자 · 본인 키</option><option value="manual">직접 입력 · 보유 자료</option></select></label>
    </fieldset>
    {source==='checking'?<p className="table-note" role="status">개인 연결 확인 중…</p>:source==='owner'?<>
     <div className="bond-toolbar"><span className="unit">금융위 자동 연결 · 개인 브라우저</span>
      <button type="button" disabled={busy} onClick={()=>{clear();setTimeout(()=>form.current?.requestSubmit(),0)}}>↻ 원천 갱신</button>
      <a className="button" href={pairUrl}>연결 갱신</a>
      <button type="button" disabled={busy} onClick={()=>void disconnect().catch(e=>setError(e.message))}>이 브라우저 연결 해제</button>
     </div>
     <p className="table-note">종목이나 기간을 바꾸면 자동 조회합니다. 금융위는 익영업일 13시 이후 갱신합니다. 공용 PC에서는 사용 후 연결을 해제하세요.</p>
     {report&&<div className="curve-metrics"><span>최근 거래일<b>{quotes.at(-1)!.day}</b></span><span>종가 · 원<b>{fmt(quotes.at(-1)!.price,2)}</b></span><span>YTM<b>{fmt(quotes.at(-1)!.ytm,3)}%</b></span><span>거래량 · 원천<b>{BigInt(quotes.at(-1)!.volume).toLocaleString('ko-KR')}</b></span></div>}
    </>:source==='fsc'?<>
     {!owner&&<div className="bond-toolbar"><a className="button" href={pairUrl}>등록한 PC에서 자동 연결</a><span>개인 터미널 실행 중 최초 1회 · 30일 유지</span></div>}
     <p className="table-note"><a className="source-link" href="https://www.data.go.kr/data/15094784/openapi.do" target="_blank" rel="noreferrer">금융위원회 채권시세정보 활용 신청 ↗</a> · 영업일 다음 날 13시 이후 갱신. 키는 공공데이터포털로만 전송합니다. 앱에 시세와 키를 저장하지 않습니다. 브라우저 네트워크 기록은 공유하지 마세요.</p>
     {!sample&&<div className="curve-tools"><label>공공데이터포털 일반 인증키<input type="password" ref={secret} required disabled={busy} autoComplete="off" placeholder="본인 인증키 입력"/></label></div>}
    </>:<>
     <p className="table-note">한 줄에 거래일(YYYY-MM-DD), 종목명(국고로 시작), 시장(KTS 또는 일반채권), 종가, YTM(%), 거래량, ISIN을 공백이나 탭으로 구분하세요. 헤더 없이 같은 종목·시장만 입력합니다.</p>
     <div className="curve-tools"><textarea required ref={manual} disabled={busy} aria-label="보유 시세 입력" onChange={clear} rows={4} maxLength={300000} spellCheck={false} style={{width:'100%',background:'transparent',color:'inherit'}} placeholder="거래일   종목명   시장   종가   YTM   거래량   ISIN"/></div>
     <p className="table-note">사용자 입력 · 원천 진위와 일중 고저가는 확인할 수 없습니다. 금융위 자료와 합산하지 않습니다.</p>
    </>}
    {sample&&<div className="bond-toolbar"><span>{source==='manual'?'직접 입력':'금융위 조회'} · {sample.time} KST</span><button type="button" disabled={busy} onClick={()=>{clear();if(manual.current)manual.current.value=''}}>시세 지우기</button></div>}
   </Panel>
   <Panel title="매수 후 보유" unit="종가 가정 체결">
    <fieldset className="curve-tools" disabled={busy} style={{minWidth:0,border:0}} onChange={()=>{setReport(null);setError('')}}>
     <label>최소 보유일 · 달력일<input name="days" type="number" required min="1" max="730" defaultValue="30"/></label>
     <label>직전 거래량 하한 · 0은 미적용<input name="volume" type="number" required min="0" max="9007199254740991" defaultValue="0"/></label>
     <label>편도 비용 · bp<input name="cost" type="number" required min="0" max="500" step="any" defaultValue="1"/></label>
     <label>수익률 기준<select name="basis"><option value="price">종가 변동 · 이표 제외</option><option value="dirty">Dirty 확인 · 이표 포함</option><option value="clean">Clean 확인 · 이표 포함</option></select></label>
     <button className="primary" disabled={!bond||busy||owner===null}>{busy?'처리 중…':sample?'다시 계산':'시세 확인 및 실행'}</button>
    </fieldset>
    <p className="table-note">첫 거래일에 매수합니다. 하한을 설정하면 직전 유효 관측의 거래량이 하한 이상인 다음 거래일에 매수합니다. 보유일 경과 후 첫 거래일에 매도하며, 거래량 0과 결측은 건너뜁니다. 거래량은 원천 단위이며 체결 가능 규모를 보장하지 않습니다.</p>
    <p className="table-note">액면 1만원 기준 · {market==='KTS'?'KTS 익영업일 결제 · 지준 마감일 이월(2025~26년 일정)':'일반채권 당일 결제'} · 이표 포함은 단가 기준을 확인한 경우에만 선택하세요. 매수 결제일 초과~매도 결제일 이하 약정 이표를 현금 보유합니다. 세금·조달·재투자 제외.</p>
   </Panel>
  </form>
  {error&&<p role="alert" className="alert error">{error}</p>}
  {report&&<>
   <Panel title={report.status} unit={report.isin+' · '+market}>
    <p className="table-note">{source==='manual'?'사용자 입력 · 출처 미검증':'금융위 채권시세정보'} · {quotes[0].day} ~ {quotes.at(-1)!.day} · 유효 {quotes.length}건 · 거래량 0 {report.zero}건 · 자료 없는 영업일 {report.missing}일</p>
    {s&&<>
     <div className="curve-metrics">
      <span>순수익률<b>{fmt(s.net_pct)}%</b></span><span>관측일 MDD<b>{fmt(s.mdd)}%</b></span>
      <span>순손익 · 원<b>{fmt(s.pnl)}</b></span><span>수취 이표 · 원<b>{fmt(s.income)}</b></span><span>왕복 비용 · 원<b>{fmt(s.costs)}</b></span>
     </div>
     <p className="table-note">매수 {s.entry} · 매도 예정 {s.target} · 매도 {s.exit} · 관측된 종가에서만 평가한 모의 성과입니다.</p>
     <Lines unit="순번" lines={[{name:'보유 NAV · 초기 100',points:quotes.flatMap((q,i)=>q.nav===null?[]:[[i+1,q.nav]])}]}/>
    </>}
   </Panel>
   <Panel title="종가 및 거래량 대사" unit="액면 1만원">
    <Tape rows={quotes}/>
    <Grid headers={['순번','거래일','결제일','매매','종가','YTM %','거래량 · 원천','Dirty 차이','Clean 차이','NAV']} rows={quotes.map((q,i)=>[i+1,q.day,q.settle,q.action,fmt(q.price,2),fmt(q.ytm,4),BigInt(q.volume).toLocaleString('ko-KR'),fmt(q.diff.dirty,3),fmt(q.diff.clean,3),fmt(q.nav)])}/>
    <p className="table-note">차이 = 관측 종가 − 발행조건과 입력 YTM으로 계산한 연구가격(원). 허용 차이는 1원 + 2bp 가격 민감도입니다. 거래소 공식 가격 인증과는 다릅니다.</p>
   </Panel>
  </>}
 </Workspace>
}

function Tape({rows}:{rows:Quote[]}){
 const ref=useRef<HTMLDivElement>(null);
 useEffect(()=>{
  let stopped=false,dispose:(()=>void)|undefined;
  import('echarts').then(ec=>{
   if(stopped||!ref.current)return;
   const chart=ec.init(ref.current);
   const labels=rows.map(q=>q.day);
   const axisLabel={color:'#8ea6b2'};
   const splitLine={lineStyle:{color:'#839ca72c'}};
   chart.setOption({
    tooltip:{trigger:'axis',confine:true},axisPointer:{link:[{xAxisIndex:'all'}]},
    grid:[{top:36,left:78,right:25,height:146},{top:222,left:78,right:25,height:66}],
    xAxis:[0,1].map(gridIndex=>({type:'category',gridIndex,data:labels,axisLabel:{...axisLabel,show:gridIndex===1,hideOverlap:true}})),
    yAxis:[{type:'value',name:'종가 · 원',nameTextStyle:axisLabel,scale:true,axisLabel,splitLine},
      {type:'value',name:'거래량',nameTextStyle:axisLabel,gridIndex:1,splitNumber:2,
       axisLabel:{...axisLabel,formatter:(n:number)=>n.toLocaleString('ko-KR',{notation:'compact'})},splitLine}],
    series:[{name:'종가',type:'line',symbolSize:4,color:'#37c4b2',data:rows.map(q=>q.price),
      markPoint:{symbolSize:41,data:rows.flatMap(q=>q.action?[{coord:[q.day,q.price],value:q.action,itemStyle:{color:q.action==='매수'?'#4471ac':'#ba623d'}}]:[])}},
      {name:'거래량',type:'bar',xAxisIndex:1,yAxisIndex:1,color:'#769fc9',barMaxWidth:32,data:rows.map(q=>Number(q.volume))}]
   });
   const observer=new ResizeObserver(()=>chart.resize());observer.observe(ref.current);
   dispose=()=>{observer.disconnect();chart.dispose()};
  });
  return ()=>{stopped=true;dispose?.()};
 },[rows]);
 return <div ref={ref} style={{height:330,width:'100%'}} role="img" aria-label="거래 관측 순서별 종가와 거래량"/>;
}
