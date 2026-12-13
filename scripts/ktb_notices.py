"""Collect nominal Treasury bond terms from the minister's National Bond Act notices."""
from datetime import date, datetime, timezone
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup
from pypdf import PdfReader

INDEX = 'https://ktb.mofe.go.kr/isuNdReprchsPblanc.do'
OUTPUT = Path(__file__).resolve().parents[1] / 'desk' / 'ktb_terms.json'
CODE = r'(\d{5})-(\d{4})-(\d{2})(\d{2})'
DATE = r'(\d{4})\.(\d{1,2})\.(\d{1,2})'

def read_date(text, label):
    found = re.search(label + r'[:：]?' + DATE, text)
    if not found:
        raise ValueError('공고 날짜 확인 필요: ' + label)
    return date(*map(int, found.groups()))

def parse_notice(raw, code, url, captured):
    pages = PdfReader(BytesIO(raw)).pages
    head = ''.join(pages[0].extract_text().split())
    details = ''.join(''.join(p.extract_text().split()) for p in pages[1:])
    coupon, yymm, tenor, tranche = re.fullmatch(CODE, code).groups()
    # The final two digits of the auction code distinguish reopenings.
    base = code[:-2] + '00'
    if not all(item in head for item in ('국채법제5조','국고'+code,'국고'+base,'통합발행','장관')):
        raise ValueError('발행 공고와 통합발행 종목 표기가 다릅니다: '+code)
    if not re.search(r'매6개월후급', details) or '일시상환' not in details:
        raise ValueError('반기 이표·원금 일시상환 미확인: '+code)
    issue = read_date(head, '발행일자')
    maturity = read_date(head, '상환일자')
    payment = read_date(head, '대금납입일')
    if maturity.strftime('%y%m') != yymm or issue.replace(year=issue.year+int(tenor)) != maturity:
        raise ValueError('만기·발행일 불일치: '+code)
    if max(payment, issue) > captured.date():
        return None
    return dict(bond_id='KTB-'+base, namespace='actual',source_id='mofe_ktb_notice',
                name=f'국고{coupon}-{yymm} · 국고채 {int(tenor)}년',issuer='대한민국 정부',
                currency='KRW',asset_type='국고채',issue=str(issue),accrual=str(issue),maturity=str(maturity),
                coupon_pct=format(Decimal(coupon)/1000,'.3f'),frequency=2,profile='KTB_ISSUE_MODEL',
                evidence_url=url,evidence_sha256=sha256(raw).hexdigest(),available_at=captured.isoformat())

def collect(client):
    records = {}
    for page in range(1,11):
        resp=client.get(INDEX,params={'pageIndex':page})
        resp.raise_for_status()
        for a in BeautifulSoup(resp.content,'html.parser').select('table tbody a'):
            title=''.join(a.stripped_strings)
            match=re.search(r'국고\s*'+CODE+r'.*국고채권\s*발행공고',title)
            if not match or int(match[1])==0:
                continue
            code='-'.join((match[1],match[2],match[3]+match[4]))
            ident='KTB-'+code[:-2]+'00'
            if ident in records:
                continue
            source=re.fullmatch(r"javascript:popup\('(https://www\.bok\.or\.kr/portal/bbs/P0001794/view\.do\?[^']+)'\)",a['href'])
            if not source:
                raise ValueError('공식 게시물 링크를 확인하세요')
            url=source[1]
            notice=client.get(url)
            notice.raise_for_status()
            links={x['href'] for x in BeautifulSoup(notice.content,'html.parser').select('a[href]') if re.fullmatch(r'/fileSrc/portal/[\w/.-]+\.pdf',x['href'],re.I)}
            if len(links)!=1:
                raise ValueError('공고 PDF를 확인하세요: '+url)
            pdf=client.get(urljoin(url,links.pop()))
            pdf.raise_for_status()
            term=parse_notice(pdf.content,code,url,datetime.now(timezone.utc))
            if term:
                records[ident]=term
                print(term['name'],term['issue'],term['maturity'],flush=True)
    return records

def main():
    with httpx.Client(follow_redirects=True,timeout=30) as client:
        records=collect(client)
    if not records:
        raise ValueError('발행조건이 없습니다')
    old=json.loads(OUTPUT.read_text(encoding='utf8')) if OUTPUT.exists() else []
    by_id={v['bond_id']:v for v in old}
    for ident,term in sorted(records.items()):
        if ident in by_id:
            existing=by_id[ident]
            if any(existing[k]!=v for k,v in term.items() if k not in {'evidence_url','evidence_sha256','available_at'}):
                raise ValueError('기존 발행조건 변경 검토 필요: '+ident)
            continue
        term['version_id']=max((v['version_id'] for v in by_id.values()),default=10000)+1
        by_id[ident]=term
    tmp=OUTPUT.with_suffix('.tmp')
    tmp.write_text(json.dumps(list(by_id.values()),ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    tmp.replace(OUTPUT)
    print('공개 국고채',len(by_id))

if __name__=='__main__':
    main()
