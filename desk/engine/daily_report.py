"""G6 personal report. All totals are in KRW. The base NAV already includes repo."""
from datetime import date, timedelta
from decimal import Decimal as D
from hashlib import sha256
import json
from engine.credit_book import run, schedule, won


def digest(obj):
    return sha256(json.dumps(obj,default=str,sort_keys=True,allow_nan=False,separators=(',',':')).encode()).hexdigest()


def active(events,day):
    stack=[]
    if len(events)>500 or len({x['id'] for x in events})!=len(events):
        raise ValueError('회사채 전표 중복 또는 한도 초과')
    for e in events:
        if e.get('reverse'):
            if not stack or stack[-1]['id']!=e['reverse']:
                raise ValueError('취소 전표 대사 불일치')
            stack.pop()
        else:
            stack.append(e)
    return [x for x in stack if x['day']<=day]


def combine(report,book,body):
    f=report['facts'] if report else None
    day=body['day']
    stamp=date.fromisoformat(day)
    if f and (f['day']!=day or f['id']!=body['close'] or f['revision']!=book['revision']):
        raise ValueError('마감일 또는 장부 버전 불일치')
    if report and (report['namespace']!='actual' or f['base_ccy']!='KRW' or set(f['totals'])!={'KRW'}):
        raise ValueError('실종목 원화 단일통화 장부만 회사채와 통합합니다.')
    if f and (f['status']!='complete' or f['nav'] is None):
        raise ValueError('부분 평가입니다. 가격과 환율을 확인한 후 다시 마감하세요.')
    t=f['totals']['KRW'] if f else {}
    def val(key):
        value=D(str(t[key])) if f else D(0)
        if not value.is_finite():
            raise ValueError('마감 금액 오류')
        return value
    events=active(body.get('events',[]),day)
    if not events and not f:
        raise ValueError('해당 날짜까지의 회사채 모의 거래 또는 저장한 일마감이 필요합니다.')
    credit=run(dict(events=events,day=day,quotes=body.get('quotes',[]),steps=1,jump=50,spread=50))
    risk=credit['totals']
    cash=credit['cash'] if events else 0
    capital=val('capital')+(1000000000 if events else 0)
    assets=val('assets')+risk['value']
    repo=val('repo_loan')-val('repo_debt')+val('repo_margin')+val('repo_accrued')
    unsettled=val('receivable')-val('payable')
    nav=val('nav')+(credit['nav'] if events else 0)
    net=val('pnl')+credit['net']
    if (nav!=capital+net or nav!=assets+cash+val('cash')+repo+unsettled
            or (f and D(str(f['nav']))!=val('nav'))):
        raise ValueError('원장 순자산 대사 불일치')
    dv=None if f and t['dv01'] is None else val('dv01')+D(str(risk['dv01']))
    held=credit['positions']
    stale=sum(p['source']!='거래수익률' for p in held)
    charges=val('fees')+credit['fees']
    summary=[
        ['순자산',nav],['순출자금',capital],['누적 순손익',net],['현금 합계',cash+val('cash')],
        ['기본 장부 채권',val('assets')],['회사채 평가액',risk['value']],['RP 순잔액·경과 포함',repo],
        ['미수 − 미지급',unsettled],['합산 DV01 (원/bp)',dv],['회사채 CS01 (원/bp)',risk['dv01']],
        ['회사채 +50bp',risk['spread']],['회사채 +100bp',risk['combined']]]
    slices=[['기본 장부 · RP 포함',val('capital'),val('cash'),val('assets'),val('pnl'),val('nav')],
            ['회사채 별도 계정',1000000000 if events else 0,cash,risk['value'],credit['net'],credit['nav'] if events else 0]]
    breakdown=[['매매 실현 (회사채 비용 내재)',val('realized'),credit['realized']],['미실현 (회사채 비용 내재)',val('unrealized'),risk['pnl']],
               ['이자·쿠폰·RP 경과',val('interest'),credit['income']],['기본 장부 비용 차감',-val('fees'),0]]
    if sum(row[1]+row[2] for row in breakdown)!=net:
        raise ValueError('손익 분해 대사 불일치')
    funding=[['RP 차입',val('repo_debt')],['역RP 대여',val('repo_loan')],['현금마진',val('repo_margin')],
             ['RP 경과이자',val('repo_accrued')],['기본 장부 결제 미수',val('receivable')],['기본 장부 결제 미지급',val('payable')]]
    positions=[]
    for p in f['positions'] if f else []:
        if D(str(p['face'])):
            positions.append(['기본',p['name'],str(p['bond_id'])+' v'+str(p['version_id']),D(str(p['face'])),
                              D(str(p['value'])),None if p.get('dv01') is None else D(str(p['dv01'])),p.get('price_source') or '마감 평가'])
    terms={e['term']['isin']:e['term'] for e in events}
    horizon=(stamp+timedelta(days=30)).isoformat()
    movements={}
    for e in book['cash_schedule'] if book else []:
        if e['currency']=='KRW' and day<str(e['day'])<=horizon:
            movements.setdefault(str(e['day']),[D(0),D(0)])[0]+=D(str(e['amount']))
    for p in held:
        positions.append(['회사채',p['name'],p['isin'],p['units']*10000,p['value'],p['dv01'],p['source']])
        term=terms[p['isin']]
        for due in schedule(term)[1:]:
            if day<due<=horizon:
                movements.setdefault(due,[D(0),D(0)])[1]+=won(D(str(term['coupon']))*25*p['units'])+(10000*p['units'] if due==term['maturity'] else 0)
    flows=[]
    basecash=val('cash')
    corp=cash
    for d,(x,y) in sorted(movements.items()):
        basecash+=x
        corp+=y
        flows.append([d,x,y,basecash,corp])
    warnings=[]
    if stale:
        warnings.append(f'회사채 {stale}종목은 당일 관측 대신 마지막 체결금리를 유지했습니다.')
    if any(not e['market'] for e in events):
        warnings.append('회사채 가정 금리 체결이 포함됩니다.')
    if dv is None:
        warnings.append('기본 장부의 위험값 누락으로 합산 DV01을 보류합니다.')
    gaps=[x[0] for x in flows if min(x[3:])<0]
    if gaps:
        warnings.append('30일 내 계정별 첫 현금 부족일 '+gaps[0])
    info=dict(day=day,model='G6.1 / KR-Q1',base=f['id'] if f else None,revision=f['revision'] if f else None,
        name=report['name'] if report else '회사채 단독',credit=digest(events),count=len(events),
        summary=summary,slices=slices,breakdown=breakdown,funding=funding,positions=positions,flows=flows,warnings=warnings,
        notes=[f'순자산 {nav:,.0f}원 = 순출자금 {capital:,.0f}원 + 누적 순손익 {net:,.0f}원.',
               f'거래비용 {charges:,.0f}원 차감 후 기준입니다. RP 경과이자와 원금은 기본 장부에 반영됐습니다.',
               f'회사채 전 종목에 스프레드 +50bp와 가정 등급 하락 +50bp를 동시에 적용한 평가손익은 {risk["combined"]:+,}원입니다.'])
    info=json.loads(json.dumps(info,default=lambda x:int(x) if x==int(x) else float(x),allow_nan=False))
    return dict(info,id=digest(info))


def daily(store,body):
    report=book=None
    if body.get('close'):
        report=store.reports(body['close'])
        f=report['facts']
        book=store.detail(report['portfolio_id'],date.fromisoformat(f['day']),f['revision'])
    result=combine(report,book,body)
    result['period']=[]
    if report and f.get('previous_id') and f.get('period_pnl') is not None:
        old=store.reports(f['previous_id'])
        prev=old['facts']
        if (str(old['portfolio_id'])!=str(report['portfolio_id']) or prev['day']>=body['day']
                or prev['status']!='complete' or set(prev['totals'])!={'KRW'}):
            raise ValueError('직전 마감 범위 확인 필요')
        prior_events=active(body.get('events',[]),prev['day'])
        prior=run(dict(day=prev['day'],events=prior_events,quotes=body.get('priorQuotes',[])))
        if any(p['source']!='거래수익률' for p in prior['positions']):
            result['warnings'].append('직전 마감 회사채 일부는 최종 체결금리 유지 기준입니다.')
        contribution=result['slices'][1][4]-prior['net']
        base=int(D(str(f['period_pnl'])))
        result['period']=[[prev['day'],body['day'],base,contribution,base+contribution]]
        result['notes'].append(f"직전 기본 마감 {prev['day']} 대비 통합 기간 손익 {base+contribution:+,}원 · 회사채 정정 반영 기준.")
    else:
        result['notes'].append('비교 가능한 직전 기본 마감이 없어 통합 기간 손익은 산출하지 않았습니다.')
    result.pop('id')
    result['id']=digest(result)
    return dict(result,downloads=files(result))



def files(r):
    """Only personal derived account totals, no quotes, position names or references."""
    from io import BytesIO, StringIO
    import base64, csv, zipfile
    from html import escape
    lines=[['G6 개인 모의 운용 / 외부 재배포 금지',r['day']],['ID',r['id']],
           ['원화 장부',r['name']],['기본 마감',r['base'] or '없음'],['회사채 전표 대사',r['credit']],
           ['단위','원 / DV01·CS01 원 per bp'],['모형',r['model']],['자료','개인 모의 원장 · 금융위 거래 YTM 또는 가정 금리 · 경과 포함 모형가'],
           ['계정','순출자금','현금','채권평가','누적 순손익','순자산'],*r['slices'],
           ['직전 마감','현재 마감','기본 손익','회사채 손익','합산 손익'],*r.get('period',[]),['요약','금액'],*r['summary'],['손익','기본 장부','회사채'],*r['breakdown'],
           ['조달·결제','금액'],*r['funding'],['일자','기본 증감','회사채 증감','기본 현금','회사채 현금'],*r['flows'],
           *[['유의',x] for x in r['warnings']]]
    buf=StringIO()
    writer=csv.writer(buf,quoting=csv.QUOTE_ALL)
    sheet=[]
    for row in lines:
        writer.writerow(["'"+x if isinstance(x,str) and x.lstrip().startswith(('=','+','-','@')) else x for x in row])
        cells=[]
        for value in row:
            if isinstance(value,(int,float)):
                cells.append(f'<c t="n"><v>{value}</v></c>')
            else:
                text=escape(''.join(c for c in str(value if value is not None else '—') if ord(c)>=32))
                cells.append(f'<c t="inlineStr"><is><t>{text}</t></is></c>')
        sheet.append('<row>'+''.join(cells)+'</row>')
    out=BytesIO()
    ns='http://schemas.openxmlformats.org/spreadsheetml/2006/main'
    rel='http://schemas.openxmlformats.org/officeDocument/2006/relationships'
    def relationship(kind,target):
        return f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="{rel}/{kind}" Target="{target}"/></Relationships>'
    with zipfile.ZipFile(out,'w') as z:
        z.writestr('[Content_Types].xml','<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>')
        z.writestr('_rels/.rels',relationship('officeDocument','xl/workbook.xml'))
        z.writestr('xl/_rels/workbook.xml.rels',relationship('worksheet','worksheets/sheet1.xml'))
        z.writestr('xl/workbook.xml',f'<workbook xmlns="{ns}" xmlns:r="{rel}"><sheets><sheet name="Daily" sheetId="1" r:id="rId1"/></sheets></workbook>')
        z.writestr('xl/worksheets/sheet1.xml',f'<worksheet xmlns="{ns}"><cols><col min="1" max="6" width="24" customWidth="1"/></cols><sheetData>{"".join(sheet)}</sheetData></worksheet>')
    return {k:base64.b64encode(v).decode() for k,v in [('csv',buf.getvalue().encode('utf-8-sig')),('xlsx',out.getvalue())]}
