import {useEffect,useState} from 'react';
import {formatSofrPublication,nextSofrPublication} from './sofr';

export function SofrSchedule({closures}:{closures:string[]}){
 const [now,setNow]=useState(Date.now);
 const next=nextSofrPublication(now,closures);
 useEffect(()=>{
  if(next==null)return;
  const timer=window.setTimeout(()=>setNow(Date.now()),Math.max(0,next-Date.now())+50);
  const resume=()=>{if(!document.hidden)setNow(Date.now());};
  document.addEventListener('visibilitychange',resume);
  return ()=>{window.clearTimeout(timer);document.removeEventListener('visibilitychange',resume);};
 },[next]);
 return <a href="https://www.newyorkfed.org/markets/reference-rates/sofr" target="_blank" rel="noreferrer">
  다음 공시 예정 {next?<time dateTime={new Date(next).toISOString()}>{formatSofrPublication(next)}</time>:'일정 확인 필요'} ↗
 </a>;
}
