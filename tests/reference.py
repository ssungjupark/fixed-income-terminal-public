"""Compare the browser test output against an independently installed private engine checkout."""
from datetime import date
from pathlib import Path
import json,math,sys
public=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(Path(sys.argv[1]).resolve()))
from engine.bonds import Terms,evaluate
from engine.curves import bootstrap,Curve,risk
from engine.strategy import backtest,zero_carry
raw=json.loads((public/'site/data/markets.json').read_text(encoding='utf-8'))
wasm=json.loads([line for line in sys.stdin if line.strip().startswith('{')][-1])
def check(label,x,y,tol=1e-8):
    assert abs(x-y)<tol,(label,x,y)
    print(label,format(x,'.12g'),format(y,'.12g'))
day=date.fromisoformat('2024-01-15')
term=Terms(day,day,date(2026,1,15),.04,2,'GEN_PERIODIC','KRW')
r=evaluate(term,day,'yield_pct',6,100000000,100)
for k,field in [('clean','clean'),('ytm','ytm_pct'),('modified','modified'),('dv01','dv01_position')]:check(k,wasm[k],r[field])
daily={}
errors=[]
for d,row in raw['US'].items():
    rates=[(float(t)/12,v/100) for t,v in row.items() if float(t)>=6]
    c,_=bootstrap(rates)
    errors.extend(abs(c.df(t)-math.exp(saved)) for t,saved in zip(*raw['zeros'][d]))
    daily[date.fromisoformat(d)]=c
assert max(errors)<1e-12
print('max DF difference',max(errors))
s=risk(daily[max(daily)],[(2,100.)],[(.5,25)],0,0)
for k in ('base','shocked'):check(k,wasm[k],s[k])
c=Curve((1.,2.),(-math.log1p(.03),-2*math.log1p(.04)))
check('T06',wasm['t06'],zero_carry(c,2,1,0,0,0)['return_pct'])
for kind,days,result in wasm['strategies']:
    expected=backtest(daily,kind,2,5,8,1)
    assert len(expected['rows'])==days
    check(kind,result,expected['return_pct'])
