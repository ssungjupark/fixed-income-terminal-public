import {useEffect,useRef,useState} from 'react';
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
  다음 공시 예정 {next?<time dateTime={new Date(next).toISOString()}>{formatSofrPublication(next)}경</time>:'일정 확인 필요'} ↗
 </a>;
}

const quotePage='https://www.tradingview.com/symbols/TVC-US10Y/';

export function TreasuryIntraday({dark}:{dark:boolean}){
 const host=useRef<HTMLDivElement>(null);
 const [failed,setFailed]=useState(false);
 useEffect(()=>{
  const target=host.current;
  if(!target)return;
  setFailed(false);
  const container=document.createElement('div');
  container.className='tradingview-widget-container';
  const widget=document.createElement('div');
  widget.className='tradingview-widget-container__widget';
  const script=document.createElement('script');
  script.src='https://s3.tradingview.com/external-embedding/embed-widget-single-quote.js';
  script.async=true;
  script.textContent=JSON.stringify({symbol:'TVC:US10Y',width:'100%',colorTheme:dark?'dark':'light',isTransparent:true,locale:'kr'});
  script.onerror=()=>setFailed(true);
  container.append(widget,script);
  target.replaceChildren(container);
  return ()=>{script.onerror=null;container.remove();};
 },[dark]);
 return <section className="intraday" aria-label="미국 국채 10년 장중 수익률">
  <span>장중 수익률 (%)</span>
  <div ref={host}/>
  <a href={quotePage} target="_blank" rel="noopener noreferrer">{failed?'장중 시세 연결 실패 · 원문 열기':'US10Y 장중 시세 · TradingView ↗'}</a>
 </section>;
}
