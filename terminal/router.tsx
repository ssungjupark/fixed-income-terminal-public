import {Fragment} from 'react';
import {createRoot} from 'react-dom/client';
import Terminal from './Terminal';
import {Lab} from './app/curves/lab';
import Screener from './app/bonds/page';
import Analyzer from './app/bonds/[id]/analytics/page';
import Credit from './app/credit/page';
import RV from './app/rv/page';
import Strategy from './app/strategies/page';
import {Portfolios} from './app/portfolios/desk';
import Reports from './app/portfolios/reports';
import Repo from './app/repo/page';

const legacy:Record<string,string>={'#market':'/curves','#price':'/bonds/SYN-T01/analytics','#scenario':'/curves?curve_market=US','#backtest':'/strategies','#sources':'/market#sources'};
export function mount(){
 const root=createRoot(document.getElementById('terminal')!);
 function navigate(url:string){history.pushState(null,'',url);render();window.scrollTo(0,0);}
 document.addEventListener('click',event=>{
  const link=event.target instanceof Element?event.target.closest('a[href]'):null;
  if(!(link instanceof HTMLAnchorElement)||event.defaultPrevented||event.button!==0||event.metaKey||event.ctrlKey||event.shiftKey||event.altKey||link.target||link.hasAttribute('download')||link.origin!==location.origin)return;
  if(!/^\/(market|curves|bonds|credit|rv|strategies|portfolios|reports|repo)(\/|$)/.test(link.pathname))return;
  event.preventDefault();navigate(link.href);
 });
 window.addEventListener('popstate',render);
 window.addEventListener('terminal-navigate',event=>navigate((event as CustomEvent<string>).detail));
 function render(){
 const {pathname,hash}=location;
 if(pathname==='/analysis.html'||(pathname==='/'&&hash in legacy)){location.replace(legacy[hash]||'/curves');return;}
 const parts=pathname.split('/').filter(Boolean);
 const page=(content:React.ReactNode)=>root.render(<Fragment key={location.href}>{content}</Fragment>);
 switch(parts[0]){
  case 'curves':page(<Lab/>);break;
  case 'credit':page(<Credit/>);break;
  case 'rv':page(<RV/>);break;
  case 'strategies':page(<Strategy/>);break;
  case 'reports':page(<Reports closeId={location.hash.slice(1)}/>);break;
  case 'repo':page(<Repo/>);break;
  case 'portfolios':page(<Portfolios id={parts[1]}/>);break;
  case 'bonds':page(parts[1]?<Analyzer params={Promise.resolve({id:decodeURIComponent(parts[1])})}/>:<Screener/>);break;
  default:page(<Terminal/>);
 }
 }
 render();
}
