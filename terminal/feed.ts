type Delta = [string,string,string] | null;
type Point = [string,string,string,string,Delta[],string,string?];
type Series = {name:string,source:string,market:string,kind:string,months:number,url:string,points:Point[]};
type Bundle = {version:string,updated:string,series:Record<string,Series>,spreads:Record<string,Series & {legs:string[]}>,events:string[][],notice:string,closures:Record<string,string[]>};
import type {MarketRow,Overview,Spread,Event} from './contracts';
import schedule from './calendar.json';

export const names:Record<string,string>={ecos:'한국은행 ECOS',bok:'한국은행',nyfed:'NY Fed',krx_public:'국채전문유통시장',treasury:'US Treasury'};
const repository='ssungjupark/fixed-income-terminal-public';
const validCommit=(s:string)=>/^[a-f0-9]{40}$/.test(s);
export async function readFeed(revision:string|null) {
 const read=async(url:string)=>{
  const r=await fetch(url,{cache:'no-cache',signal:AbortSignal.timeout(10000)});
  if(!r.ok)throw Error('공개 스냅숏 조회 실패');
  return r.json();
 };
 const remote=async()=>{
  const sha=revision||((await read('https://api.github.com/repos/'+repository+'/commits?path=site/data/terminal.json&per_page=1'))[0]?.sha);
  if(!sha||!validCommit(sha))throw Error('스냅숏 주소 오류');
  return {feed:await read('https://raw.githubusercontent.com/'+repository+'/'+sha+'/site/data/terminal.json') as Bundle,sha};
 };
 const local=async()=>({feed:await read('/data/terminal.json') as Bundle,sha:document.querySelector<HTMLMetaElement>('meta[name=release]')?.content||''});
 const results=await Promise.allSettled([remote(),local()]);
 const values=results.flatMap(r=>r.status==='fulfilled'&&r.value.feed.series?.US_T120&&(!revision||r.value.sha===revision)?[r.value]:[]);
 if(!values.length)throw Error('요청한 공개 스냅숏을 불러올 수 없습니다.');
 return values.sort((a,b)=>b.feed.updated.localeCompare(a.feed.updated))[0];
}
export type Decision = {low:string,high:string|null,bp:string|null,announced:string|null,effective:string|null,url:string};
export type Decisions = Partial<Record<'US'|'KR',Decision|null>>;
type LivePatch = {
 base:string,version:string,checked:string,sources:Record<string,string|null>,
 series:Record<string,Point[]>,spreads:Record<string,Point[]>,policies:Decisions
};
export async function checkSources(base:Bundle) {
 const response=await fetch('/api/latest?base='+base.version,{cache:'no-store',signal:AbortSignal.timeout(42000)});
 if(!response.ok)throw Error('원천 조회 서비스 연결 실패');
 const patch:LivePatch=await response.json();
 if(patch.base!==base.version||!Number.isFinite(Date.parse(patch.checked)))throw Error('원천 응답 기준 불일치');
 const feed={...base,series:{...base.series},spreads:{...base.spreads},version:patch.version,
  updated:patch.version===base.version?base.updated:patch.checked};
 for(const group of ['series','spreads'] as const){
  for(const [key,tail] of Object.entries(patch[group])){
   const series=feed[group][key];
   if(!series||!tail.length)throw Error('원천 계열 불일치');
   const points=[...series.points.filter(p=>p[0]<tail[0][0]),...tail];
   feed[group][key]={...series,points};
  }
 }
 return {feed,checked:patch.checked,sources:patch.sources,policies:patch.policies??{}};
}
function elapsed(start:string,end:string,holidays:Set<string>){
 const d=new Date(start+'T12:00:00Z');let count=0;
 for(d.setUTCDate(d.getUTCDate()+1);d.toISOString().slice(0,10)<=end;d.setUTCDate(d.getUTCDate()+1)){
  if(d.getUTCDay()%6!==0&&!holidays.has(d.toISOString().slice(0,10)))count++;
 }
 return count;
}
function row(feed:Bundle,id:string,s:Series,p:Point,asof:string):MarketRow{
 const [day,pct,effective,captured,deltas,decimal]=p;
 const lag=elapsed(day,asof,new Set(feed.closures[s.market]));
 const changes=Object.fromEntries(['d1','w1','m1','ytd'].map((k,i)=>{
  const d=deltas[i];return [k,{bp:d?.[1]??null,baseline_date:d?.[0]??null,baseline_value:d?.[2]??null,
   current_date:day,target_date:null,reason:d?null:'허용 공백 내 비교값 없음'}];
 }));
 return {series_id:id,id:Number(day.replaceAll('-','')),name:id.startsWith('US_TARGET_')?s.name+' · EFFR 관측일':s.name,source_id:s.source,market:s.market,
  currency:s.market==='KR'?'KRW':'USD',quote_kind:s.kind,tenor_months:s.months,frequency:'daily',obs_date:day,
  effective_date:effective,rate_pct:pct,value:decimal,changes,available_at:captured,ingested_at:captured,event_at:null,
  quality:s.source==='bok'?'정책 결정 효력 기준':'공식 원표 관측',availability_basis:'공개 원표 수집 시각 기준 · 최초 공표 빈티지 미확인',
  stale:lag>5,lag_business_days:lag,pit_eligible:false,private_view:'allow',private_export:'allow',
  revision:1,sha256:feed.version,request_redacted:s.url,terms_url:s.url,notice:'',evidence_kind:'official_response',break_before:false};
}
const last=(s:Series,d:string)=>s.points.findLast(p=>p[0]<=d);
export function overview(feed:Bundle,asof:string,market:string):Overview {
 const show=(s:Series)=>market==='ALL'||market===s.market;
 const observations=Object.entries(feed.series).flatMap(([id,s])=>{
  const p=last(s,asof);return show(s)&&p?[row(feed,id,s,p,asof)]:[];
 }).sort((a,b)=>a.market.localeCompare(b.market)||a.source_id.localeCompare(b.source_id)||(a.tenor_months||0)-(b.tenor_months||0)||a.name.localeCompare(b.name));
 const spreads:Spread[]=Object.entries(feed.spreads).flatMap(([id,s])=>{
  const p=last(s,asof);if(!show(s)||!p)return [];
  const r=row(feed,id,s,p,asof);
  return [{series_id:id,market:s.market,name:s.name,obs_date:p[0],spread_bp:p[6]??String(Number(p[1])*100),
   reason:'동일 관측일의 두 금리를 비교합니다.',changes:r.changes,legs:s.legs.map(key=>{
    const leg=feed.series[key];return row(feed,key,leg,last(leg,p[0])!,asof);
   })}];
 });
 const missing=Object.entries(feed.series).filter(([,s])=>show(s)&&!last(s,asof)).map(([series_id,s])=>({series_id,name:s.name,market:s.market,source_id:s.source,reason:'해당 기준일에 관측이 없습니다.'}));
 return {observations,spreads,missing,coverage:{available_series:observations.length,requested_series:observations.length+missing.length},
 history_warning:'최초 공표 빈티지가 입증되지 않은 자료입니다. 실제 과거 전략 신호로 사용할 수 없습니다.',
 notices:[...(market==='KR'?[]:[feed.notice]),...(market==='US'||!feed.series.KR_AA3?[]:['자료: 한국은행 ECOS, 한국은행 기준금리(722Y001)·시장금리(일별, 817Y002). 출처표시 · 비상업 연구용.']), '금리 변화와 스프레드는 Fixed Income Terminal의 계산값입니다.']};
}
export function history(feed:Bundle,id:string,asof:string,range:string){
 const s=feed.series[id];if(!s)return [];
 const points=s.points.filter(p=>p[0]<=asof);
 const final=points.at(-1);if(!final)return [];
 const start=new Date(final[0]+'T12:00:00Z');
 const day=start.getUTCDate();start.setUTCDate(1);start.setUTCMonth(start.getUTCMonth()-(range==='1M'?1:3));
 const endOfMonth=new Date(Date.UTC(start.getUTCFullYear(),start.getUTCMonth()+1,0)).getUTCDate();
 start.setUTCDate(Math.min(day,endOfMonth));
 const closed=new Set(feed.closures[s.market]);
 return points.filter(p=>range==='ALL'||p[0]>=start.toISOString().slice(0,10)).map((p,i,arr)=>{
  const r=row(feed,id,s,p,p[0]);r.break_before=i>0&&elapsed(arr[i-1][0],p[0],closed)>1;return r;
 });
}
export function events(feed:Bundle,day:string):Event[]{
 const end=new Date(day+'T12:00:00Z');end.setUTCDate(end.getUTCDate()+120);
 const dated=schedule.filter(e=>e.scheduled_date>=day&&e.scheduled_date<=end.toISOString().slice(0,10));
 return [...dated,...feed.events.map(([market,name,url])=>({market,name,url,status:'공식 일정 원문'}))] as Event[];
}
