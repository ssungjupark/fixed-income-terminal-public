import {readFile,readdir} from 'node:fs/promises';
import assert from 'node:assert/strict';
import {loadPyodide} from 'pyodide';
const py=await loadPyodide();
py.FS.mkdirTree('/work/engine');
for(const file of await readdir('site/engine'))if(file.endsWith('.py'))py.FS.writeFile('/work/engine/'+file,await readFile('site/engine/'+file,'utf8'));
const raw=await readFile('site/data/markets.json','utf8'),db=JSON.parse(raw);
py.globals.set('raw',raw);py.runPython("import sys;sys.path.insert(0,'/work');from engine.public import initialize,dispatch;initialize(raw)");
const invoke=(action,p)=>JSON.parse(py.globals.get('dispatch')(action,JSON.stringify(p)));
const near=(a,b,tol=1e-8)=>assert.ok(Math.abs(a-b)<tol,`${a} differs from ${b}`);
for(const market of ['KR','US']){
 const rates=db[market];
 for(const [day,row] of Object.entries(rates)){
  for(const [tenor,value] of Object.entries(row)){
   const pair=db.comparisons[market][day][tenor];
   assert.equal(pair.length,2);
   for(const [i,point] of pair.entries()){
    if(!point)continue;
    const [base,bp]=point;
    assert.ok(Date.parse(day)-Date.parse(base)>=(i===0?1:7)*86400000);
    near(bp,(value-rates[base][tenor])*100);
   }
  }
 }
}
if(db.US['2026-12-07'])assert.deepEqual(db.comparisons.US['2026-12-07']['120'].map(p=>p[0]),['2026-12-04','2026-11-30']);
const p={issue:'2024-01-15',settle:'2024-01-15',maturity:'2026-01-15',coupon:4,frequency:2,kind:'yield_pct',value:6,face:100000000,shock:100};
const price=invoke('price',p);near(price.clean,96.2829015972);near(invoke('price',{...p,kind:'clean',value:price.clean}).ytm_pct,6);
const input={curve:'T06',date:'2024-01-15',tenor:2,months:12,shape:'parallel',shock:0,spread:0,funding:0,reinvest:0,cost:0};
const s=invoke('scenario',input);near(s.carry.pnl,4.63175734);near(s.carry.breakeven.move_bp,516);
const days=Object.keys(db.US).sort();const actual=invoke('scenario',{...input,curve:'US',date:days.at(-1),shock:25});near(actual.risk.shocked,actual.risk.base*Math.exp(-.0025*2));
const run=invoke('backtest',{start:days[0],end:days.at(-1),short:2,target:5,long:8,fee:1});
assert.equal(run.length,3);assert.ok(run.every(x=>x.rows.length>=2&&Number.isFinite(x.return_pct)));
console.log(JSON.stringify({clean:price.clean,ytm:price.ytm_pct,modified:price.modified,dv01:price.dv01_position,t06:s.carry.return_pct,base:actual.risk.base,shocked:actual.risk.shocked,strategies:run.map(x=>[x.strategy,x.rows.length,x.return_pct])}));
