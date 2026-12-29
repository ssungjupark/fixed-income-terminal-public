'use client';
import {useEffect,useRef,useState} from 'react';
import {api,fmt} from '../bonds/workspace';

type Row={name:string;alias:string;isin:string;issuer:string;ytm:number|null;volume:string;maturity:string;years:number;gov:number|null;lower:number|null;upper:number|null;spread:number|null;relative:number|null;fair:number|null;reason:string;peers:string[];plain:boolean};
type Result={day:string;nodes:number[][];rows:Row[]};
const n=(v:number|null,d=2)=>v===null?'—':fmt(v,d);
const signed=(v:number|null)=>v===null?'—':(v>0?'+':'')+fmt(v,2);
const clean=(x:string)=>x.replace(/\s/g,'').toUpperCase();

function Curve({data,row,mode}:{data:Result;row:Row;mode:boolean}){
 const host=useRef<HTMLDivElement>(null);
 useEffect(()=>{
  let gone=false,release=()=>{};
  import('echarts').then(ec=>{
   if(gone||!host.current)return;
   const c=ec.init(host.current),axis={axisLabel:{color:'#8da4b2'},splitLine:{lineStyle:{color:'#8294aa30'}}};
   const points=data.rows.filter(x=>x.issuer===row.issuer&&x.plain&&(mode?x.spread:x.ytm)!==null).sort((a,b)=>a.years-b.years);
   const max=Math.max(1,...points.map(x=>x.years));
   const end=data.nodes.find(([t])=>t>=max)?.[0]||50;
   const unique=points.filter(x=>points.filter(y=>x.maturity===y.maturity).length===1);
   const v=(x:Row)=>mode?x.spread:x.ytm;
   c.setOption({animation:false,grid:{top:40,left:62,right:24,bottom:38},tooltip:{trigger:'item',renderMode:'richText',confine:true,formatter:(a:any)=>(a.data.name||a.seriesName)+'\n'+n(a.value[0])+'년 · '+n(a.value[1],3)+(mode?' bp':'%')},
   xAxis:{...axis,type:'value',min:0,max:Math.ceil(max*1.08*10)/10,axisLabel:{color:'#8da4b2',formatter:'{value}년'}},
   yAxis:{...axis,type:'value',scale:true,name:mode?'G-spread · bp':'수익률 %'},
   series:[
    ...(!mode&&max>=1?[{type:'line',name:'국고채',color:'#e5a34a',lineStyle:{type:'dashed'},data:data.nodes.filter(([t])=>t<=end)}]:[]),
    {type:'line',showSymbol:false,silent:true,color:'#65bdb4',data:unique.map(x=>[x.years,v(x)])},
    {type:'scatter',symbolSize:10,data:points.map(x=>({value:[x.years,v(x)],name:x.name,itemStyle:{color:x===row?'#ed8950':'#62cfbe'}}))}]});
   const o=new ResizeObserver(()=>c.resize());o.observe(host.current);release=()=>{o.disconnect();c.dispose()};
  });return ()=>{gone=true;release()}
 },[data,row,mode]);
 return <div role="img" aria-label="발행사별 수익률 곡선" style={{height:246}} ref={host}/>;
}

export function Spreads({tape,master}:{tape:any;master:any}){
 const [data,set]=useState<Result>(),[error,fail]=useState(''),[q,search]=useState(''),[issuer,choose]=useState(''),[filter,mode]=useState('valid'),[threshold,limit]=useState('5'),[selected,pick]=useState(''),[min,volume]=useState(''),[chart,toggle]=useState(false),[sort,order]=useState('relative');
 useEffect(()=>{
  if(!tape?.day||!master)return;
  let ignore=false;
  const codes=new Set(tape.rows.map((x:any)=>x.isin));
  api('/credit/spreads',{day:tape.day,quotes:tape.rows,terms:master.rows.filter((x:any)=>codes.has(x.isin))}).then(r=>{if(!ignore)set(r)}).catch(e=>{if(!ignore)fail(e.message)});
  return ()=>{ignore=true};
 },[tape,master]);
 if(!tape?.day||!master)return <p>분석하려면 개인 시세를 연결하고 거래일 및 발행정보를 확인하세요.</p>;
 if(error)return <p role="alert">{error} · 같은 날짜의 원천 자료를 확인하세요.</p>;
 if(!data)return <p role="status">한국은행 ECOS 국고채 곡선과 종목별 거래금리 대사 중…</p>;
 const band=Math.max(0,Number(threshold)||0);
 const cheap=(r:Row)=>r.relative!==null&&r.relative>0&&r.relative>=band;
 const label=(r:Row)=>r.reason||(cheap(r)?'저평가 후보':r.relative!==null&&r.relative<0&&-r.relative>=band?'고평가 후보':'중립');
 const rows=data.rows;
 const pool=rows.filter(x=>(!issuer||issuer===x.issuer)&&clean([x.name,x.isin,x.issuer,x.alias].join(' ')).includes(clean(q))&&Number(x.volume)>=Number(min));
 const visible=pool.filter(x=>filter==='all'||(filter==='valid'?x.spread!==null:filter==='cheap'?cheap(x):x.relative!==null));
 const value=(x:Row)=>sort==='volume'?Number(x.volume):sort==='years'?-x.years:(sort==='relative'?x.relative:x.spread)??-Infinity;
 visible.sort((a,b)=>value(b)-value(a)||a.years-b.years);
 const selectedRow=visible.find(x=>x.isin===selected)||visible[0];
 const focus=selectedRow||rows.find(x=>issuer===x.issuer&&x.plain);
 const points=rows.filter(x=>x.issuer===focus?.issuer&&x.plain&&x.ytm!==null&&(!chart||x.spread!==null));
 const issuers=[...new Set(rows.map(x=>x.issuer))].sort((a,b)=>a.localeCompare(b,'ko'));
 return <div className="cs-desk">
 <section className="panel"><div className="cr-head"><b>{data.day} · 국고채 대비 G-spread</b><span>한국은행 ECOS 817Y002 · 선형 보간</span></div>
 <div className="cr-head">{data.nodes.map(([y,v])=><span key={y}>{y}년 <b>{n(v,3)}%</b></span>)}</div>
 <div className="cr-head">{[['valid','스프레드',pool.filter(x=>x.spread!==null).length],['relative','상대평가 가능',pool.filter(x=>x.relative!==null).length],['cheap','저평가 후보',pool.filter(cheap).length],['all','제외 포함',pool.length]].map(([k,v,count])=><button key={k} aria-pressed={filter===k} onClick={()=>mode(String(k))}>{v} {count}</button>)}</div>
 <div className="cr-head"><input type="search" aria-label="스프레드 검색" placeholder="발행사 · 종목명 · ISIN" value={q} onChange={e=>search(e.target.value)}/>
 <select aria-label="발행사 선택" style={{maxWidth:'100%'}} value={issuer} onChange={e=>{choose(e.target.value);mode('all');search('');pick('')}}><option value="">전체 발행사</option>{issuers.map(v=><option key={v}>{v}</option>)}</select>
 <label>괴리 기준 bp <input type="number" min="0" step="0.5" value={threshold} onChange={e=>limit(e.target.value)}/></label>
 <label>최소 거래량 <input type="number" min="0" value={min} onChange={e=>volume(e.target.value)}/></label>
 <select aria-label="스프레드 정렬" value={sort} onChange={e=>order(e.target.value)}><option value="relative">괴리 ↓</option><option value="spread">G-spread ↓</option><option value="years">만기 ↑</option><option value="volume">거래량 ↓</option></select>
 <button onClick={()=>{choose('');search('');volume('');limit('5');mode('valid');order('relative');pick('')}}>초기화</button></div></section>
 <div className="cr-grid"><section className="panel"><div className="table-wrap"><table>
 <thead><tr>{['회사채 / ISIN','잔존 년','YTM %','국고 %','G-spread bp','비교 bp','괴리 bp','판정','거래량'].map(h=><th key={h}>{h}</th>)}</tr></thead>
 <tbody>{visible.map(x=><tr key={x.isin} className={x===selectedRow?'selected':''} onClick={()=>pick(x.isin)}><td><button>{x.name}</button><small>{x.isin}</small></td><td>{n(x.years,3)}</td><td>{n(x.ytm,3)}</td><td>{n(x.gov,3)}</td><td><b>{signed(x.spread)}</b></td><td>{signed(x.fair)}</td><td>{signed(x.relative)}</td><td>{cheap(x)?<b>{label(x)}</b>:label(x)}</td><td>{Number(x.volume).toLocaleString('ko-KR')}</td></tr>)}</tbody>
 </table></div>{!visible.length&&<p>조건을 충족한 종목이 없습니다. 표본과 괴리 기준을 확인하세요.</p>}</section>
 {focus&&<aside className="panel"><div className="panel-heading"><h2>{focus.issuer}</h2></div>
 <div className="cr-head"><button aria-pressed={!chart} onClick={()=>toggle(false)}>수익률 곡선</button><button aria-pressed={chart} onClick={()=>toggle(true)}>G-spread</button></div>
 {points.length>0&&<Curve data={data} row={focus} mode={chart}/>}
 <p>동일 발행사 {points.length}개 관측 · {points.length<2?'곡선 표본 부족':'청록색 회사채'}{!chart?' · 점선 국고채':''} · 전체 거래 기준</p>
 <p><b>{focus.name}</b><br/>{focus.isin} · 만기 {focus.maturity}<br/>{focus.gov!==null?'국고채 '+focus.lower+'~'+focus.upper+'년 · '+n(focus.gov,4)+'%':'국고채 보간 범위 밖'}<br/>괴리 {signed(focus.relative)} bp · {label(focus)}</p>
 {focus.peers.length>0&&<><p>비교에 사용한 종목</p>{focus.peers.map(code=>{const x=rows.find(y=>y.isin===code)!;return <p key={code}>{x.name} · {n(x.years,3)}년 · {signed(x.spread)} bp</p>})}</>}
 </aside>}</div>
 <details><summary style={{cursor:'pointer'}}>산출 기준 및 제외 사유</summary><p>거래일부터 만기까지 일수 ÷ 365.25로 잔존연수를 계산합니다. 같은 날 국고채 1~50년 금리를 선형 보간해 회사채 종가 수익률에서 차감합니다. 범위 밖은 외삽하지 않습니다. 발행사 곡선은 거래가 있는 만기를 연결한 관측선입니다.</p>
 <p>대상 종목을 제외한 동일 발행사명의 인접한 양쪽 만기 스프레드를 보간합니다. 동일 만기 비교물이 2개 이상이면 중앙값을 씁니다. 괴리는 실제 스프레드에서 비교 스프레드를 뺀 값입니다. 양의 괴리가 기준 이상이면 저평가 후보입니다. 검색과 거래량 필터는 표시에만 적용합니다.</p>
 <p>고정 이표채 중 명칭에서 사모·옵션·후순위 등을 식별한 종목은 제외합니다. 발행사명과 명칭만으로 보증·선순위·구조·유동성 차이를 모두 구분할 수 없습니다. 과거 조회에도 현재 발행목록을 사용합니다.</p></details>
 </div>
}
