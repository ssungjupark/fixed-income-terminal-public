import {useEffect,useState} from 'react';
import {api,fmt} from '../bonds/workspace';

type Term={isin?:string;name:string;issuer:string;issuer_id?:string;paid:string;maturity:string;coupon:number;rate?:string;interest?:string};
type Quote={isin:string;day:string;price:string;ytm:string|null;volume:string;name:string};
type Trade={id:string;side:string;term:Term;day:string;price:number;market:boolean;units:number;gross:number;fee:number};
type Event=Trade|{id:string;reverse:string};
type Risk={dv01:number;rate:number;spread:number;downgrade:number;combined:number;value:number;pnl:number};
type Position=Risk&{isin:string;name:string;issuer:string;key:string;units:number;weight:number;source:string;ytm:number;cost:number};
type Result={cash:number;net:number;nav:number;day:string;income:number;fees:number;realized:number;totals:Risk;order:Trade|null;last:string|null;positions:Position[];flows:{day:string;name:string;coupon:number;principal:number}[]};
const storage='fit.credit.paper.v1';
const won=(v:number)=>fmt(v,0);
const pnl=(v:number)=><span style={{color:v<0?'#ffad70':v>0?'var(--accent)':undefined}}>{v>0?'+':''}{won(v)}</span>;
const excluded=/사모|후순|신종|영구|전환|교환|신주|분리|옵션|풋|콜|조건부|자본증권|보증부|담보|상각|CB|BW|EB|FRN|\(후|\(신\)/i;

export function CreditBook({terms,quotes,day,initial,busy}:{terms:Term[];quotes?:Quote[];day:string;initial?:string;busy:boolean}){
 const [open,toggle]=useState(false),[query,search]=useState(''),[code,pick]=useState(''),[mode,manual]=useState(false);
 const [units,size]=useState('1000'),[fee,cost]=useState('1'),[yieldPct,yieldInput]=useState('5');
 const [rate,setRate]=useState('0'),[spread,setSpread]=useState('50'),[steps,setSteps]=useState('1'),[jump,setJump]=useState('50'),[target,focus]=useState('');
 const [events,log]=useState<Event[]>([]),[result,display]=useState<Result>(),[preview,show]=useState<Result>(),[error,fail]=useState(''),[working,lock]=useState(false);
 const [ready,loaded]=useState(false);
 const byCode=new Map(quotes?.filter(q=>q.day===day&&q.ytm).map(q=>[q.isin,q]));
 const pool=terms.filter(t=>t.isin&&t.paid<=day&&t.maturity>day&&t.rate==='고정'&&t.interest==='이표채'&&!excluded.test(t.name));
 const list=pool.filter(t=>(t.name+t.isin+t.issuer).replace(/\s/g,'').toUpperCase().includes(query.replace(/\s/g,'').toUpperCase())).sort((a,b)=>Number(byCode.has(b.isin!))-Number(byCode.has(a.isin!)));
 const bond=list.find(t=>t.isin===code)||list[0],quote=bond&&byCode.get(bond.isin!),market=!!quote&&!mode;
 const scenario={rate,spread,steps,jump,target};
 const base={day,events,quotes:quotes||[],...scenario};
 const refresh=()=>{
  try{
   const value=JSON.parse(localStorage.getItem(storage)||'[]');
   if(!Array.isArray(value))throw Error();
   log(value);loaded(true);show(undefined)
  }catch{loaded(false);fail('저장 장부를 읽지 못했습니다. 브라우저 저장 권한을 확인하세요.')}
 };
 useEffect(()=>{if(!open)return;refresh();const sync=(e:StorageEvent)=>{if(e.key===storage)refresh()};window.addEventListener('storage',sync);return()=>window.removeEventListener('storage',sync)},[open]);
 useEffect(()=>{
  show(undefined);display(undefined);
  if(!ready||!open||busy||!day)return;
  let cancelled=false;
  fail('');
  const timer=setTimeout(()=>api('/credit/book',base).then(v=>{if(!cancelled)display(v)}).catch(e=>{if(!cancelled)fail(e.message)}),180);
  return ()=>{cancelled=true;clearTimeout(timer)}
 },[open,ready,busy,day,events,quotes,rate,spread,jump,steps,target]);
 useEffect(()=>{show(undefined)},[query,code,mode,units,fee,yieldPct,bond?.isin]);
 async function trade(side:string){
  if(!bond||working)return;
  fail('');lock(true);show(undefined);
  try{
   const {isin,name,issuer,issuer_id,paid,maturity,coupon,rate,interest}=bond;
   const ticket={id:crypto.randomUUID(),term:{isin,name,issuer,issuer_id,paid,maturity,coupon,rate,interest},side,market,units,fee,yield:yieldPct};
   show(await api('/credit/book',{...base,ticket}))
  }catch(e){fail((e as Error).message)}finally{lock(false)}
 }
 async function commit(event:Event){
  if(working)return;
  lock(true);fail('');
  try{
   const next=[...events,event];
   await api('/credit/book',{...base,events:next});
   await navigator.locks.request(storage,()=>{
    if((localStorage.getItem(storage)||'[]')!==JSON.stringify(events))throw Error('장부가 바뀌었습니다. 다시 열어 확인하세요.');
    localStorage.setItem(storage,JSON.stringify(next));log(next);show(undefined);
   })
  }catch(e){fail((e as Error).message)}finally{lock(false)}
 }
 const order=preview?.order;
 const cancelled=new Set(events.flatMap(e=>'reverse' in e?[e.reverse]:[]));
 const field=(label:string,v:string,set:(v:string)=>void)=><label>{label} <input aria-label={label} type="number" step="any" value={v} disabled={working} onChange={e=>set(e.target.value)}/></label>;
 const r=result;
 return <section className="panel credit-book" style={{minWidth:0}}>
 <div className="cr-head"><button disabled={working} aria-expanded={open} onClick={()=>{toggle(!open);pick(initial||'');search('');manual(false)}}>{open?'− 장부 접기':'+ 회사채 모의 운용'}</button><strong>매매 · FIFO 손익 · 신용 스트레스</strong><a href="/reports">운용 보고서 →</a><span>{day} · 원화</span></div>
 {open&&<>
 <p>모의 전용 · 초기 현금 10억원 · 상단 거래일로 평가 및 당일 결제 · 전표는 이 브라우저에만 저장됩니다. 개인 연결 시 당일 관측 YTM을 사용하며 미관측 종목은 가정 금리로 거래합니다.</p>
 <div className="cr-head">
 <input aria-label="장부 종목 검색" placeholder="종목명 · ISIN · 발행사" value={query} disabled={working} onChange={e=>{search(e.target.value);pick('');manual(false)}}/>
 <select style={{maxWidth:'100%'}} aria-label="주문 종목" disabled={working} value={bond?.isin||''} onChange={e=>{pick(e.target.value);manual(false)}}>
 {list.slice(0,150).concat(bond&&!list.slice(0,150).includes(bond)?[bond]:[]).map(t=><option key={t.isin} value={t.isin}>{byCode.has(t.isin!)?'● ':''}{t.name} · {t.maturity}</option>)}
 </select><span>{list.length}건 · 상위 150건 · ● 거래</span></div>
 {bond?<><p><b>{bond.name}</b>　{bond.isin} · 표면 {bond.coupon}% · 만기 {bond.maturity}　{quote?'장내 YTM '+quote.ytm+'% · 원천 종가 '+quote.price+' · 거래량 '+fmt(quote.volume,0)+'원':'해당일 거래수익률 없음'}</p>
 <div className="cr-head">{quote&&<label><input type="checkbox" disabled={working} checked={mode} onChange={e=>manual(e.target.checked)}/> 가정 금리 사용</label>}
 {!market&&field('가정 YTM %',yieldPct,yieldInput)}{field('액면 만원',units,size)}{field('비용 bp',fee,cost)}
 <button className="primary" disabled={working||!r||busy} onClick={()=>trade('buy')}>매수 미리보기</button>
 <button disabled={working||!r||busy} onClick={()=>trade('sell')}>매도 미리보기</button></div></>:<p>해당 조건의 고정금리 이표채가 없습니다.</p>}
 {order&&preview&&r&&order.day===day&&!busy&&<div className="cr-head"><strong>{order.side==='buy'?'매수':'매도'} · {order.term.name} · {order.market?'관측':'가정'} YTM</strong>
 모형 단가 {fmt(order.price,4)} · 금액 {won(order.gross)}원 · 비용 {won(order.fee)}원 · 체결 후 현금 {won(preview.cash)}원
 <button className="primary" disabled={working} onClick={()=>commit(order)}>모의 체결 확정</button><button onClick={()=>show(undefined)}>닫기</button></div>}
 {error&&<p role="alert">{error}</p>}
 {!r&&!error&&<p>Python 장부 계산 중…</p>}
 {r&&<><div className="cr-head"><strong>순자산 {won(r.nav)}</strong> 현금 {won(r.cash)} · 평가액 {won(r.totals.value)} · 비용 누계 {won(r.fees)}</div>
 <div className="cr-head">총손익 {pnl(r.net)}　실현 {pnl(r.realized)}　미실현 {pnl(r.totals.pnl)}　쿠폰 {won(r.income)}　DV01 / CS01 {fmt(r.totals.dv01,1)} 원/bp</div></>}
 <div className="cr-head"><b>충격 가정</b>{field('국고채 bp',rate,setRate)}{field('스프레드 bp',spread,setSpread)}
 {field('등급 하락 단계',steps,setSteps)}{field('단계당 bp',jump,setJump)}
 <select aria-label="등급 충격 대상" style={{maxWidth:'100%'}} value={target} onChange={e=>focus(e.target.value)} disabled={working}>
 <option value="">전체 발행사</option>{[...new Map(r?.positions.map(p=>[p.key,p.issuer])).entries()].map(([k,v])=><option key={k} value={k}>{v}</option>)}</select>
 <button onClick={()=>{setRate('0');setSpread('50');setSteps('1');setJump('50');focus('')}}>기본값</button></div>
 {r&&<>{target&&!r.positions.some(p=>p.key===target)&&<p>선택 발행사 잔고 없음 · 등급 충격 미적용</p>}
 <div className="cr-head">금리 {pnl(r.totals.rate)}　스프레드 {pnl(r.totals.spread)}　등급 {pnl(r.totals.downgrade)}　<strong>복합 손익 {pnl(r.totals.combined)} 원</strong></div>
 <div className="table-wrap"><table><thead><tr>{['보유 종목','액면 만원','발행사/NAV','평가 기준','YTM %','취득원가','평가액','미실현','DV01','스프레드','등급','복합'].map(x=><th key={x}>{x}</th>)}</tr></thead>
 <tbody>{r.positions.map(p=><tr key={p.isin} onClick={()=>{search(p.isin);pick(p.isin);size(String(p.units));manual(false)}}><td><button>{p.name}</button></td><td>{won(p.units)}</td><td>{p.weight}%</td><td>{p.source}</td><td>{p.ytm}</td><td>{won(p.cost)}</td><td>{won(p.value)}</td><td>{pnl(p.pnl)}</td><td>{fmt(p.dv01,1)}</td><td>{pnl(p.spread)}</td><td>{pnl(p.downgrade)}</td><td>{pnl(p.combined)}</td></tr>)}</tbody></table></div>
 <p>{r.positions.length?'보유 종목을 누르면 주문에 잔여 액면이 입력됩니다.':'보유 종목 없음'} · 등급 충격은 사용자 가정입니다. 동일 만기 수익률에 가산하므로 DV01과 CS01은 같으며 복합 충격은 합산 bp로 재평가합니다.</p>
 <div className="cr-head"><strong>모의 전표 {events.length}건</strong>{r.last&&<button disabled={working||events.length>=500} onClick={()=>{if(confirm('마지막 유효 매매를 반대 전표로 취소할까요?'))void commit({id:crypto.randomUUID(),reverse:r.last!})}}>마지막 체결 취소</button>}</div>
 <div className="table-wrap" style={{maxHeight:235}}><table><thead><tr>{['일자','종목','구분','근거','액면 만원','단가','금액','비용'].map(x=><th key={x}>{x}</th>)}</tr></thead><tbody>
 {events.slice().reverse().map(e=>'reverse' in e?<tr key={e.id}><td colSpan={8}>취소 전표 · {e.reverse.slice(0,8)}</td></tr>:<tr key={e.id}><td>{e.day}</td><td>{e.term.name} · {e.id.slice(0,8)}</td><td>{e.side==='buy'?'매수':'매도'}{cancelled.has(e.id)?' 취소됨':''}</td><td>{e.market?'관측':'가정'}</td><td>{won(e.units)}</td><td>{fmt(e.price,4)}</td><td>{won(e.gross)}</td><td>{won(e.fee)}</td></tr>)}
 {r.flows.map((f,i)=><tr key={i}><td>{f.day}</td><td>{f.name}</td><td colSpan={6}>이자 {won(f.coupon)} · 상환 {won(f.principal)}</td></tr>)}</tbody></table></div></>}
 <p>KR-Q1 · 고정금리 일반 이표채 후보 · 분기 복리, 만기 역산 정기 분기 지급, 실제 경과일/이표기간, 휴일 조정 없음, 이표일 기존 보유자 수취, 만기 일시상환 가정. 액면 1만원당 경과이자 포함 모형 단가 · 비용은 거래대금 기준. 실제 지급주기·옵션은 별도 확인하세요. 원천 종가로 체결하지 않으며 미관측 보유분은 최종 체결금리를 유지합니다. 세금·조달비용·시장 충격 제외.</p>
 </>}
 </section>
}
