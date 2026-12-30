import {useEffect,useState} from 'react';
import {pairUrl} from './source';

type Point={day:string;grade:string;delta:number|null};
type Row={key:string;isin:string;name:string;series:{agency:string;points:Point[]}[];changes:(Point&{agency:string;previous:string})[];
 flags:string[];pressure:string[];metrics:{label:string;now:number|null;before:number|null;change:number|null;alert:boolean}[];
 due:number;total:number;share:number;cash:number|null;cfo:number|null;previousFlow:number|null;end:string;checked:string;scope:string;current:string;prior:string|null;receipt:string|null};
const n=(v:number|null)=>v==null?'—':v.toLocaleString('ko-KR',{maximumFractionDigits:2});
const link=(no:string|null,text:string)=>no&&<a href={'https://dart.fss.or.kr/dsaf001/main.do?rcpNo='+no} target="_blank" rel="noreferrer">{text} ↗</a>;
const warn='#f5b76a';
const filters:[string,(r:Row)=>boolean][]=[
 ['전체',()=>true],['등급 하락 이력',r=>r.changes.some(c=>Number(c.delta)<0)],['상승 이력',r=>r.changes.some(c=>Number(c.delta)>0)],
 ['재무 악화',r=>!!r.flags.length],['차환 부담',r=>!!r.pressure.length],['등급 미확인',r=>!r.series.length]
];
function Detail({r,select}:{r:Row;select:(s:string)=>void}){
 return <div style={{minWidth:0}}>
 <div className="cr-head"><h2>{r.name}</h2><button onClick={()=>select(r.isin)}>발행 종목 보기 ↓</button>{link(r.receipt,'등급 공시')}</div>
 <p>국내 회사채 · 평가사별 마지막 확인 등급과 변동 이력 · 공시 표본 기준</p>
 {!r.series.length&&<p>대조 가능한 회사채 등급 기록 없음</p>}
 {r.series.map(s=>{const last=s.points[s.points.length-1];return <details key={s.agency} style={{padding:'5px 14px'}}>
  <summary style={{cursor:'pointer'}}>{s.agency}　<b>{last.grade}</b>　{last.day} · {s.points.length}건</summary>
  <dl>{s.points.slice().reverse().map(p=><div key={p.day}><dt>{p.day}</dt><dd>{p.grade} {p.delta==null?'최초 관측':p.delta===0?'유지':p.delta>0?'▲ 상향':'▼ 하향'}</dd></div>)}</dl>
 </details>})}
 {r.changes.map(c=><p key={c.agency+c.day} style={{color:Number(c.delta)<0?warn:'var(--accent)',paddingBlock:3}}>{c.day}　{c.agency}　{c.previous} → {c.grade}</p>)}
 <div className="cr-head"><strong>전년 동기 비교 · {r.scope}</strong>{link(r.prior,'전년')}{link(r.current,r.end)}</div>
 <dl>{r.metrics.map(m=><div key={m.label}><dt>{m.label} (%)</dt><dd style={{color:m.alert?warn:undefined}}>{n(m.before)} → {n(m.now)} {m.change!=null&&' ('+(m.change>0?'+':'')+n(m.change)+'%p)'}</dd></div>)}
 <div><dt>누적 영업현금흐름 (억)</dt><dd>{n(r.previousFlow)} → {n(r.cfo)}</dd></div>
 <div><dt>1년 만기 / 발행액 (억)</dt><dd>{n(r.due)} / {n(r.total)} · {n(r.share)}%</dd></div>
 <div><dt>현금 및 현금성자산 (억)</dt><dd>{n(r.cash)}</dd></div></dl>
 <p>공시 확인 {r.checked} · {r.prior?'항목별 미확인 값은 — 표시':'동일 기준 전년 공시 미확인'}</p>
 </div>
}
export function Watch({identity,select}:{identity?:string;select:(s:string)=>void}){
 const [opened,open]=useState(false),[data,set]=useState<{day:string;rows:Row[]}>(),[error,fail]=useState(false);
 const [idx,filter]=useState(0),[q,search]=useState(''),[key,pick]=useState('');
 useEffect(()=>{
  if(!opened||data)return;
  const c=new AbortController();fail(false);
  fetch(pairUrl?'/api/issues?watch=1':'/api/v1/credit/watch',{signal:c.signal}).then(async res=>{
   const v=await res.json();if(!res.ok||!v.day||!Array.isArray(v.rows))throw Error();set(v)
  }).catch(()=>{if(!c.signal.aborted)fail(true)});
  return ()=>c.abort()
 },[opened,data]);
 const rows=data?.rows||[],list=rows.filter(r=>filters[idx][1](r)&&r.name.toLowerCase().includes(q.trim().toLowerCase()));
 const current=list.find(r=>r.key===(key||identity))||list[0];
 return <section className="panel watch" style={{minWidth:0}}>
 <div className="cr-head"><button aria-expanded={opened} onClick={()=>{open(!opened);pick('');search('');filter(0)}}>{opened?'− 접기':'+ 신용위험 모니터링'}</button>
 <strong>등급 변동 · 재무 악화 · 차환 부담</strong>{data&&<span>발행 기준 {data.day} · {rows.length}개사</span>}</div>
 {opened&&(error?<p>조회 실패 · 접었다가 다시 열어주세요.</p>:!data?<p>발행사 공시 대조 중…</p>:<>
 <div className="cr-head">{filters.map(([label,test],i)=><button key={label} aria-pressed={idx===i} onClick={()=>{filter(i);pick('')}}>{label} {rows.filter(test).length}</button>)}
 <input aria-label="위험 분석 발행사" placeholder="발행사 검색" value={q} onChange={e=>{search(e.target.value);pick('')}}/></div>
 {identity&&!key&&!idx&&!q&&!rows.some(r=>r.key===identity)&&<p>현재 종목은 분석 표본에 없습니다. 아래는 다른 발행사입니다.</p>}
 {!current?<p>일치하는 발행사가 없습니다.</p>:<div className="cr-grid">
 <div className="table-wrap" style={{maxHeight:440}}><table><thead><tr>{['발행사','최근 확인 변동','재무 악화','차환 부담','1년 만기 억','비중 %'].map(x=><th key={x}>{x}</th>)}</tr></thead>
 <tbody>{list.map(r=>{const c=r.changes[0];return <tr key={r.key} className={current===r?'selected':''} onClick={()=>pick(r.key)}>
 <td><button>{r.name}</button></td><td style={{color:c&&Number(c.delta)<0?warn:undefined}}>{c?c.day+' '+c.previous+' → '+c.grade:r.series.some(s=>s.points.length>1)?'변동 미관측':'자료 부족'}</td>
 <td style={{color:r.flags.length?warn:undefined}}>{r.flags.join(' · ')||(r.prior?'—':'비교 불가')}</td><td style={{color:r.pressure.length?warn:undefined}}>{r.pressure.join(' · ')||'—'}</td>
 <td>{n(r.due)}</td><td>{n(r.share)}</td></tr>})}</tbody></table></div>
 <Detail r={current} select={s=>{select(s);open(false);requestAnimationFrame(()=>document.querySelector('.credit input[type=search]')?.scrollIntoView({block:'center'}))}}/></div>}
 <p>자체 점검 기준 · 부채비율 +20%p 이상, 유동비율 −20%p 이하, 영업이익률 −2%p 이하 또는 영업현금흐름 음전. 12개월 내 만기가 원화 일반회사채 발행액의 50% 이상이면 만기 집중, 공시 현금 및 현금성자산보다 크면 현금 초과로 표시합니다.</p>
 <p>등급은 발행사 공시에서 같은 평가사의 회사채만 비교합니다. 과거 변동 이력이며 실시간 등급이 아닙니다. 발행액은 조기상환 전 금액이며 연결 현금은 종속회사를 포함합니다. 미확인 자료는 판정에서 제외하며 신용등급이나 상환 가능성을 예측하지 않습니다.</p>
 </>)}</section>
}
