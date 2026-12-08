const root=document.querySelector('#content'),status=document.querySelector('#status');
const fmt=(v,d=3)=>v==null?'—':Number(v).toLocaleString('ko-KR',{minimumFractionDigits:d,maximumFractionDigits:d});
const esc=s=>String(s).replace(/[&<>"']/g,x=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[x]));
const table=(heads,rows)=>'<div class="scroll"><table><thead><tr>'+heads.map(h=>'<th>'+esc(h)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(r=>'<tr>'+r.map(c=>'<td>'+esc(c)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
const panel=(title,html)=>'<section class="panel"><h2>'+title+'</h2>'+html+'</section>';
const info=s=>'<p class="note">'+s+'</p>';
const metrics=items=>'<div class="metrics">'+items.map(([k,v])=>'<article><small>'+esc(k)+'</small><strong>'+esc(v)+'</strong></article>').join('')+'</div>';
function input(name,title,value,type='number',min='',max=''){return '<label>'+title+'<input required name="'+name+'" type="'+type+'" value="'+esc(value)+'" '+(type==='number'?'step="any" ':'')+(min!==''?'min="'+min+'" ':'')+(max!==''?'max="'+max+'"':'')+'></label>'}
function select(name,title,options,selected){return '<label>'+title+'<select name="'+name+'">'+options.map(([v,k])=>'<option value="'+esc(v)+'" '+(v===selected?'selected':'')+'>'+esc(k)+'</option>').join('')+'</select></label>'}
const colors=['#9ee4b3','#edbc75','#83b9ef'];
let chartObserver;
function plot(canvas,lines,xlabel,ylabel){
 chartObserver?.disconnect();
 const draw=()=>{const w=canvas.clientWidth,h=canvas.clientHeight,pixel=Math.min(devicePixelRatio||1,2);if(!w)return;
 canvas.width=w*pixel;canvas.height=h*pixel;const c=canvas.getContext('2d');c.scale(pixel,pixel);const all=lines.flatMap(l=>l.points);if(!all.length)return;
 let xs=all.map(a=>a[0]),ys=all.map(a=>a[1]),lo=Math.min(...ys),hi=Math.max(...ys),xmin=Math.min(...xs),xmax=Math.max(...xs);const pad=(hi-lo||1)*.12;lo-=pad;hi+=pad;
 const X=x=>48+(x-xmin)/(xmax-xmin||1)*(w-66),Y=y=>h-36-(y-lo)/(hi-lo)*(h-62);c.font='11px Segoe UI';c.fillStyle='#acbeb3';
 for(let i=0;i<=4;i++){const v=lo+(hi-lo)*i/4,y=Y(v);c.fillText(v.toFixed(2),2,y+3);c.strokeStyle='#394941';c.lineWidth=1;c.beginPath();c.moveTo(47,y);c.lineTo(w-18,y);c.stroke()}
 c.fillText(ylabel,4,12);c.textAlign='center';for(let i=0;i<=4;i++){const v=xmin+(xmax-xmin)*i/4;c.fillText(Number(v.toFixed(1))+xlabel,X(v),h-11)}
 lines.forEach((l,j)=>{c.strokeStyle=colors[j];c.lineWidth=2;c.beginPath();l.points.forEach(([x,y],i)=>{if(i)c.lineTo(X(x),Y(y));else c.moveTo(X(x),Y(y))});c.stroke();if(l.points.length<20)for(const [x,y] of l.points){c.fillStyle=colors[j];c.beginPath();c.arc(X(x),Y(y),3,0,2*Math.PI);c.fill()}})};
 chartObserver=new ResizeObserver(draw);chartObserver.observe(canvas);draw();
}
let feed,worker,counter=0,view=0;const pending=new Map();
function calculate(action,inputs){
 const firstRequest=!worker;
 if(!worker){worker=new Worker('./worker.js',{type:'module'});worker.onmessage=e=>{const slot=pending.get(e.data.id);if(!slot)return;pending.delete(e.data.id);if(e.data.error)slot.reject(Error(e.data.error));else slot.resolve(e.data.result)};worker.onerror=()=>{for(const s of pending.values())s.reject(Error('Python 엔진 로딩 실패'));pending.clear();worker.terminate();worker=null}}
 const id=++counter;return new Promise((resolve,reject)=>{pending.set(id,{resolve,reject});worker.postMessage({id,action,inputs,snapshot:firstRequest?feed:undefined})})
}
const sections={market:['시장·수익률 곡선','한국과 미국의 공식 국채 금리를 비교하고, 금리 변화가 가격과 운용 손익에 미치는 영향을 직접 계산합니다.'],price:['채권 계산기','정규 고정금리채의 현금흐름을 할인해 가격과 YTM을 역산하고 듀레이션과 DV01을 확인합니다.'],scenario:['금리 시나리오','미국 파금리에서 검증한 할인곡선으로 가상 무이표채의 금리 충격과 보유기간 손익을 계산합니다.'],backtest:['전략 백테스트','같은 초기 자금과 시장 관측으로 Bullet, Barbell, Ladder의 거래비용 후 성과를 비교합니다.'],sources:['데이터 및 방법론','공개 스냅숏의 관측 시점, 재배포 근거와 금융 계산의 가정을 확인할 수 있습니다.']};
let market='KR',obsDay='',past='';
function marketView(){
 const db=feed[market],days=Object.keys(db).sort().reverse();if(!db[obsDay])obsDay=days[0];
 const prev=days.filter(d=>d<obsDay);if(!prev.includes(past))past=prev[0]||'';
 const row=db[obsDay],old=db[past]||{},tenors=Object.keys(row).sort((a,b)=>a-b),rate=(m)=>m<12?m+'개월':(m/12)+'년';
 const common=market==='KR'?[36,60,120,360]:[6,24,120,360];
 const changes=feed.comparisons[market][obsDay];
 const movement=point=>point?[(point[1]>0?'+':'')+fmt(point[1],1),point[0]]:['—','—'];
 const updated=new Date(feed.market_updated?.[market]||feed.updated).toLocaleString('ko-KR',{timeZone:'Asia/Seoul'});
 root.innerHTML='<div class="tools">'+select('market','시장',[['KR','한국 국고지표채'],['US','미국 Treasury 파금리']],market)+select('day','관측일',days.map(d=>[d,d]),obsDay)+select('past','비교 관측일',prev.length?prev.map(d=>[d,d]):[['','과거 관측 없음']],past)+'</div>'+metrics(common.map(m=>[(market==='KR'?'국고채 ':'미 국채 ')+rate(m),row[m]==null?'—':fmt(row[m])+'%']))+
 panel('전일·전주 금리 변화',info('관측일 '+obsDay+' · '+(market==='KR'?'국채전문유통시장 국고지표물 · 당일 수치는 장중 변경 가능':'미국 재무부 일별 파금리')+' · 해당 시장 자료 갱신 '+updated+' KST')+table(['만기','금리 %','전일 bp','전일 비교일','전주 bp','전주 비교일'],tenors.map(t=>[rate(Number(t)),fmt(row[t]),...movement(changes[t][0]),...movement(changes[t][1])]))+info('전일은 직전 영업일, 전주는 관측일의 7일 전을 기준으로 합니다. 결측 시 최대 5영업일 이내의 이전 관측을 사용합니다.'))+
 '<div class="grid">'+panel('만기별 수익률',('<p class="legend"><b style="color:'+colors[0]+'">'+obsDay+'</b><b style="color:'+colors[1]+'">'+past+'</b> · 연 %</p><canvas aria-label="두 관측일의 만기별 금리. 옆의 표에서 정확한 값 조회."></canvas>')+info(market==='KR'?'국채전문유통시장 명목 국고지표물 · 만기별 수익률':'미 재무부 공표 파금리 · 만기별 수익률'))+
 panel('기간별 금리 변화',table(['만기','관측일 %','비교일 %','변동 bp'],tenors.map(t=>[rate(Number(t)),fmt(row[t]),fmt(old[t]),old[t]==null?'—':fmt((row[t]-old[t])*100,1)])))+'</div>'+info('자료 기준 '+obsDay+' · '+(market==='KR'?'재정경제부 국고국 국채과':'U.S. Department of the Treasury')+' · 저장 스냅숏');
 root.querySelector('[name=market]').onchange=e=>{market=e.target.value;obsDay='';past='';marketView()};
 root.querySelector('[name=day]').onchange=e=>{obsDay=e.target.value;past='';marketView()};root.querySelector('[name=past]').onchange=e=>{past=e.target.value;marketView()};
 plot(root.querySelector('canvas'),[row,old].map(r=>({points:Object.entries(r).sort((a,b)=>a[0]-b[0]).map(([x,y])=>[x/12,y])})),'년','연 %');
}
function formPage(action,fields,button,render,explanation){
 root.innerHTML=panel('분석 조건','<form>'+fields+'<button>'+button+'</button></form>'+info(explanation))+'<div id="results"></div>';
 const f=root.querySelector('form'),out=root.querySelector('#results');let ticket=0;
 async function submit(){const version=view,job=++ticket;f.querySelector('button').disabled=true;status.textContent='브라우저에서 Python 계산 중…';out.innerHTML='';
 try{const result=await calculate(action,Object.fromEntries(new FormData(f)));if(view!==version||ticket!==job)return;status.textContent='';render(out,result)}catch(e){if(view===version&&ticket===job)status.textContent=e.message}finally{if(view===version&&ticket===job)f.querySelector('button').disabled=false}}
 f.oninput=()=>{ticket++;out.innerHTML='';status.textContent='조건 변경 · 계산 버튼을 눌러 결과를 갱신하세요.';f.querySelector('button').disabled=false};
 f.onsubmit=e=>{e.preventDefault();void submit()};return f
}
function price(){
 const f=formPage('price',input('issue','이자 기산일','2024-01-15','date')+input('settle','결제일','2024-01-15','date')+input('maturity','만기일','2026-01-15','date')+input('coupon','표면금리 %',4,'number',0,30)+select('frequency','연 지급 횟수',[['1','연 1회'],['2','반기'],['4','분기']],'2')+select('kind','계산 방향',[['yield_pct','YTM → 가격'],['clean','Clean → YTM'],['dirty','Dirty → YTM']],'yield_pct')+input('value','입력 YTM(%) 또는 단가',6)+input('face','보유 액면 KRW',100000000,'number',1,1e14)+input('shock','YTM 충격 bp',100,'number',-1000,1000),'가격·위험 계산',(out,r)=>{
 out.innerHTML=metrics([['Clean / 100',fmt(r.clean,6)],['Dirty / 100',fmt(r.dirty,6)],['YTM',fmt(r.ytm_pct,4)+'%'],['보유 DV01 · 원/bp',fmt(r.dv01_position,2)]])+ '<div class="grid">'+panel('현금흐름 · 액면 100당',table(['지급일','쿠폰','원금','현재가치'],r.flows.map(f=>[f.payment,fmt(f.coupon),fmt(f.principal),fmt(f.pv,6)])))+panel('민감도와 경과이자',table(['항목','결과'],[['Macaulay 듀레이션 (년)',fmt(r.macaulay,6)],['수정 듀레이션 (년)',fmt(r.modified,6)],['컨벡서티 (년²)',fmt(r.convexity,6)],['경과이자 / 100',fmt(r.accrued,6)],['충격 후 보유손익 (원)',fmt(r.shock_pnl,2)]]))+'</div>'},'합성 검산채 · 30E/360 · 정규 주기복리 · 기준 액면 100 · 세전');f.requestSubmit();
}
function scenario(){
 const days=Object.keys(feed.US).sort().reverse();
 const f=formPage('scenario',select('curve','곡선 자료',[['US','미국 공식 관측 커브'],['T06','T06 합성 검산 커브']],'US')+select('date','미국 관측일',days.map(x=>[x,x]),days[0])+input('tenor','무이표 만기 (년)',2,'number',.25,30)+select('shape','커브 충격',[['parallel','평행 이동'],['twist','단기 − / 장기 + 트위스트']],'parallel')+input('shock','금리 충격 bp',25,'number',-1000,1000)+input('spread','스프레드 충격 bp',0,'number',-500,1000)+input('months','보유기간 (개월)',12,'number',1,120)+input('funding','조달금리 %',0)+input('reinvest','재투자금리 %',0)+input('cost','비용 / 액면 100',0,'number',0,10),'시나리오 계산',(out,r)=>{
 const a=r.carry,s=r.risk;out.innerHTML=metrics([['기준 가격',fmt(s.base,6)],['즉시 충격 가격',fmt(s.shocked,6)],['즉시 평가손익',fmt(s.pnl,6)],['보유기간 예상수익',fmt(a.return_pct,5)+'%']])+'<div class="grid">'+panel('보유손익 분해',table(['액면 100당','기여도'],[['캐리',fmt(a.carry,7)],['롤다운',fmt(a.roll,7)],['종료일 시나리오',fmt(a.shock,7)],['조달 비용',fmt(a.funding,7)],['거래 비용',fmt(a.cost,7)],['순손익',fmt(a.pnl,7)],['손익분기 연복리 금리 %',fmt(a.breakeven?.yield_pct,5)]]))+panel('노드 위험',table(['만기 (년)','KRD (년)','KR01 / bp'],s.keys.map(k=>[k.years,fmt(k.krd,6),fmt(k.kr01,7)])))+'</div>'},'가상 무이표채 · 로그 할인계수 선형보간 · 조달원금은 시작가 · T06은 1년 3%, 2년 4% 연복리 합성 예제');f.requestSubmit();
}
function backtest(){
 const days=Object.keys(feed.zeros).sort(),f=formPage('backtest',input('start','시작일',days[0],'date',days[0],days.at(-1))+input('end','종료일',days.at(-1),'date',days[0],days.at(-1))+input('short','단기 (년)',2,'number',.5,29)+input('target','목표 듀레이션 (년)',5,'number',.5,29)+input('long','장기 (년)',8,'number',.5,29)+input('fee','편도 비용 bp',1,'number',0,100),'세 전략 비교',(out,r)=>{
 out.innerHTML=panel('누적 자산가치 · 최초 100','<p class="legend">'+r.map((v,i)=>'<b style="color:'+colors[i]+'">'+v.strategy+'</b>').join('')+'</p><canvas aria-label="전략별 NAV. 일별 값은 아래 상세 표."></canvas>')+panel('전략별 비용 후 성과',table(['전략','관측일','체결일','수익률 %','MDD %','비용 / 100','자료 공백'],r.map(v=>[v.strategy,v.rows.length,v.trades.length,fmt(v.return_pct,5),fmt(v.mdd_pct,4),fmt(v.costs,5),v.gaps.length]))+'<details><summary>일별 NAV와 현금</summary>'+table(['거래일',...r.map(v=>v.strategy+' NAV / 현금')],r[0].rows.map((row,i)=>[row.date,...r.map(v=>fmt(v.rows[i].nav,4)+' / '+fmt(v.rows[i].cash,4))]))+'</details>');plot(out.querySelector('canvas'),r.map(v=>({points:v.rows.map((x,i)=>[i+1,x.nav])})),'일','NAV')},'실제 미국 금리로 가상 무이표채 평가 · 월말 신호 후 다음 영업일 체결 · 잔여 현금 금리 0% · 최신 개정 이력에 기반한 연구 모형');f.requestSubmit();
}
function sources(){root.innerHTML=panel('공개 데이터',table(['시장','자료','관측 기간','거래일'],['KR','US'].map(k=>{const days=Object.keys(feed[k]).sort();return [k,k==='KR'?'국고지표 3·5·10·20·30년':'미 재무부 명목 파금리',days[0]+' ~ '+days.at(-1),days.length]}))+info('스냅숏 생성 '+new Date(feed.updated).toLocaleString('ko-KR',{timeZone:'Asia/Seoul'})+' KST. 각 시장의 거래일을 별도로 유지합니다.')+'<p><a href="https://www.data.go.kr/data/15068004/fileData.do">재정경제부 국채수익률 추이 · 이용허락범위 제한 없음</a></p><p><a href="https://home.treasury.gov/policy-issues/financing-the-government/interest-rate-statistics">U.S. Treasury · Interest Rate Statistics</a></p>')+panel('계산과 검산',info('브라우저가 독립 Python 엔진을 실행합니다. 미국 커브는 반기 가상 파채를 액면 100에 재가격한 뒤 사용합니다. 국내 국고지표물은 관측 금리 비교에 사용합니다.')+info('가격 계산기의 기본 채권과 T06은 합성 검산 사례입니다. 전략의 원천 금리는 실제 관측이며 체결과 보유종목은 모형입니다.')+'<p><a href="https://github.com/ssungjupark/fixed-income-terminal-public">공개 소스 · 검산 및 업데이트 절차 ↗</a></p>')}
function route(){if(!feed)return;view++;chartObserver?.disconnect();status.textContent='';const key=Object.hasOwn(sections,location.hash.slice(1))?location.hash.slice(1):'market';const [title,lead]=sections[key];document.querySelector('#title').textContent=title;document.querySelector('#lead').textContent=lead;document.title=title+' | Fixed Income Terminal';document.querySelectorAll('nav a').forEach(a=>a.setAttribute('aria-current',a.hash==='#'+key?'page':'false'));({market:marketView,price,scenario,backtest,sources})[key]()}
async function loadSnapshot(url){
 const response=await fetch(url,{cache:'no-cache',signal:AbortSignal.timeout(8000)});
 if(!response.ok)throw Error('스냅숏 조회 실패');
 const data=await response.json();
 if(!data.KR||!data.US||!data.zeros||!data.comparisons?.KR||!data.comparisons?.US||!Number.isFinite(Date.parse(data.updated)))throw Error('스냅숏 형식 오류');
 return data;
}
window.addEventListener('hashchange',route);
const urls=['./data/markets.json'];
if(location.hostname.endsWith('.vercel.app'))urls.push('https://raw.githubusercontent.com/ssungjupark/fixed-income-terminal-public/main/site/data/markets.json');
const snapshots=await Promise.allSettled(urls.map(loadSnapshot));
feed=snapshots.filter(r=>r.status==='fulfilled').map(r=>r.value).sort((a,b)=>Date.parse(b.updated)-Date.parse(a.updated))[0];
if(feed)route();else status.textContent='공개 스냅숏을 읽을 수 없습니다. 페이지를 다시 열어주세요.';
