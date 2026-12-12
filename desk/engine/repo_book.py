"""RP events replayed inside the portfolio's existing locked transaction."""
from collections import defaultdict
from datetime import date
from decimal import Decimal as D
from engine.repo import accrued, margin, ZERO


class RepoBook:
    def __init__(self, masters, namespace, rounding, conflict):
        self.contracts={}
        self.locked=defaultdict(D)
        self.masters=masters
        self.rounding=lambda x,c: rounding(x,c,namespace)
        self.conflict=conflict

    def allocate(self, repo, rows, day, lots, pledged, free):
        b=repo['terms']
        ccy=b['currency']
        lend=b['direction']=='lend'
        for row in repo['collateral']:
            if not lend:
                self.locked[row['lot']]-=D(row['face'])
                pledged[row['version_id']]-=D(row['face'])
        normalized=[]
        for incoming in rows:
            row=dict(incoming)
            version=row['version_id']
            asset=self.masters[version]
            if not asset['issue']<=day or asset['maturity']<=date.fromisoformat(b['end']):
                raise ValueError('담보 발행일 또는 환매 후 잔존만기 확인')
            if asset['currency']==ccy:
                if row.get('fx') is not None and D(row['fx'])!=1:raise ValueError('동일 통화 환율은 1')
                row['fx']='1'
            if lend:
                if row['lot'] is not None:raise ValueError('역RP 수취담보에는 자기 매수 전표를 지정할 수 없습니다')
            else:
                lot=next((l for l in lots if l['buy']==row['lot'] and l['version_id']==version and l['settle']<=day),None)
                qty=D(row['face'])
                if not lot or qty>lot['face']-self.locked[row['lot']] or qty>free(version,day):
                    raise self.conflict('결제 완료 매수 lot의 담보 가능 액면 초과')
                self.locked[row['lot']]+=qty
                pledged[version]+=qty
            normalized.append(row)
        exposure=D(b['principal'])+accrued(b,day)
        coverage=margin(exposure,normalized,repo['cash_margin'],ZERO,ZERO,ZERO,ccy)
        if coverage['effective'] is None:raise ValueError('담보 환율 필요')
        if coverage['shortfall']:raise self.conflict('배정 후 유효담보가 약정 노출액보다 작습니다')
        repo.update(collateral=normalized,value_day=day)

    def event(self, kind, event, day, lots, pledged, free, post):
        b=event['body']
        seq=event['seq']
        if kind=='repo':
            repo=dict(seq=seq,terms=b,collateral=[],cash_margin=ZERO,pending=ZERO,closed=False)
            self.contracts[seq]=repo
        else:
            repo=self.contracts.get(seq if kind=='repo_end' else b['repo_seq'])
            if not repo or repo['closed']:raise self.conflict('기준일에 유효한 RP 약정이 필요합니다')
        t=repo['terms']
        ccy=t['currency']
        borrow=t['direction']=='borrow'
        sign=1 if borrow else -1
        account='repo_debt' if borrow else 'repo_loan'
        ref=f"RP/{repo['seq']}/{seq}/{kind}"
        principal=D(t['principal'])
        if kind=='repo':
            if self.rounding(principal,ccy)!=principal:raise ValueError('원금의 통화 현금단위 확인')
            if principal+accrued(t,date.fromisoformat(t['end']))<=0:raise ValueError('환매액은 양수여야 합니다')
            self.allocate(repo,b['collateral'],day,lots,pledged,free)
            post(day,ref,ccy,{'cash':sign*principal,account:-sign*principal})
        elif kind=='repo_replace':
            self.allocate(repo,b['collateral'],day,lots,pledged,free)
        elif kind=='repo_margin':
            amount=D(b['amount'])
            if self.rounding(amount,ccy)!=amount:raise ValueError('마진 현금단위 확인')
            if b['action']=='notice':
                repo['pending']+=amount
                return
            if b['action']=='settle':
                if amount>repo['pending']:raise self.conflict('미결제 콜 초과')
                repo['pending']-=amount
            else:
                if amount>repo['cash_margin']:raise self.conflict('기수수 마진 초과')
                amount=-amount
            repo['cash_margin']+=amount
            post(day,ref,ccy,{'cash':-sign*amount,'repo_margin':sign*amount})
        elif kind=='repo_end':
            cost=self.rounding(accrued(t,day),ccy)
            refund=repo['cash_margin']
            post(day,ref,ccy,{'cash':-sign*(principal+cost),account:sign*principal,'interest':sign*cost})
            post(day,ref+'/margin_return',ccy,{'cash':sign*refund,'repo_margin':-sign*refund})
            for row in repo['collateral']:
                if borrow:
                    self.locked[row['lot']]-=D(row['face'])
                    pledged[row['version_id']]-=D(row['face'])
            repo.update(closed=True,cash_margin=ZERO,pending=ZERO)

    def coupons(self, version, day, coupon_per_face, post):
        """Return the borrower's manufactured portion. Reverse repo passes receipts through."""
        ccy=self.masters[version]['currency']
        substitutes=ZERO
        pledged_face=ZERO
        for repo in self.contracts.values():
            if repo['closed']:continue
            face=sum((D(r['face']) for r in repo['collateral'] if r['version_id']==version),ZERO)
            payment=self.rounding(face*coupon_per_face,ccy)
            if not face:continue
            ref=f"RP/{repo['seq']}/{version}/{day}"
            if repo['terms']['direction']=='borrow':
                # Split a single rounded issuer coupon without rounding each lot up.
                pledged_face+=face
                total=self.rounding(pledged_face*coupon_per_face,ccy)
                payment=total-substitutes
                substitutes=total
                post(day,ref+'/substitute',ccy,{'cash':payment,'coupon_due':-payment})
            else:
                post(day,ref+'/received',ccy,{'cash':payment,'coupon_pass':-payment})
                post(day,ref+'/passed',ccy,{'cash':-payment,'coupon_pass':payment})
        return substitutes
