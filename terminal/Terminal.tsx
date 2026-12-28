'use client';
import {useCallback,useEffect,useMemo,useRef,useState} from 'react';
import type {ECharts} from 'echarts';

import type {MarketRow as Row,Overview,MarketMeta as Meta,Event} from './contracts';
import {readFeed, checkSources, overview, history as seriesHistory, events as calendar, names as sourceName} from './feed';
import type {Decisions} from './feed';
import {SofrSchedule} from './MarketIndicators';
const number=(v:string|number|null|undefined,digits=2)=>v==null?'—':Number(v).toFixed(digits);
const signed=(v:string|null|undefined)=>v==null?'—':`${Number(v)>0?'+':''}${number(v,1)}`;
const seoulToday=()=>new Date().toLocaleDateString('sv-SE',{timeZone:'Asia/Seoul'});
const utcInput=(iso:string)=>new Date(iso).toISOString().slice(0,-1);
const archive=(id:string)=>id==='ecos_sample'||id==='bok_monthly';
const freshness=(r:Row,asOf?:string)=>r.obs_date===asOf?'기준일 관측':r.lag_business_days===0?'직전 관측':r.lag_business_days!=null?`기준일보다 ${r.lag_business_days}영업일 전`:'최근 관측';
const time=(v:string|undefined)=>v?new Date(v).toLocaleString('ko-KR',{timeZone:'Asia/Seoul',hour12:false}):'—';
const kinds:Record<string,string>={par_yield:'파 수익률',benchmark_ytm:'지표채 YTM',evaluated_ytm:'평가사 평균',money_market:'단기금융',policy_rate:'정책금리',policy_target_low:'목표 하한',policy_target_high:'목표 상한',overnight_secured:'담보 익일물',overnight_unsecured:'무담보 익일물'};
const links:Record<string,string>={'수익률 곡선':'/curves','채권 검색':'/bonds','회사채 유통':'/credit','채권 계산':'/bonds/SYN-T01/analytics','운용 전략':'/strategies','상대가치':'/rv','포트폴리오':'/portfolios','RP 데스크':'/repo','운용 보고서':'/reports'};
const navNames=['수익률 곡선','채권 검색','회사채 유통','채권 계산','운용 전략','상대가치','포트폴리오','RP 데스크','운용 보고서'];
export default function Terminal(){
 const [tab,setTab]=useState(location.hash==='#sources'?'sources':'market');const [dark,setDark]=useState(true);const [date,setDate]=useState('');
 const [cutoff,setCutoff]=useState('');const [mode,setMode]=useState('latest_revised');const [market,setMarket]=useState('ALL');const [source,setSource]=useState('all');
 const [data,setData]=useState<Overview|null>(null);const [meta,setMeta]=useState<Meta|null>(null);const [events,setEvents]=useState<Event[]>([]);
 const [busy,setBusy]=useState(false);const [error,setError]=useState('');const [info,setInfo]=useState('');const [selected,setSelected]=useState('US_T120');
 const [history,setHistory]=useState<Row[]>([]);const [table,setTable]=useState(false);const [search,setSearch]=useState('');const [range,setRange]=useState('ALL');
 const [bundle,setBundle]=useState<Awaited<ReturnType<typeof readFeed>>|null>(null);
 const [rolling,setRolling]=useState(false);const sequence=useRef(0);
 const [checked,setChecked]=useState('');
 const [policies,setPolicies]=useState<Decisions>({});
 const [saved,setSaved]=useState({version:'',updated:''});
 const searchRef=useRef<HTMLInputElement>(null);const chartRef=useRef<HTMLDivElement>(null);const chart=useRef<ECharts|null>(null);
 const load=useCallback(async(d:string,c:string,m:string,mkt:string,snapshotId?:string,live=false)=>{
  const id=++sequence.current;setBusy(true);setError('');
  try{
   if(!d||m!=='latest_revised')throw Error('유효한 관측 기준일과 최신 개정 이력을 선택하세요.');
   const url=new URL(location.href);
   const chosen=!live&&snapshotId?url.searchParams.get('version'):null;
   const {feed:base,sha}=await readFeed(chosen);
   let feed=base, checkedAt='', report='';
   let decisions:Decisions={};
   if(id!==sequence.current)return;
   if(live){
    setInfo('한국은행 ECOS · 미국 재무부 · 뉴욕 연은 공식 원천 조회 중…');
    try{
     const result=await checkSources(base);
     feed=result.feed;
     decisions=result.policies;
     checkedAt=[...Object.values(result.sources),...Object.values(decisions)].some(Boolean)?result.checked:'';
     report=Object.entries(result.sources).map(([name,day])=>name+' '+(day?'최근 관측 '+day:'연결 실패 · 저장본 사용')).join(' / ');
    }catch{report='공식 원천에 연결하지 못해 저장본을 표시합니다.';}
   }
   if(id!==sequence.current)return;
   if(snapshotId&&snapshotId!==feed.version)throw Error('고정 링크의 스냅숏과 공개본이 일치하지 않습니다. 최신 원천 조회를 선택하세요.');
   if(c&&Date.parse(c)<Date.parse(feed.updated))throw Error('해당 정보가용시각에 생성된 공개본이 없습니다. 정보가용시각을 비우거나 최신 원천 조회를 선택하세요.');
   const asof=d; const data=overview(feed,asof,mkt);
   setPolicies(decisions);
   setChecked(checkedAt);setSaved({version:base.version,updated:base.updated});
   setData(data);setBundle({feed,sha});setEvents(calendar(feed,asof));setRolling(live);setDate(d);setMarket(mkt);setMode(m);
   setCutoff(live?'':utcInput(feed.updated));
   setMeta({as_of:asof,knowledge_cutoff:feed.updated,snapshot_id:feed.version,manifest_hash:feed.version,mode:m,model_version:'market-1.0.0',calendar_version:'kr-public-us-bond-v1'});
   setInfo(report||[...new Set(data.observations.map(r=>sourceName[r.source_id]))].join(' · ')+' 저장본 조회');
   url.searchParams.set('market',mkt);
   if(live){for(const k of ['date','snapshot','mode','cutoff','version'])url.searchParams.delete(k);}
   else{url.searchParams.set('date',asof);url.searchParams.set('snapshot',feed.version);url.searchParams.set('mode',m);url.searchParams.set('cutoff',feed.updated);if(sha)url.searchParams.set('version',sha);}
   window.history.replaceState(null,'',url);
  }catch(e){if(id===sequence.current)setError((e as Error).message);}finally{if(id===sequence.current)setBusy(false);}
 },[]);
 useEffect(()=>{
  const u=new URLSearchParams(window.location.search);const d=u.get('date')||new Date().toLocaleDateString('sv-SE',{timeZone:'Asia/Seoul'});const m=u.get('mode')||'latest_revised';const c=u.get('cutoff')||'';const mkt=u.get('market')||'ALL';
  setDark(localStorage.getItem('fit-theme')!=='light');setDate(d);setMode(m);setCutoff(c?utcInput(c):'');setMarket(mkt);setSource(u.get('source')||'all');setSelected(u.get('selected')||'US_T120');
  void load(d,c,m,mkt,u.get('snapshot')||undefined,!u.has('snapshot')&&!u.has('date')&&!c&&m==='latest_revised');
  const key=(e:KeyboardEvent)=>{if(e.key==='Escape'){searchRef.current?.blur();}if(e.key==='/'&&!(e.target as HTMLElement).closest('input,textarea,select')){e.preventDefault();searchRef.current?.focus();}};
  window.addEventListener('keydown',key);
  return()=>{sequence.current++;window.removeEventListener('keydown',key);};
 },[load]);
 const rows=useMemo(()=>data?.observations.filter(r=>(source==='all'?!(archive(r.source_id)&&r.stale):r.source_id===source)&&(!search||`${r.name} ${r.series_id} ${r.source_id}`.toLowerCase().includes(search.toLowerCase())))||[],[data,source,search]);
 const active=rows.find(r=>r.series_id===selected)||rows[0];
 useEffect(()=>{setHistory(bundle&&active&&meta?seriesHistory(bundle.feed,active.series_id,meta.as_of,range):[]);},[bundle,active?.series_id,meta,range]);
 useEffect(()=>{
  if(tab!=='market'||!chartRef.current||table)return;let disposed=false;let resize:ResizeObserver;
  void import('echarts').then(e=>{
   if(disposed||!chartRef.current)return;
   chart.current=e.init(chartRef.current);const color=dark?'#aabdc8':'#506570';
   const points=history.flatMap(r=>r.break_before?[[null,null],[r.obs_date,r.rate_pct]]:[[r.obs_date,r.rate_pct]]);
   chart.current.setOption({animation:false,backgroundColor:'transparent',textStyle:{fontFamily:'Segoe UI, Malgun Gothic, sans-serif',color},tooltip:{trigger:'axis',valueFormatter:(v:unknown)=>v==null?'결측':`${v}%`},grid:{left:52,right:25,top:27,bottom:55},xAxis:{type:'time',axisLabel:{color,hideOverlap:true},axisLine:{lineStyle:{color:'#344550'}}},yAxis:{type:'value',name:'금리 (%)',scale:true,axisLabel:{color},splitLine:{lineStyle:{color:dark?'#22323e':'#e0e7eb'}}},dataZoom:[{type:'inside',start:0,end:100},{type:'slider',height:14,bottom:5,borderColor:'transparent',textStyle:{color},brushSelect:false}],series:[{type:'line',name:active?.name,data:points,showSymbol:true,symbolSize:5,connectNulls:false,lineStyle:{color:'#55c5be',width:2},itemStyle:{color:'#55c5be'}}]});
   resize=new ResizeObserver(()=>chart.current?.resize());resize.observe(chartRef.current);
  });
  return()=>{disposed=true;resize?.disconnect();chart.current?.dispose();chart.current=null;};
 },[history,dark,table,range,active?.name,tab]);
 const appliedCutoff=cutoff&&meta&&cutoff===utcInput(meta.knowledge_cutoff)?meta.knowledge_cutoff:cutoff?cutoff+'Z':'';
 function filterSource(value:string){setSource(value);const u=new URL(window.location.href);u.searchParams.set('source',value);window.history.replaceState(null,'',u);}
 function select(r:Row){setSelected(r.series_id);const u=new URL(window.location.href);u.searchParams.set('selected',r.series_id);window.history.replaceState(null,'',u);}
 function refreshData(){void load(seoulToday(),'','latest_revised',market,undefined,true);}
 useEffect(()=>{
  if(!rolling||busy||tab!=='market'||cutoff||date!==meta?.as_of)return;
  const due=Date.now()+300000;
  const refresh=()=>{
   if(document.visibilityState==='visible'&&Date.now()>=due)
    void load(seoulToday(),'','latest_revised',market,undefined,true);
  };
  const timer=window.setInterval(refresh,300000);
  document.addEventListener('visibilitychange',refresh);
  return ()=>{window.clearInterval(timer);document.removeEventListener('visibilitychange',refresh);};
 },[rolling,busy,tab,cutoff,date,meta,market,load]);
 function switchMarket(value:string){
  if(!meta||!bundle)return;
  setMarket(value);setData(overview(bundle.feed,meta.as_of,value));
  const url=new URL(location.href);url.searchParams.set('market',value);window.history.replaceState(null,'',url);
 }
 function exportCsv(series=false){
  const escape=(cell:unknown)=>{
   const value=String(cell??'');
   const numeric=/^[+-]?\d+(?:\.\d+)?$/.test(value);
   const safe=!numeric&&/^\s*[=+@-]/.test(value)?"'"+value:value;
   return '"'+safe.replaceAll('"','""')+'"';
  };
  const periods=['d1','w1','m1','ytd'];
  const records=[['코드','지표','원천','이용조건','기준일','관측일','수집 시각 UTC','금리 %',
   '전일 bp','전일 비교일','전주 bp','전주 비교일','전월 bp','전월 비교일','YTD bp','YTD 비교일','이력','스냅숏'],
   ...(series?history:rows).map(r=>[r.series_id,r.name,sourceName[r.source_id],
    r.source_id==='ecos'?'출처표시 · 비상업 연구용':r.source_id==='nyfed'?bundle?.feed.notice:'공식 공개 통계',
    meta?.as_of,r.obs_date,r.ingested_at,r.rate_pct,...periods.flatMap(k=>[r.changes[k].bp,r.changes[k].baseline_date]),
    '최신 개정',meta?.snapshot_id])];
  const blob=new Blob(['\uFEFF'+records.map(line=>line.map(escape).join(',')).join('\r\n')],{type:'text/csv;charset=utf-8'});
  const url=URL.createObjectURL(blob);const link=document.createElement('a');link.href=url;link.download=(series?active?.series_id+'-'+range:'market')+'-'+meta?.as_of+'.csv';link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
 }
 const deskUrl=(name:string)=>{
  const context=new URLSearchParams();
  if(!rolling&&meta){context.set('as_of',meta.as_of);context.set('cutoff',meta.knowledge_cutoff);context.set('mode',meta.mode);context.set('market_snapshot',saved.version);if(bundle?.sha)context.set('release',bundle.sha);}
  if(market==='KR'||market==='US'){
   if(name==='수익률 곡선')context.set('curve_market',market);
   if(name==='운용 전략')context.set('curve_market',market==='KR'?'KTB':'US');
   if(name==='채권 검색')context.set('currency',market==='KR'?'KRW':'USD');
  }
  return links[name]+(context.size?'?'+context:'');
 };
 const titles:Record<string,string>={market:'시장 개요',sources:'데이터 원천',imports:'파일 가져오기'};
 const groups=[['정책 · 익일물',rows.filter(r=>['policy_rate','policy_target_low','policy_target_high','overnight_secured','overnight_unsecured'].includes(r.quote_kind))],['국채 · Government',rows.filter(r=>['par_yield','benchmark_ytm'].includes(r.quote_kind)&&!r.series_id.startsWith('KR_AA')&&!r.series_id.startsWith('KR_BBB'))],['신용 · 단기금융',rows.filter(r=>['evaluated_ytm','money_market'].includes(r.quote_kind)||r.series_id.startsWith('KR_AA')||r.series_id.startsWith('KR_BBB'))]] as [string,Row[]][];
 return <div className={`terminal ${dark?'dark':'light'}`}>
  <header className="topbar"><a href="/market" className="brand"><span className="brand-icon">FI</span><span>FIXED INCOME <b>TERMINAL</b></span></a><div className="global-search"><span>⌕</span><input ref={searchRef} aria-label="지표 검색" placeholder="지표명, 코드 또는 원천 검색" value={search} onChange={e=>{setSearch(e.target.value);setTab('market');}}/><kbd>/</kbd></div><div className="private-badge"><i/> WEB · 공개 연구</div><button className="icon-button" aria-label="화면 테마 전환" onClick={()=>{localStorage.setItem('fit-theme',dark?'light':'dark');setDark(!dark);}}>{dark?'☀':'☾'}</button></header>
  <aside className="sidebar"><div className="nav-label">WORKSPACE</div><nav aria-label="작업 화면">
   <button className={tab==='market'?'active':''} onClick={()=>setTab('market')}><span>▥</span>시장 개요<small>01</small></button>
   {navNames.map((name,i)=><button key={name} disabled={!links[name]} title={links[name]?name:'후속 개발'} onClick={()=>{window.dispatchEvent(new CustomEvent('terminal-navigate',{detail:deskUrl(name)}))}}><span>{['⌁','⌕','▥','⊞','⇄','◎','▤','⇆','▧'][i]}</span>{name}<small>{['CRV','SCR','CRD','ANL','STR','RV','PTF','RPO','RPT'][i]||'준비'}</small></button>)}
   <div className="nav-divider"/><div className="nav-label">DATA MANAGEMENT</div>
   <button className={tab==='sources'?'active':''} onClick={()=>setTab('sources')}><span>◈</span>데이터 원천</button>
  </nav><div className="sidebar-bottom"><div className="status-dot"><i/> Python Engine</div><p>채권시장 · 공개 연구</p><p>외부 서비스 비용 0원</p><span>SEOUL · UTC +09</span></div></aside>
  <main>
   <nav className="compact-nav" aria-label="작업 화면 바로가기"><button onClick={()=>setTab('market')}>시장 개요</button>{navNames.map(name=>links[name]?<a className="button" key={name} href={deskUrl(name)}>{name}</a>:<button key={name} disabled>{name}</button>)}<button onClick={()=>setTab('sources')}>데이터 원천</button></nav>
   <div className="page-heading"><div><div className="eyebrow">FIXED INCOME / {tab.toUpperCase()}</div><h1>{titles[tab]} <span>{tab==='market'?'Market Overview':tab==='sources'?'Source Registry':'File Import'}</span></h1><p>관측값과 정보의 시점을 확인하는 한국·미국 채권시장 모니터</p></div><div className="heading-actions"><span className="badge">ACTUAL DATA</span><span className="badge neutral">G1 · 일별 관측</span></div></div>
   {error&&<div role="alert" className="alert error">{error}<button onClick={()=>void load(date,appliedCutoff,mode,market,undefined,date===seoulToday()&&!appliedCutoff&&mode==='latest_revised')}>다시 시도</button></div>}
   {info&&<div role="status" className="alert">{info}</div>}
   <section className="context-bar" aria-label="조회 조건">
    <label>관측 기준일<input type="date" value={date} onChange={e=>setDate(e.target.value)}/></label>
    <label>정보가용시각 · UTC<input type="datetime-local" step="any" value={cutoff} onChange={e=>setCutoff(e.target.value)} title="비우면 조회 시점의 현재 UTC"/></label>
    <label>이력 모드<select value={mode} onChange={e=>setMode(e.target.value)}><option value="latest_revised">최신 개정 이력</option><option value="pit" disabled>당시 가용 자료 · PIT (개인용)</option></select></label>
    <button className="primary" disabled={busy} onClick={()=>void load(date,appliedCutoff,mode,market,undefined,date===seoulToday()&&!appliedCutoff&&mode==='latest_revised')}>{busy?'조회 중…':'조회 적용'}</button>
    <button disabled={busy} onClick={()=>{setSource('all');const u=new URL(location.href);u.searchParams.delete('source');window.history.replaceState(null,'',u);void load(seoulToday(),'','latest_revised',market,undefined,true);}}>최신 원천 조회</button><button disabled={busy} onClick={()=>{setDate('2024-01-03');setCutoff('');setMode('latest_revised');void load('2024-01-03','','latest_revised',market);}}>2024 검산</button>
   </section>
   {tab==='market'&&<>
    <div className="info-strip"><span>ⓘ</span><span>{data?.history_warning||'시장 자료를 불러옵니다.'}<br/>{meta?(rolling?'최신 조회':'고정 조회'):'조회 중'} · 조회 기준일 {meta?.as_of||'—'} · {rolling&&checked?'원천 조회 완료 '+time(checked):'저장본 생성 '+time(meta?.knowledge_cutoff)} KST</span><span className="snapshot">{meta&&<a href={'/market?'+new URLSearchParams({snapshot:saved.version,date:meta.as_of,cutoff:saved.updated,mode:meta.mode,market,source,selected,version:bundle?.sha||''})}>{saved.version!==meta.snapshot_id?'저장본 고정 링크':'고정 링크'} · {saved.version.slice(0,8)}</a>}</span></div>
    <div className="metrics">
     {['KR_POLICY','US_TARGET_LOW','US_SOFR','US_T120'].map(id=>{
      const r=rows.find(x=>x.series_id===id);
      const region=id==='KR_POLICY'?'KR':'US';
      const policy=id==='KR_POLICY'||id==='US_TARGET_LOW';
      const headline=rolling&&policy&&source==='all'&&(market==='ALL'||market===region)&&(!search||!!r);
      const decision=headline?policies[region]:null;
      const upper=id==='US_TARGET_LOW'?rows.find(x=>x.series_id==='US_TARGET_HIGH'):undefined;
      const title=id==='KR_POLICY'?'한국은행 기준금리':id==='US_TARGET_LOW'?'연준 목표 범위':id==='US_SOFR'?'SOFR · 담보 익일물':'미국 국채 10년';
      const rate=headline?(decision?number(decision.low)+(decision.high?'–'+number(decision.high):''):'—'):
       (r?number(r.rate_pct,r.market==='KR'?3:2)+(upper?'–'+number(upper.rate_pct):''):'—');
      const delta=headline?decision?.bp:r?.changes.d1.bp;
      const treasury=id==='US_T120';
      return <article className="metric" key={id}><div>{title}<span>{region}</span></div>
       <strong>{rate}<small>%</small></strong>
       <footer>{decision?<><a href={decision.url} target="_blank" rel="noreferrer">{region==='US'?'FOMC 결정문':'한국은행 변경 이력'} ↗</a>
        {decision.announced&&<span>발표 {time(decision.announced)} KST</span>}
        <span>{region==='US'?'미국 효력일':'최근 변경일'} {decision.effective||'미확인'}</span></>:
        <span>{headline?'정책 결정 원문 조회 실패':r?(treasury?'미 재무부 일별 관측일 ':id==='US_TARGET_LOW'?'EFFR 관측일 ':'일별 관측일 ')+r.obs_date:'해당 시점 미확보'}</span>}
        {delta!=null&&<span className={Number(delta)<0?'negative':Number(delta)>0?'positive':''}>{headline?(region==='KR'?'직전 금리 대비':'이번 결정'):'직전 영업일 대비'} {signed(delta)} bp {!headline&&r?.changes.d1.baseline_date?'('+r.changes.d1.baseline_date+')':''}</span>}
        {rolling&&treasury&&r&&<a className="quote-link" href="https://www.tradingview.com/symbols/TVC-US10Y/" target="_blank" rel="noopener noreferrer">10년물 장중 수익률 보기 ↗</a>}
        {rolling&&id==='US_SOFR'&&r&&bundle&&<SofrSchedule closures={bundle.feed.closures.US}/>}
       </footer></article>;
     })}
    </div>
    <div className="market-grid"><section className="panel rates-panel"><div className="panel-heading"><h2>시장금리 <span>Market Rates</span></h2><div className="segmented">{[['ALL','전체'],['KR','한국'],['US','미국']].map(([v,n])=><button key={v} aria-pressed={market===v} className={market===v?'on':''} disabled={busy} onClick={()=>switchMarket(v)}>{n}</button>)}</div></div>
     <div className="table-tools"><label>원천<select aria-label="원천 필터" value={source} onChange={e=>filterSource(e.target.value)}><option value="all">모든 원천</option>{Object.entries(sourceName).filter(([id])=>Object.values(bundle?.feed.series||{}).some(s=>s.source===id)).map(([id,n])=><option key={id} value={id}>{n}</option>)}</select></label><span>{rows.length}개 지표 · 금리 % / 변화 bp</span><button disabled={busy} onClick={()=>void refreshData()}>↻ 원천 갱신</button><button disabled={!rows.length} onClick={()=>exportCsv()}>↓ CSV</button></div>
     <div className="table-wrap"><table className="rates"><thead><tr><th>지표 / 원천</th><th>금리 %</th><th>전영업일 bp</th><th>1주 전 bp</th><th>전월 bp</th><th>YTD bp</th><th>관측일</th></tr></thead><tbody>
      {groups.map(([label,items])=>items.length>0&&<Group key={label} label={label} rows={items} asOf={meta?.as_of} active={active?.series_id} select={select}/>)}
      {!rows.length&&<tr><td colSpan={7} className="empty">해당 기준일·정보가용시각에 조회 가능한 관측이 없습니다.<br/>PIT 적격 여부 또는 원천 상태를 확인하세요.</td></tr>}
     </tbody></table></div><div className="table-note">각 행의 관측일 기준입니다. 전일은 직전 유효 영업일, 1주 전은 관측일에서 7일 전 또는 그 이전의 최근 관측입니다. 0.01%p = 1bp. 국내 지표의 원천은 각 행에 표시합니다.</div>
    </section>
    <aside className="panel evidence"><div className="panel-heading"><h2>선택 지표 <span>Evidence</span></h2><span className="badge neutral">READ ONLY</span></div>{active?<><div className="selected-title"><span>{active.series_id}</span><h3>{active.name}</h3><strong>{number(active.rate_pct,active.market==='KR'?3:2)}<small> %</small></strong><p>{kinds[active.quote_kind]||active.quote_kind} / {active.currency}</p></div><dl><dt>관측일 / 효력일</dt><dd>{active.obs_date} / {active.effective_date}</dd><dt>원문 공표 · KST</dt><dd>{active.event_at?time(active.event_at):'정확한 시각 미확인'}</dd><dt>실제 정보가용 · KST</dt><dd>{time(active.available_at)}</dd><dt>자료 수신 · KST</dt><dd>{time(active.ingested_at)}</dd><dt>시점 근거</dt><dd className="break">{active.availability_basis}</dd><dt>증빙 종류</dt><dd>{active.evidence_kind==='user_file'?'사용자 파일 · 검증 미완료':active.evidence_kind==='official_pdf_transcription'?'공식 PDF · 원표 수기 대사':'실제 서버 응답'}</dd><dt>원천</dt><dd>{sourceName[active.source_id]}</dd><dt>자료 상태</dt><dd>{active.quality}{active.stale?' · 오래된 관측':''}</dd><dt>PIT 적격 / 공개 CSV</dt><dd>{active.pit_eligible?'적격':'미입증'} / {active.private_export==='allow'?'허용':'권리 미확인'}</dd><dt>저장 단위</dt><dd>rate_decimal · {active.value}</dd></dl><details><summary>공개본 증거와 비교일</summary><p className="break">스냅숏 SHA256<br/>{active.sha256}</p>{Object.entries(active.changes).map(([k,c])=><p key={k}>{k}: {c.baseline_date||'—'} → {c.current_date||active.obs_date}<br/>{c.reason||`${signed(c.bp)} bp`}</p>)}</details><a className="source-link" href={active.request_redacted?.startsWith('https://')?active.request_redacted:active.terms_url} target="_blank" rel="noreferrer">원천 응답 / 원문 열기 ↗</a></>:<div className="empty">조회 가능한 지표를 선택하세요.</div>}</aside>
    </div>
    <div className="lower-grid"><section className="panel"><div className="panel-heading"><h2>시계열 <span>{active?.name||'History'}</span></h2><div className="chart-tools">{['1M','3M','ALL'].map(r=><button key={r} className={range===r?'on':''} onClick={()=>setRange(r)}>{r==='ALL'?'전체':r}</button>)}<button disabled={!history.length||busy} onClick={()=>exportCsv(true)} aria-label="선택 기간 시계열 CSV">↓ CSV</button><button aria-pressed={table} onClick={()=>setTable(!table)}>{table?'차트 보기':'표 보기'}</button></div></div>{table?<div key="history-table" className="history-table table-wrap"><table><thead><tr><th>관측일</th><th>금리 %</th><th>가용시각 KST</th><th>이력</th></tr></thead><tbody>{history.map(r=><tr key={r.id}><td>{r.obs_date}</td><td>{number(r.rate_pct,r.market==='KR'?3:2)}</td><td>{time(r.available_at)}</td><td>최신 개정</td></tr>)}</tbody></table></div>:<div key="history-chart" ref={chartRef} className="chart" role="img" aria-label={`${active?.name||''} 관측일별 금리 차트; 표 보기로 같은 데이터 확인`}/> }<p className="panel-caption">원자료 관측선 · 할인곡선으로 사용 불가 · 결측 연결 없음</p></section>
     <section className="panel spreads"><div className="panel-heading"><h2>장단기 · 신용 스프레드</h2><span className="unit">bp</span></div>{data?.spreads.filter(s=>source==='all'?!(s.legs.some(l=>archive(l.source_id))&&s.legs.every(l=>data.observations.find(r=>r.series_id===l.series_id)?.stale)):(s.legs.length>0&&s.legs.every(l=>l.source_id===source))).map(s=><article key={s.series_id}><div><strong>{s.name}</strong><small>{s.obs_date||'동일일 자료 없음'}</small></div><b className={Number(s.spread_bp)<0?'negative':'positive'}>{signed(s.spread_bp)}<small> bp</small></b><p>{s.reason}</p>{s.changes.m1?.bp!=null&&<span className="spread-change">전월 {signed(s.changes.m1.bp)} bp · {s.changes.m1.baseline_date}</span>}<details><summary>두 다리의 값과 관측일</summary>{s.legs.map(l=><p key={l.series_id}>{l.name} · {l.obs_date} · {number(l.rate_pct,l.market==='KR'?3:2)}% · {sourceName[l.source_id]}</p>)}</details></article>)}</section>
    </div>
    <section className="panel events"><div className="panel-heading"><h2>통화정책 · 경제지표 일정 <span>Official Calendars</span></h2><span className="unit">예정 시각은 원문 확인</span></div><div className="events-grid">{events.map(e=><a key={e.url+e.status+e.name} href={e.url} target="_blank" rel="noreferrer"><span className="country">{e.market}</span><div><strong>{e.name}</strong><p>{e.status}</p></div><span>↗</span></a>)}</div></section>
    <details className="missing"><summary>미확보 지표 및 범위 확인 · {data?.missing.length||0}개</summary><p>종목별 체결가와 전체 신용등급·만기 행렬은 포함하지 않습니다. 미국 1.5개월 신규 테너는 현재 계약에서 제외합니다.</p><a href="https://ecos.bok.or.kr/" target="_blank" rel="noreferrer">한국은행 ECOS 원문 ↗</a>{data?.missing.map(r=><p key={r.series_id}>{r.name} · {r.reason}</p>)}</details>
    {data?.notices.map(n=><p className="legal" key={n}>{n}</p>)}
   </>}
   {tab==='sources'&&bundle&&<section className="panel"><div className="panel-heading"><h2>데이터 원천 · Source Registry</h2></div><div className="table-wrap"><table><thead><tr><th>원천</th><th>시장</th><th>최근 관측일</th><th>지표 수</th></tr></thead><tbody>{Object.entries(sourceName).filter(([id])=>Object.values(bundle?.feed.series||{}).some(s=>s.source===id)).map(([id,name])=>{const group=Object.values(bundle.feed.series).filter(s=>s.source===id);return <tr key={id}><td><a href={group[0]?.url} target="_blank" rel="noreferrer">{name} ↗</a></td><td>{group[0]?.market}</td><td>{group.map(s=>s.points.at(-1)?.[0]).sort().at(-1)}</td><td>{group.length}</td></tr>})}</tbody></table></div><p className="panel-caption">금리 변동과 스프레드는 원표에서 Python으로 계산합니다. 정책금리의 효력일과 실제 수집 시각은 선택 지표에서 확인할 수 있습니다.</p></section>}
   <footer className="footer"><span><i/> 공식 일별 금리 · Python {meta?.model_version||'market-1.0.0'}</span><span>조회 기준 {meta?.as_of||'—'} / {meta?.mode==='pit'?'PIT':'최신 개정 이력'} · 실제 시장 관측 / 공개용</span></footer>
  </main>
 </div>;
}

function Group({label,rows,asOf,active,select}:{label:string;rows:Row[];asOf?:string;active:string|undefined;select:(r:Row)=>void}){
 return <><tr className="group-row"><td colSpan={7}>{label}<span>{rows.length}</span></td></tr>{rows.map((r,i)=><tr key={r.series_id} className={active===r.series_id?'selected':''} tabIndex={0} aria-selected={active===r.series_id} onClick={()=>select(r)} onKeyDown={e=>{if(e.key==='Enter'){select(r);}if(e.key==='ArrowDown'||e.key==='ArrowUp'){e.preventDefault();const next=e.key==='ArrowDown'?Math.min(i+1,rows.length-1):Math.max(i-1,0);select(rows[next]);const target=e.key==='ArrowDown'?e.currentTarget.nextElementSibling:e.currentTarget.previousElementSibling;(target as HTMLElement)?.focus();}}}><td><div className="rate-name"><span className={`country ${r.market.toLowerCase()}`}>{r.market}</span><b>{r.name}</b></div><small>{sourceName[r.source_id]} · {kinds[r.quote_kind]||r.quote_kind}{r.stale?' · 지연':''}</small></td><td className="rate-value">{number(r.rate_pct,r.market==='KR'?3:2)}</td>{['d1','w1','m1','ytd'].map(k=>{const c=r.changes[k];return <td key={k} className={Number(c?.bp)<0?'negative':Number(c?.bp)>0?'positive':''} title={c?.reason||(c?.baseline_value!=null?number(Number(c.baseline_value)*100,3)+'% ('+c.baseline_date+') → '+number(r.rate_pct,3)+'% ('+r.obs_date+')':'비교 없음')}><span>{signed(c?.bp)}</span><small>{c?.baseline_date||'비교 없음'}</small></td>})}<td>{r.obs_date}<small>{r.frequency==='monthly_end'?'월말 관측':freshness(r,asOf)}</small></td></tr>)}</>;
}
