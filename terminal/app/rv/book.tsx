'use client';
import {useState,useEffect} from 'react';
import {api,fmt} from '../bonds/workspace';

const won=(v:number)=>fmt(v,0);
function Marks({t,preview=false}:{t:any;preview?:boolean}){
 const end=t.rows.at(-1);
 return <div className="rv-marks">
 <p>{t.long} 매수 {won(t.long_face)}원 · {t.short} 대차 매도 {won(t.short_face)}원 · 신호일 순 DV01 {fmt(t.net_dv01,4)}원/bp</p>
 <p>{t.entry} 진입 → {end.day} {t.closed?(preview?'청산 예상':'청산 완료'):(preview?'평가 예상':'평가')} · <b>{t.closed?'실현':'평가'}손익 {won(end.pnl)}원</b> · {t.rows.length}거래일</p>
 <div className="table-wrap" style={{maxHeight:290,overflow:'auto'}}><table><thead><tr>{['거래일','구분','결제일','가격손익','순이표','매매비용','조달·대차','일별 손익','누적 손익'].map(k=><th key={k}>{k}</th>)}</tr></thead>
 <tbody>{[...t.rows].reverse().map((r:any)=><tr key={r.day}><td>{r.day}</td><td>{r.event}</td><td>{r.settle}</td>{[r.price_pnl,r.coupon,r.fees,r.funding,r.daily,r.pnl].map((v,i)=><td key={i}>{won(v)}</td>)}</tr>)}</tbody></table></div>
 </div>
}
export function Tickets({id,revision=0}:{id?:string;revision?:number}){
 const [list,set]=useState<any[]>([]),[error,fail]=useState('');
 useEffect(()=>{api('/rv-books').then(set).catch(e=>fail(e.message))},[revision]);
 const items=list.filter(x=>!id||x.order.book_id===id);
 return <section className="panel" style={{margin:'12px 0',minWidth:0}}>
 <div className="panel-heading"><h2>상대가치 보조장부 · {items.length}건</h2><a className="button" href={id?'/rv?book='+id:'/rv'}>페어 주문 →</a></div>
 <div style={{padding:12,lineHeight:1.8,fontSize:13}}>
 <p>대차 가정 · 일반 장부 현금과 FIFO 손익에 합산하지 않습니다. 금액은 원 단위입니다.</p>
 {error&&<p role="alert">{error}</p>}
 {items.map(t=><details key={t.id} className="rv-ticket">
 <summary style={{cursor:'pointer'}}>{t.book_name} · {t.settings.market} · {t.entry} · {t.closed?'청산':'보유'} · {t.long} / {t.short} · {won(t.rows.at(-1).pnl)}원</summary>
 <p>신호 {t.order.signal} · 청산 신호 {t.exit_signal||'—'} · 편도 {t.settings.fee}bp · 조달 {t.settings.funding}% · 대차 {t.settings.borrow}% · v{t.version}</p>
 {!t.closed&&<a className="button" href={'/rv?ticket='+t.id}>일별 평가 · 청산 →</a>}
 <Marks t={t}/></details>)}
 </div></section>
}

export function PaperDesk({d,p,load,params}:{d:any;p:any;load:any;params:URLSearchParams}){
 const rows:any[]=d.pair?.rows||[];
 const first=d.pair?.trades[0]||d.pair?.open;
 const [books,setBooks]=useState<any[]>([]),[book,setBook]=useState(params.get('book')||''),[ticket,pin]=useState<any>(null);
 const [signal,day]=useState(first?.signal||rows[0]?.day||''),[side,dir]=useState(first?.side||1),[gross,size]=useState('100000000'),[exit,close]=useState(''),[mark,until]=useState('');
 const [preview,show]=useState<any>(),[message,status]=useState(''),[error,fail]=useState(''),[busy,lock]=useState(false),[revision,bump]=useState(0);
 useEffect(()=>{
  api('/portfolios').then((all:any[])=>{
   const real=all.filter(b=>b.namespace==='actual'&&b.base_ccy==='KRW');
   setBooks(real);setBook(b=>real.some(x=>x.id===b)?b:(!b?real[0]?.id||'':''));
  }).catch(e=>fail(e.message));
  if(params.get('ticket'))api('/rv-books').then((all:any[])=>{
   const t=all.find(x=>x.id===params.get('ticket'));if(!t)throw Error('주문을 찾을 수 없습니다.');
   pin(t);day(t.order.signal);dir(t.order.side);size(String(t.order.gross));setBook(t.order.book_id);
  }).catch(e=>fail(e.message));
 },[params]);
 async function send(commit:boolean){
  lock(true);fail('');status('');
  try{
   const paper={book_id:book,ticket:ticket?.id||null,version:ticket?.version||0,side,gross:Number(gross),signal,mark_day:exit?null:mark||null,exit_signal:exit||null,commit,token:preview?.token||''};
   const r=await load({...p,paper},false,()=>{});
   if(commit){
    pin(r.record);show(null);bump(n=>n+1);
    status(r.record.closed?'청산 완료':ticket?'일별 평가 저장 완료':'매수·대차 매도 진입 완료');
   }else show(r);
  }catch(e){fail((e as Error).message);show(null)}
  finally{lock(false)}
 }
 const disabled=busy||!!ticket?.closed||!book||!!params.get('ticket')&&!ticket;
 return <div id="paper-book">
 <section className="panel">
 <div className="panel-heading"><h2>모의 장부 · 페어 주문</h2><a className="button" href="/portfolios">장부 관리 →</a></div>
 <p>A {p.a}　/　B {p.b} · {p.market} · 편도 {p.fee}bp · 조달 {p.funding}% · 대차 {p.borrow}%</p>
 <p>과거 시세 모의 체결 · 두 종목 모두 신호 2영업일 이후의 첫 공통 종가 적용 · 진입은 5영업일 이내 · 공통 종가가 없는 날은 평가 생략</p>
 {!books.length&&<p><a href="/portfolios">실종목 KRW 장부를 먼저 만드세요 →</a></p>}
 {rows.length>0&&<fieldset disabled={busy||!!ticket?.closed} onChange={()=>{show(null);fail('');status('')}}>
 <div className="rv-settings" style={{gridTemplateColumns:'repeat(auto-fit,minmax(min(100%,180px),1fr))'}}>
 <label>연결 장부<select disabled={!!ticket} value={book} onChange={e=>setBook(e.target.value)}>{!book&&<option value="">실종목 KRW 선택</option>}{books.map(x=><option value={x.id} key={x.id}>{x.name}</option>)}</select></label>
 <label>진입 신호일<select disabled={!!ticket} value={signal} onChange={e=>day(e.target.value)}>{rows.map(r=><option key={r.day} value={r.day}>{r.day} · Z {r.z==null?'—':fmt(r.z,2)}</option>)}</select></label>
 <label>매매 방향<select disabled={!!ticket} value={side} onChange={e=>dir(Number(e.target.value))}><option value={1}>A 매수 / B 매도</option><option value={-1}>B 매수 / A 매도</option></select></label>
 <label>총액면 · 원<input disabled={!!ticket} type="number" min="10000" max="1000000000000" value={gross} onChange={e=>size(e.target.value)}/></label>
 {ticket&&!ticket.closed&&!exit&&<label>평가 기준일<select aria-label="평가 기준일" value={mark} onChange={e=>until(e.target.value)}><option value="">마지막 공통 거래일</option>{rows.filter(r=>r.day>=ticket.rows.at(-1).day).map(r=><option key={r.day}>{r.day}</option>)}</select></label>}
 {ticket&&!ticket.closed&&<label>청산 신호일<select aria-label="청산 신호일" value={exit} onChange={e=>close(e.target.value)}><option value="">보유 · 평가만</option>{rows.filter(r=>r.day>=ticket.rows.at(-1).day).map(r=><option key={r.day}>{r.day}</option>)}</select></label>}
 <button className="primary" disabled={disabled} onClick={()=>send(false)}>{ticket?(exit?'청산':'일별 평가'):'진입'} 미리보기</button>
 </div></fieldset>}
 {error&&<p role="alert">{error}</p>}{busy&&<p role="status">양쪽 종목 시세 대사 중</p>}{message&&<p role="status">{message}</p>}
 {preview&&<div className="rv-preview">
 <p>진입 매수 / 매도 단가 {preview.prices.buy} / {preview.prices.sell}{exit?' · 청산 매도 / 환매 '+preview.prices.unwind+' / '+preview.prices.cover:''} · 액면 1만 원당</p>
 {!ticket&&<p>진입일만 기록합니다. 이후 손익은 참고용이며 진입 후 별도로 평가를 확정할 수 있습니다.</p>}
 <Marks t={preview.record} preview/>
 <p><button disabled={disabled} className="primary" onClick={()=>send(true)}>{ticket?(exit?'양쪽 청산 확정':'일별 평가 저장'):'매수·매도 동시 확정'}</button></p>
 </div>}
 {ticket&&!preview&&<><Marks t={ticket}/><p><a className="button" href={'/portfolios/'+ticket.order.book_id}>연결 장부 열기 →</a>　<a href="/rv">새 페어 주문</a></p></>}
 </section><Tickets revision={revision} id={book||undefined}/>
 </div>
}
