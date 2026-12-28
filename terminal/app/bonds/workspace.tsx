'use client';
import {useEffect,useState,type ReactNode} from 'react';
import type {BondTerm} from '../../lib/contracts';
import './workspace.css';

export const today=()=>new Date().toLocaleDateString('sv-SE',{timeZone:'Asia/Seoul'});
export const fmt=(v:number|string|null,digits=4)=>v===null?'—':Number(v).toLocaleString('ko-KR',{minimumFractionDigits:digits,maximumFractionDigits:digits});
export {api} from '../../client';
export function analyticsUrl(row:BondTerm,params:URLSearchParams){
 const p=new URLSearchParams(params);p.set('version',String(row.version_id));p.set('selected',row.bond_id);
 return '/bonds/'+encodeURIComponent(row.bond_id)+'/analytics?'+p;
}
export function Workspace({title,sub,screen,children,params}:{title:string;sub:string;screen:'SCR'|'ANL'|'CRV'|'STR'|'CRD'|'RV'|'PTF'|'RPO'|'RPT';children:ReactNode;params:URLSearchParams}){
 const [dark,setDark]=useState(true);
 useEffect(()=>setDark(localStorage.getItem('fit-theme')!=='light'),[]);
 const market=new URLSearchParams();
 if(params.has('market_snapshot'))for(const [from,to] of [['as_of','date'],['market_snapshot','snapshot'],['release','version'],['cutoff','cutoff'],['mode','mode']]){
   const v=params.get(from);if(v)market.set(to,v);
 }
 return <div className={'terminal bonds '+(dark?'dark':'light')}>
 <header className="topbar"><a className="brand" href={'/market?'+market}><span className="brand-icon">FI</span><span>FIXED INCOME <b>TERMINAL</b></span></a><span className="private-badge"><i/> WEB · 공개 연구</span><button aria-label="화면 테마 전환" onClick={()=>{localStorage.setItem('fit-theme',dark?'light':'dark');setDark(!dark);}}>{dark?'☀':'☾'}</button></header>
 <aside className="sidebar"><div className="nav-label">WORKSPACE</div><nav aria-label="작업 화면"><a href={'/market?'+market}>▥　시장 개요</a><a className={screen==='SCR'?'active':''} href={'/bonds?'+params}>⌕　채권 검색</a><a className={screen==='CRD'?'active':''} href="/credit">▥　회사채 유통</a><a className={screen==='ANL'?'active':''} href={'/bonds/'+encodeURIComponent(params.get('selected')||'SYN-T01')+'/analytics?'+params}>⊞　채권 계산</a><a className={screen==='CRV'?'active':''} href={'/curves?'+params}>⌁　수익률 곡선</a><a className={screen==='STR'?'active':''} href={'/strategies?'+params}>⇄　운용 전략</a><a className={screen==='RV'?'active':''} href="/rv">◎　상대가치</a><a className={screen==='PTF'?'active':''} href={'/portfolios?'+params}>▤　모의 장부</a><a className={screen==='RPO'?'active':''} href={'/repo?'+params}>⇆　RP 데스크</a><a className={screen==='RPT'?'active':''} href="/reports">▧　운용 보고서</a></nav><div className="sidebar-bottom"><div className="status-dot"><i/> Python Engine</div><p>G5 · 이 브라우저의 모의 장부</p></div></aside>
 <main><nav className="compact-nav" aria-label="작업 화면 바로가기"><a className="button" href={'/market?'+market}>시장 개요</a><a className="button" href={'/bonds?'+params}>채권 검색</a><a className="button" href="/credit">회사채 유통</a><a className="button" href={'/bonds/'+encodeURIComponent(params.get('selected')||'SYN-T01')+'/analytics?'+params}>채권 계산</a><a className="button" href={'/curves?'+params}>수익률 곡선</a><a className="button" href={'/strategies?'+params}>운용 전략</a><a className="button" href="/rv">상대가치</a><a className="button" href={'/portfolios?'+params}>모의 장부</a><a className="button" href={'/repo?'+params}>RP 데스크</a><a className="button" href="/reports">운용 보고서</a></nav><div className="page-heading"><div><div className="eyebrow">FIXED INCOME / {screen}</div><h1>{title} <span>{sub}</span></h1></div></div>{children}</main></div>
}
export function TermsPanel({bond:b}:{bond:BondTerm}){
 return <section className="panel"><div className="panel-heading"><h2>발행조건</h2><span className="unit">v{b.version_id}</span></div><div className="bond-detail">
 <code>{b.bond_id}</code><h3>{b.name}</h3><dl>{Object.entries({'발행인':b.issuer,'통화 / 종류':b.currency+' / '+b.asset_type,'표면금리':fmt(b.coupon_pct,3)+'%','지급주기':'연 '+b.frequency+'회','발행일':b.issue,'이자기산일':b.accrual,'만기일':b.maturity,'연구 프로필':b.profile,'유통가격 / YTM':b.source_id==='mofe_ktb_notice'?'개인 조회':'미수집','거래량 / 신용등급':b.source_id==='mofe_ktb_notice'?'개인 조회 / 미확보':'미확보','조건 수집일':b.available_at.slice(0,10)}).map(([k,v])=><div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
 {b.source_id==='mofe_ktb_notice'&&<a className="analyze-link" href={'/strategies?method=transactions&selected='+encodeURIComponent(b.bond_id)}>국고채 실거래 백테스트 →</a>}
 {/^https:\/\//.test(b.evidence_url)?<a className="source-link" href={b.evidence_url} target="_blank" rel="noreferrer">{b.source_id==='mofe_ktb_notice'?'재정경제부 국고채 발행공고 · 한국은행 게시':'발행조건 원문'} ↗</a>:<small>{b.evidence_url}</small>}
 </div></section>
}
