import {createRoot} from 'react-dom/client';
import Terminal from './Terminal';
import './globals.css';

if(['#price','#scenario','#backtest','#sources'].includes(location.hash)){
 location.replace('/analysis.html'+location.hash);
}else{
 createRoot(document.getElementById('terminal')!).render(<Terminal/>);
}
