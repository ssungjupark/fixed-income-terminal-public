import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {build} from 'esbuild';
const compiled=await build({entryPoints:['terminal/feed.ts'],bundle:true,format:'esm',write:false});
const {overview,history,events}=await import('data:text/javascript;base64,'+Buffer.from(compiled.outputFiles[0].contents).toString('base64'));
const feed=JSON.parse(await readFile('site/data/terminal.json','utf8'));
const calendarBuild=await build({entryPoints:['terminal/sofr.ts'],bundle:true,format:'esm',write:false});
const {nextSofrPublication}=await import('data:text/javascript;base64,'+Buffer.from(calendarBuild.outputFiles[0].contents).toString('base64'));
for(const [now,next] of [
 ['2026-12-10T01:00Z','2026-12-10T13:00Z'], // 22:00 Seoul
 ['2026-12-10T13:00Z','2026-12-11T13:00Z'],
 ['2026-03-06T13:01Z','2026-03-09T12:00Z'], // DST starts over the weekend
 ['2026-10-30T12:01Z','2026-11-02T13:00Z'],
 ['2026-04-02T13:00Z','2026-04-06T12:00Z'], // NY Fed Good Friday exception
 ['2026-07-02T13:00Z','2026-07-06T12:00Z'],
 ['2026-12-23T14:00Z','2026-12-24T13:00Z'], // early close still publishes
 ['2026-12-24T14:00Z','2026-12-28T13:00Z'],
 ['2027-12-30T14:00Z','2027-12-31T13:00Z']
])assert.equal(nextSofrPublication(Date.parse(now),feed.closures.US),Date.parse(next),now);
const at=(date,market)=>overview(feed,date,market).observations;
// Treasury annual CSVs: the market chart must include the interior of each year.
const tenYears=history(feed,'US_T120','2025-12-31','ALL');
for(const [year,count] of [['2024',250],['2025',249]]){
 assert.equal(tenYears.filter(p=>p.obs_date.startsWith(year)).length,count);
}
for(const [date,pct] of [['2024-06-28',4.36],['2025-06-30',4.24],['2025-11-28',4.02]]){
 const row=tenYears.find(p=>p.obs_date===date);
 assert.equal(Number(row?.rate_pct),pct);
}
const dec1=tenYears.find(p=>p.obs_date==='2025-12-01');
assert.equal(dec1.break_before,false);
assert.equal(dec1.changes.d1.baseline_date,'2025-11-28');
assert.equal(Number(dec1.changes.d1.bp),7);
assert.equal(Number(at('2024-01-03','US').find(r=>r.series_id==='US_T120').rate_pct),3.91);
const snapshot=at('2026-12-07','ALL');
for(const id of ['KR_POLICY','US_T120','US_SOFR','US_TARGET_LOW','US_TARGET_HIGH'])assert.ok(snapshot.find(r=>r.series_id===id));
const us=snapshot.find(r=>r.series_id==='US_T120');
assert.equal(us.changes.w1.baseline_date,'2026-11-30');
assert.equal(us.changes.d1.baseline_date,'2026-12-04');
assert.equal(Number(us.changes.w1.bp),8);
assert.ok(at('2026-12-07','KR').every(r=>r.market==='KR'));
const korean=at('2026-12-07','KR');
assert.equal(korean.length,16);
assert.ok(korean.every(r=>r.source_id==='ecos'));
const gov3=korean.find(r=>r.series_id==='KR_GOV3');
assert.equal(Number(gov3.rate_pct),3.704);
assert.equal(Number(gov3.changes.d1.bp),-3.7);
assert.equal(Number(gov3.changes.w1.bp),3);
const krSpreads=overview(feed,'2026-12-07','KR').spreads;
assert.equal(krSpreads.length,3);
for(const spread of krSpreads){
 const [left,right]=spread.legs;
 assert.equal(left.obs_date,right.obs_date);
 assert.ok(Math.abs(Number(spread.spread_bp)-(Number(left.rate_pct)-Number(right.rate_pct))*100)<1e-8);
}
const window=history(feed,'US_T120','2026-12-07','1M');
assert.ok(window.length>15&&window.every(p=>p.obs_date<='2026-12-07'&&p.obs_date>='2026-11-07'));
assert.ok(events(feed,'2026-12-08').some(e=>e.scheduled_date==='2026-12-09'));
console.log('Market cards, market filter, dated changes, historical query, chart window and calendar passed.');
