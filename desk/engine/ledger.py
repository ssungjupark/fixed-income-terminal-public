"""Decimal, trade-date FIFO book with settlement-date cash and opening-of-day coupon rights."""
from collections import defaultdict
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from engine.repo_book import RepoBook
from engine.bonds import Terms, cashflows

D=Decimal
ZERO=D(0)
HUNDRED=D(100)


class Conflict(ValueError):
    pass


def terms(row):
    return Terms(row['issue'],row['accrual'],row['maturity'],float(row['coupon_pct'])/100,
                 row['frequency'],row['profile'],row['currency'])


def money(value,ccy,namespace):
    quantum=D(1) if ccy=='KRW' and namespace=='actual' else D('.01')
    return value.quantize(quantum,rounding=ROUND_HALF_UP)


def active_events(events):
    cancelled={e['reversal_of'] for e in events if e['reversal_of'] is not None}
    order={}
    active=[]
    for e in events:
        seq=e['seq']
        order[seq]=order[e['reversal_of']] if e['kind']=='amend' else e.get('order',seq)
        if seq not in cancelled and e['kind']!='reverse':
            active.append(dict(e,kind='trade' if e['kind']=='amend' else e['kind'],order=order[seq]))
    return active


def project(events,masters,namespace,until,validate_cash=True):
    """Commands up to a ledger revision define a restated economic history."""
    events=active_events(events)
    agenda=[]
    lots=[]
    matches=[]
    postings=defaultdict(Decimal)
    balances=defaultdict(lambda:defaultdict(Decimal))
    settled=defaultdict(Decimal)
    pledged=defaultdict(Decimal)
    repos=RepoBook(masters,namespace,money,Conflict)
    flows=[]
    for e in events:
        if e['day']>until:continue
        kind=e['kind']
        # All cash contributions are marked after that date's closing valuation.
        priority=4 if kind=='cash' else 2
        agenda.append((e['day'],priority,e['order'],kind,e))
        if kind=='repo':
            end=date.fromisoformat(e['body']['end'])
            if end<=until:agenda.append((end,1,e['seq'],'repo_end',e))
        if kind=='reserve':
            release=date.fromisoformat(e['body']['release'])
            if release<=until:agenda.append((release,-1,e['seq'],'release',e))
        if kind=='trade':
            settlement=date.fromisoformat(e['body']['settle'])
            if settlement<=until:
                agenda.append((settlement,3 if settlement==e['day'] else 1,e['seq'],'settle',e))
    for version,row in masters.items():
        if row['issue']>until:continue
        cf,_=cashflows(terms(row),max(row['issue'],row['accrual']))
        for payment in cf:
            if payment['payment']<=until:
                agenda.append((payment['payment'],0,version,'income',(version,payment)))
    def post(day,ref,ccy,lines):
        if sum(lines.values(),ZERO)!=0:raise ArithmeticError('전표 차대 불일치')
        for account,amount in lines.items():
            if amount:
                postings[day,ref,ccy,account]+=amount
                balances[ccy][account]+=amount
    def consume(version,face,day,ref,settled_only):
        remaining=face
        cost=ZERO
        for lot in lots:
            if lot['version_id']!=version or not lot['face'] or (settled_only and lot['settle']>day):continue
            take=min(remaining,lot['face']-repos.locked[lot['buy']])
            if not take:continue
            basis=lot['cost'] if take==lot['face'] else money(lot['cost']*take/lot['face'],masters[version]['currency'],namespace)
            lot['face']-=take
            lot['cost']-=basis
            matches.append(dict(sale=ref,buy=lot['buy'],face=take,cost=basis,version_id=version))
            remaining-=take
            cost+=basis
            if not remaining:break
        if remaining:raise Conflict('결제 완료 FIFO 잔고 부족')
        return cost
    def free(version,day):
        return sum((l['face'] for l in lots if l['version_id']==version and l['settle']<=day),ZERO)-pledged[version]
    last=None
    def check_cash():
        if validate_cash and any(accounts['cash']<0 for accounts in balances.values()):raise Conflict('결제일 통화별 현금 부족')
    for day,_,seq,kind,item in sorted(agenda,key=lambda a:a[:3]):
        if day!=last:check_cash()
        last=day
        if kind=='income':
            version,cf=item
            face=settled[version]
            coupon_rate=masters[version]['coupon_pct']/100/masters[version]['frequency'] if cf['coupon'] else ZERO
            substitutes=repos.coupons(version,day,coupon_rate,post)
            if not face:continue
            ccy=masters[version]['currency']
            ref=f'{version}/{day}'
            coupon=money(face*masters[version]['coupon_pct']/100/masters[version]['frequency'],ccy,namespace) if cf['coupon'] else ZERO
            post(day,ref+'/right',ccy,{'coupon_due':coupon,'interest':-coupon})
            post(day,ref+'/coupon',ccy,{'cash':coupon-substitutes,'coupon_due':substitutes-coupon})
            if cf['principal']:
                if pledged[version]:raise Conflict('만기 전 담보 해제가 필요합니다')
                cost=consume(version,face,day,ref,True)
                redemption=money(face,ccy,namespace)
                post(day,ref+'/maturity',ccy,{'cash':redemption,'book':-cost,'realized':cost-redemption})
                settled[version]=ZERO
            continue
        b=item['body']
        seq=item['seq']
        ref=str(seq)
        if kind in ('repo','repo_end','repo_replace','repo_margin'):
            repos.event(kind,item,day,lots,pledged,free,post)
            continue
        ccy=b['currency']
        if kind=='cash':
            amount=D(b['amount'])
            post(day,ref+'/cash',ccy,{'cash':amount,'capital':-amount})
            flows.append(dict(day=day,currency=ccy,amount=amount))
            continue
        version=item['term_version']
        face=D(b['face'])
        if kind in ('reserve','release'):
            delta=face if kind=='reserve' else -face
            if delta>free(version,day) or pledged[version]+delta<0:raise Conflict('담보 설정·해제 가능 액면 초과')
            pledged[version]+=delta
            continue
        buy=b['side']=='buy'
        fee=money(D(b['fee']),ccy,namespace)
        ai=D(b['ai'])
        clean=D(b['price'])-(ai if b['basis']=='dirty' else ZERO)
        clean_amount=money(face*clean/100,ccy,namespace)
        gross=money(face*(clean+ai)/100,ccy,namespace)
        accrued=gross-clean_amount
        net=gross+fee if buy else gross-fee
        bridge='payable' if buy else 'receivable'
        if kind=='settle':
            cash=-net if buy else net
            post(day,ref+'/settle',ccy,{'cash':cash,bridge:-cash})
            settled[version]+=face if buy else -face
        elif buy:
            lots.append(dict(buy=seq,version_id=version,settle=date.fromisoformat(b['settle']),face=face,cost=clean_amount))
            post(day,ref+'/buy',ccy,{'book':clean_amount,'interest':accrued,'fees':fee,bridge:-net})
        else:
            if free(version,day)<face:raise Conflict('매도 가능 결제 액면 부족 · 미결제/담보 확인')
            cost=consume(version,face,day,ref,True)
            post(day,ref+'/sell',ccy,{'book':-cost,'realized':cost-clean_amount,
                                      'interest':-accrued,'fees':fee,bridge:net})
    check_cash()
    positions=[]
    for version,row in masters.items():
        held=[l for l in lots if l['version_id']==version and l['face']]
        face=sum((l['face'] for l in held),ZERO)
        if face or settled[version]:
            positions.append(dict(bond_id=row['bond_id'],name=row['name'],version_id=version,currency=row['currency'],
                                  face=face,settled=settled[version],free=free(version,until),pledged=pledged[version],
                                  cost=sum((l['cost'] for l in held),ZERO),maturity=row['maturity']))
    return dict(positions=positions,lots=[dict(l,available=l['face']-repos.locked[l['buy']]) for l in lots if l['face']],
                repos=list(repos.contracts.values()),matches=matches,
                balances=balances,flows=flows,postings=postings)


def performance(nav,previous,external):
    if nav is None or previous is None:return None,None
    pnl=nav-previous-external
    return pnl,(nav-external)/previous-1 if previous>0 else None
