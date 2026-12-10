const nyHour = new Intl.DateTimeFormat('en-US', {timeZone:'America/New_York',hour:'numeric',hourCycle:'h23'});
const seoulTime = new Intl.DateTimeFormat('ko-KR', {
 timeZone:'Asia/Seoul',month:'long',day:'numeric',weekday:'short',hour:'2-digit',minute:'2-digit',hourCycle:'h23'
});

export function nextSofrPublication(now:number, closures:string[]):number|null {
 const closed=new Set(closures);
 const lastCalendarDay=closures.at(-1);
 const day=new Date(now);
 day.setUTCHours(12,0,0,0);
 for(let i=0;i<15;i++,day.setUTCDate(day.getUTCDate()+1)){
  const stamp=day.toISOString().slice(0,10);
  if(!lastCalendarDay||stamp>lastCalendarDay)return null;
  // SIFMA keeps the preceding Friday open when January 1 falls on a Saturday.
  const newYearEve=day.getUTCDay()===5&&stamp.endsWith('-12-31');
  if(day.getUTCDay()%6===0||(closed.has(stamp)&&!newYearEve))continue;
  // Noon UTC is on the same New York date in both summer and winter.
  const release=day.getTime()+(8-Number(nyHour.format(day)))*3600000;
  if(release>now)return release;
 }
 return null;
}

export function formatSofrPublication(stamp:number){
 return seoulTime.format(stamp)+'경 (한국시간)';
}
