'use client';
import {useEffect,useRef,useState,type ReactNode} from 'react';
import {Workspace,api,fmt,today} from '../bonds/workspace';
import './lab.css';

export type Point={years:number;rate_pct:number};
export type CurveData={id:string;day:string;market:string;days:string[];currency:string;source:string;namespace:string;quote_kind:string;mode:string;reason:string;approved:boolean;snapshot_id:string|null;knowledge_cutoff:string|null;points:Point[];nodes:{years:number;df:number;zero_pct:number;forward_pct:number;forward_start:number}[];fit:{model:string;status:string;rmse_bp?:number;max_bp?:number;rows:{years:number;fit_pct:number;residual_bp:number}[]};overlays:{day:string;shape:string;points:Point[];changes:{years:number;bp:number}[]}[];calibration:{years:number;price:number;error:number}[];max_price_error:number|null};
export function Panel({title,unit,children}:{title:string;unit?:string;children:ReactNode}){
 return <section className="panel"><div className="panel-heading"><h2>{title}</h2>{unit&&<span className="unit">{unit}</span>}</div>{children}</section>
}
export function Grid({headers,rows,heatFrom}:{headers:string[];rows:(string|number)[][];heatFrom?:number}){
 return <div className="table-wrap"><table><thead><tr>{headers.map(h=><th key={h}>{h}</th>)}</tr></thead><tbody>{rows.map((row,i)=><tr key={i}>{row.map((v,j)=><td key={j} style={heatFrom!==undefined&&j>=heatFrom&&Number.isFinite(Number(v))?{backgroundColor:(Number(v)>=0?'rgba(229,130,99,':'rgba(78,154,215,')+Math.min(.5,Math.abs(Number(v))*.04)+')'}:undefined}>{v}</td>)}</tr>)}</tbody></table></div>
}
export function Lines({lines,unit}:{lines:{name:string;points:number[][]}[];unit:string}){
 const ref=useRef<HTMLDivElement>(null);
 useEffect(()=>{let disposed=false;let observer:ResizeObserver|undefined;let destroy:(()=>void)|undefined;
 import('echarts').then(ec=>{if(disposed||!ref.current)return;const c=ec.init(ref.current);destroy=()=>c.dispose();
 c.setOption({color:['#37c4b2','#edaf58','#7aabed','#bc91d8','#b2c1cd'],tooltip:{trigger:'axis'},legend:{top:4,textStyle:{color:'#839ca7'}},grid:{left:59,right:30,bottom:40,top:50},xAxis:{type:'value',name:unit,axisLabel:{color:'#839ca7'}},yAxis:{type:'value',scale:true,axisLabel:{color:'#839ca7'},splitLine:{lineStyle:{color:'#31455255'}}},series:lines.map(line=>({name:line.name,type:'line',symbolSize:5,data:line.points}))});
 observer=new ResizeObserver(()=>c.resize());observer.observe(ref.current);});return ()=>{disposed=true;observer?.disconnect();destroy?.()};},[lines,unit]);
 return <div className="curve-chart" ref={ref} role="img" aria-label={lines.map(l=>l.name).join(' · ')}/>
}
export function Lab({strategy=false,children}:{strategy?:boolean;children?:(c:CurveData,p:URLSearchParams)=>ReactNode}){
 const [p,setParams]=useState(new URLSearchParams()),[curve,setCurve]=useState<CurveData|null>(null);
 const [market,setMarket]=useState(strategy?'US':'KR'),[model,setModel]=useState('NS'),[day,setDay]=useState(''),[overlays,setOverlays]=useState<string[]>([]);
 const [dates,setDates]=useState<string[]>([]),[error,setError]=useState(''),[busy,setBusy]=useState(true);
 const [nodes,setNodes]=useState('2:-10, 5:0, 10:10'),[spread,setSpread]=useState('0');
 const [savedInputs,setSavedInputs]=useState({nodes:'',spread:''});
 const unsaved=nodes!==savedInputs.nodes||spread!==savedInputs.spread;
 const ticket=useRef(0);
 async function fetchCurve(params:URLSearchParams,m:string,method:string,d:string,ds:string[]|null,replay=false){
  const n=++ticket.current;setError('');setBusy(true);setCurve(null);
  try{
   let snap=params.get('snapshot');
   if(m!=='T06'&&!snap&&!replay){
    const cutoff=params.get('cutoff')||new Date().toISOString(),asof=params.get('as_of')||today();
    const result=await api('/snapshots',{as_of:asof,knowledge_cutoff:cutoff,mode:params.get('mode')||'latest_revised',namespace:'actual',release:params.get('release'),market_snapshot:params.get('market_snapshot')});
    snap=result.id;params.set('as_of',asof);params.set('cutoff',cutoff);params.set('snapshot',snap!);
   }
   const fit=(date:string|null)=>api('/curves/fit',{market:m,snapshot_id:m==='T06'?null:snap,day:date,model:method,overlays:ds});
   let data:CurveData;
   try{
    data=replay?await api('/curves/'+params.get('curve')):await fit(d||null);
   }catch(e){
    if(!strategy||replay||!d||d!==params.get('settlement')||!(e as Error).message.includes('선택일에 관측이 없습니다'))throw e;
    data=await fit(null);
   }
   if(n!==ticket.current)return;
   if(params.get('curve')!==data.id)params.delete('scenario');
   if(!data.approved)params.delete('scenario');
   let restoredNodes=data.market==='T06'?'1:25, 2:25':'2:-10, 5:0, 10:10',restoredSpread='0';
   if(params.get('scenario')){
    const saved=await api('/scenarios/'+encodeURIComponent(params.get('scenario')!));
    if(n!==ticket.current)return;
    if(saved.curve_id!==data.id)throw Error('저장 시나리오와 기준 커브가 다릅니다. 최신 자료로 갱신하세요.');
    restoredNodes=saved.nodes.map((v:{years:number;bp:number})=>v.years+':'+v.bp).join(', ');
    restoredSpread=String(saved.spread_shock_bp);
   }
   setNodes(restoredNodes);setSpread(restoredSpread);setSavedInputs({nodes:restoredNodes,spread:restoredSpread});
   params.set('curve',data.id);params.set('curve_day',data.day);params.set('curve_market',data.market);params.set('curve_model',method);
   history.replaceState(null,'','?'+params);setParams(new URLSearchParams(params));setCurve(data);setMarket(data.market);setDay(data.day);setDates(data.days);setOverlays(data.overlays.map(o=>o.day));
  }catch(e){if(n===ticket.current)setError((e as Error).message)}finally{if(n===ticket.current)setBusy(false)}
 }
 useEffect(()=>{const params=new URLSearchParams(location.search);
 const requested=params.get('curve_market')||(params.get('namespace')==='synthetic'?'T06':strategy&&params.get('bond_ccy')==='KRW'?'KTB':strategy?'US':'KR');
 const m=strategy&&requested==='KR'?'KTB':requested;
 if(requested!==m){params.delete('curve');params.delete('scenario');}
 const method=params.get('curve_model')||'NS';setMarket(m);setModel(method);setParams(params);
 void fetchCurve(params,m,method,strategy&&params.get('selected')&&((m==='US'&&params.get('bond_ccy')==='USD')||(m==='KTB'&&params.get('bond_ccy')==='KRW'))?params.get('settlement')||'':'',null,!!params.get('curve'));
 return ()=>{ticket.current++};},[strategy]);
 function update(m=market,method=model,d=day,days:string[]|null=overlays){void fetchCurve(new URLSearchParams(p),m,method,d,days)}
 async function saveScenario(){
  if(!curve)return;const n=++ticket.current;setBusy(true);setError('');
  try{const pairs=nodes.split(',').map(pair=>{const bits=pair.trim().split(':');if(bits.length!==2||bits.some(b=>!b.trim()||!Number.isFinite(Number(b))))throw Error('노드는 만기:bp 형식으로 입력하세요');return {years:Number(bits[0]),bp:Number(bits[1])}});
   const s=await api('/scenarios',{curve_id:curve.id,nodes:pairs,spread_shock_bp:Number(spread)});if(n!==ticket.current)return;
   setSavedInputs({nodes,spread});const next=new URLSearchParams(p);next.set('scenario',s.id);history.replaceState(null,'','?'+next);setParams(next);
  }catch(e){if(n===ticket.current)setError((e as Error).message)}finally{if(n===ticket.current)setBusy(false)}
 }
 return <Workspace title={strategy?'운용 전략':'수익률 곡선'} sub={strategy?'Strategy Lab':'Yield Curves'} screen={strategy?'STR':'CRV'} params={p}>
 {strategy&&<div className="bond-toolbar"><a className="button" href="/strategies?method=transactions">국고채 실거래 백테스트 →</a></div>}
 <div className="curve-tools"><label>시장·자료<select value={market} disabled={busy} onChange={e=>{setMarket(e.target.value);setDates([]);update(e.target.value,model,'',null)}}>{!strategy&&<option value="KR">한국 · ECOS 지표금리</option>}<option value="KTB">한국 · 국고채 모형 할인곡선</option><option value="US">미국 · Treasury</option><option value="T06">합성 · T06</option></select></label>
 <label>관측일<select value={day} disabled={!dates.length||busy} onChange={e=>update(market,model,e.target.value,null)}>{dates.map(d=><option key={d}>{d}</option>)}</select></label>
 {!strategy&&<label>적합 방식<select value={model} disabled={busy} onChange={e=>{setModel(e.target.value);update(market,e.target.value)}}>{['points','NS','NSS'].map(v=><option key={v}>{v}</option>)}</select></label>}
 {!busy&&(market!=='T06'||error)&&<button onClick={()=>{const fresh=new URLSearchParams(p);for(const k of ['snapshot','curve','scenario','cutoff','as_of','market_snapshot','release'])fresh.delete(k);void fetchCurve(fresh,market,model,'',null)}}>최신 자료로 갱신</button>}{curve&&<span className="badge">{curve.source} · {curve.quote_kind} · {curve.mode}</span>}</div>
 {busy&&<p role="status">곡선 입력과 재가격 결과를 확인하고 있습니다…</p>}{error&&<p className="alert error" role="alert">{error}</p>}
 {curve&&<><p className="table-note">{curve.day} · {curve.currency} · {curve.reason}{curve.knowledge_cutoff&&' · 가용시각 '+new Date(curve.knowledge_cutoff).toLocaleString('ko-KR',{timeZone:'Asia/Seoul'})+' KST'}</p>
 {curve.market==='KR'&&<div className="curve-tools"><button disabled={busy} onClick={()=>update('KTB',model,day,overlays.filter(Boolean))}>국고채 할인곡선 구성 →</button></div>}
 {curve.market==='KTB'&&<div className="table-note">
  <strong>연구용 추정치</strong> · ECOS 8개 만기의 실제 YTM으로 연 3% 반기 이표 표준채 가격을 계산합니다. 로그 할인계수를 선형 보간하며, 1년 이내는 0~1년 구간을 사용합니다.
  {curve.approved&&<details className="master-import"><summary>표준채 재가격 검증 · 최대 오차 {curve.max_price_error?.toExponential(2)} / 100</summary>
   <Grid headers={['만기 (년)','지표 YTM %','표준채 가격 / 100','연속제로 %','재가격 차이']} rows={curve.calibration.map((v,i)=>[v.years,fmt(curve.points[i].rate_pct,3),fmt(v.price,6),fmt(curve.nodes[i].zero_pct,6),v.error.toExponential(2)])}/>
   <p>표준채는 계산용 가상 종목입니다. 오차는 모형이 입력 가격을 재현한 차이입니다. 실제 종목의 체결가는 사용하지 않습니다.</p>
  </details>}
 </div>}
 {strategy?children?.(curve,p):<>
 <div className="curve-layout"><Panel title="만기별 금리" unit="%"><Lines unit="년" lines={[{name:curve.day,points:curve.points.map(v=>[v.years,v.rate_pct])},...curve.overlays.map(o=>({name:o.day,points:o.points.map(v=>[v.years,v.rate_pct])})),...(curve.fit.rows.length?[{name:curve.fit.model,points:curve.fit.rows.map(v=>[v.years,v.fit_pct])}]:[])]}/></Panel>
 <Panel title="과거 관측 비교" unit="최대 3일"><div className="fields">{[0,1,2].map(i=><label key={i}>비교일 {i+1}<select value={overlays[i]||''} onChange={e=>{const next=[...overlays];next[i]=e.target.value;setOverlays(next)}}><option value="">선택 해제</option>{dates.filter(d=>d<day).map(d=><option key={d}>{d}</option>)}</select></label>)}<button disabled={busy} onClick={()=>update(market,model,day,Array.from(new Set(overlays.filter(Boolean))))}>비교 적용</button></div></Panel></div>
 <div className="curve-layout"><Panel title="관측·적합 잔차" unit={curve.fit.model+' · '+curve.fit.status+(curve.fit.rmse_bp!==undefined?' · RMSE '+fmt(curve.fit.rmse_bp,2)+' bp':'')}><Grid heatFrom={4} headers={['만기 (년)','관측 %','적합 %','잔차 bp',...curve.overlays.map(o=>o.day+' Δbp · '+o.shape)]} rows={curve.points.map(v=>{const f=curve.fit.rows.find(x=>x.years===v.years);return [fmt(v.years,2),fmt(v.rate_pct),fmt(f?.fit_pct??null),fmt(f?.residual_bp??null,2),...curve.overlays.map(o=>fmt(o.changes.find(x=>x.years===v.years)?.bp??null,2))]})}/></Panel>
 <Panel title="할인계수·선도" unit="로그 할인계수 선형보간">{curve.approved?<><Grid headers={['만기 (년)','DF','연속제로 %','직전 노드→만기 단리 %']} rows={curve.nodes.map(v=>[v.years,fmt(v.df,7),fmt(v.zero_pct),fmt(v.forward_pct)])}/><p className="table-note">최대 {curve.market==='KTB'?'표준채':'파채'} 가격 잔차 {curve.max_price_error?.toExponential(2)??'해당 없음'} / 100</p></>:<p className="empty">{curve.reason}</p>}</Panel></div>
 {curve.approved&&<Panel title="금리·스프레드 시나리오" unit="연속제로 충격"><div className="curve-tools"><label>만기(년):충격(bp)<input value={nodes} onChange={e=>setNodes(e.target.value)}/></label><label>Z-spread 충격 bp<input type="number" value={spread} onChange={e=>setSpread(e.target.value)}/></label><button disabled={busy} onClick={()=>setNodes('1:25')}>평행 +25bp</button><button disabled={busy} onClick={()=>setNodes(curve.market==='T06'?'1:-10, 2:10':'2:-10, 5:0, 10:10')}>트위스트</button><button disabled={busy} onClick={saveScenario}>시나리오 저장</button>{unsaved?<span role="status">변경한 충격을 저장하면 운용 전략에 적용됩니다.</span>:<a className="button" href={'/strategies?'+p}>운용 전략에서 열기 →</a>}</div>{p.get('scenario')&&<p className="table-note">저장된 시나리오 <code>{p.get('scenario')}</code></p>}</Panel>}</>}
 </>}</Workspace>
}
