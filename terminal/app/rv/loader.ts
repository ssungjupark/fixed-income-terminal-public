import {api} from '../bonds/workspace';
import {connected,ownerQuotes,pairUrl} from '../strategies/privateFsc';
export const connectUrl=pairUrl;
export function loader(){
 let cache:any, key='';
 return async (p:any,refresh:boolean,progress:(s:string)=>void)=>{
  if(!await connected())throw Error('연결 필요');
  const id=[p.market,p.start,p.end].join('/');
  if(refresh||!cache||key!==id){
   const items=(await api('/bonds?currency=KRW&namespace=actual&limit=100')).rows.filter((b:any)=>b.source_id==='mofe_ktb_notice'&&b.issue<=p.end&&b.maturity>p.end);
   const tapes=[];
   for(let i=0;i<items.length;i+=3){
    progress('금융위 종목 시세 확인 중 · '+i+' / '+items.length);
    tapes.push(...await Promise.all(items.slice(i,i+3).map(async(b:any)=>{
      const {rows,time}=await ownerQuotes(b.bond_id,p.market,b.issue>p.start?b.issue:p.start,p.end,undefined,true);
      return {id:b.bond_id,rows,checked:time};
    })));
   }
   key=id;cache=tapes;
  }
  progress('ECOS 곡선 대사 및 Python 백테스트 계산 중');
  return api('/strategies/rv',{settings:p,tapes:cache});
 };
}
