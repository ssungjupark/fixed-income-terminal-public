import {useEffect,useState} from 'react';
import {checkSources,readFeed,overview,names} from '../../feed';
import type {MarketRow} from '../../contracts';
import {Panel,Grid} from '../curves/lab';
import {fmt,today} from '../bonds/workspace';

export default function FundingRates({params,day,setDay}:{
 params:URLSearchParams;day:string;setDay:(d:string)=>void
}){
 const [rows,setRows]=useState<MarketRow[]>([]);
 const [notice,setNotice]=useState('');
 const [error,setError]=useState('');
 const [revision,reload]=useState(0);
 const [busy,setBusy]=useState(true);
 const pinned=params.get('market_snapshot');
 useEffect(()=>{
  if(!day)return;
  let active=true;
  async function load(){
   setBusy(true);setError('');setNotice('');setRows([]);
   let {feed}=await readFeed(params.get('release'));
   if(pinned&&feed.version!==pinned)throw Error('고정한 시장 자료를 찾을 수 없습니다.');
   let text='공개 저장본';
   if(!pinned&&day===today()){
    try{
     const update=await checkSources(feed);
     feed=update.feed;
     text='원천 조회 '+new Date(update.checked).toLocaleString('ko-KR',{timeZone:'Asia/Seoul'})+' KST · 각 지표의 관측일과 수집 시각 확인';
     if(Object.values(update.sources).some(v=>!v))text+=' · 미응답 원천은 저장본 사용';
    }catch{text='원천 조회 실패 · 공개 저장본 사용';}
   }
   if(!active)return;
   setRows(overview(feed,day,'ALL').observations.filter(r=>['KR_KOFR','US_SOFR','KR_CALL','US_EFFR'].includes(r.series_id)));
   setNotice(text);
  }
  load().catch(e=>{if(active)setError(e.message);}).finally(()=>{if(active)setBusy(false);});
  return ()=>{active=false;};
 },[params,pinned,day,revision]);
 return <Panel title="한·미 익일물 조달금리" unit="최신 개정 이력">
  <div className="curve-tools"><label>기준일<input type="date" max={pinned?params.get('as_of')||today():today()} value={day}
   onChange={e=>{if(e.target.value)setDay(e.target.value)}}/></label>
   <button disabled={busy} onClick={()=>reload(v=>v+1)}>다시 조회</button>
   <a className="button" href="/market?selected=KR_KOFR">시장 시계열 →</a></div>
  {busy&&<p role="status" className="pt-note">원천과 관측일을 확인하고 있습니다…</p>}
  {error&&<p role="alert" className="pt-note">{error}</p>}
  {!busy&&!error&&(rows.length?<Grid headers={['금리','통화','관측일','연 %','전일 bp','비교일','전주 bp','비교일','출처','수집 시각 KST']}
   rows={rows.map(r=>[r.name,r.currency,r.obs_date,fmt(r.rate_pct,3),fmt(r.changes.d1.bp,1),r.changes.d1.baseline_date||'—',
    fmt(r.changes.w1.bp,1),r.changes.w1.baseline_date||'—',names[r.source_id],
    new Date(r.ingested_at).toLocaleString('ko-KR',{timeZone:'Asia/Seoul'})])}/>:
   <p className="empty">해당 기준일까지 수집된 관측값이 없습니다.</p>)}
  <p className="pt-note">{notice}</p>
  <p className="pt-note">KOFR·SOFR는 담보 익일물 지표입니다. 콜금리·EFFR는 무담보 비교 지표입니다. 각 약정의 조달금리는 거래 조건에서 직접 입력합니다.</p>
 </Panel>;
}
