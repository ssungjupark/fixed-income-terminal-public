# Fixed Income Terminal · Public Edition

[공개 터미널 바로 열기](https://fixed-income-terminal-public.vercel.app) · [가격 계산기](https://fixed-income-terminal-public.vercel.app/bonds/SYN-T01/analytics) · [전략 비교](https://fixed-income-terminal-public.vercel.app/strategies)

금융권 취업 포트폴리오용 한·미 국채 분석 터미널. 방문자는 로그인 없이 금리와 과거 변동을 비교하고 가격, YTM, 듀레이션, DV01, 금리 충격, 캐리·롤다운 및 세 가지 가상채권 전략을 계산할 수 있습니다.

## 시장 홈

기본 주소와 `/market`은 로컬 Fixed Income Terminal의 React 시장 화면과 동일한 글로벌 CSS를 사용합니다. 시장·원천 필터, 지표 검색과 선택, 정보가용시각, 기준일, 고정 링크, 월간·분기 시계열, CSV와 테마 전환을 지원합니다. 수익률 곡선, 채권 검색·계산, 운용 전략, 모의 장부, RP 데스크는 로컬 앱의 React 화면과 스타일을 사용합니다. 모의 거래와 마감은 방문자 브라우저의 IndexedDB에 보존합니다. 브라우저 사이트 데이터를 지우면 해당 장부도 삭제됩니다. 운용 보고서는 로컬과 같이 준비 단계입니다.

시장 홈의 국내 지표는 로컬과 같은 한국은행 ECOS 16계열입니다. 기준금리(722Y001)와 시장금리(817Y002)의 국고채 8개 만기, AA−·BBB− 3년 및 AA− 민평, 콜·CD·CP·KOFR를 사용합니다. 한국 10년−3년, AA−−국고, BBB−−AA− 스프레드는 같은 관측일에서 계산합니다. 미국은 Treasury 일별 파금리와 뉴욕 연은 SOFR·EFFR·목표 범위입니다. `scripts/terminal_data.py`가 원본 시장 엔진의 비교식으로 일별 자료를 계산해 `site/data/terminal.json`을 생성합니다. 2024 검산용 미 국채는 재무부 원본에서 받은 별도 참조 구간을 사용합니다. 화면은 선택한 스냅숏의 생성 시각을 표시하고 과거 공표 빈티지(PIT) 요청을 제한합니다. 캘린더의 날짜 지정 항목은 `terminal/calendar.json`에 보존한 공식 일정 스냅숏입니다.

## 분석 화면 업데이트

로컬 화면 원본은 apps/web/app입니다. 대응하는 terminal/app 컴포넌트·CSS와 desk/engine 계산 엔진을 함께 갱신한 뒤 tests/test_desk.py와 빌드를 실행합니다. 이 시험은 Python에 pydantic 2, NumPy, SciPy가 설치된 환경에서 실행합니다. 장부 조회·거래·마감에 사용하는 SQLite는 브라우저의 전용 워커 안에서만 열립니다. 탭 간 쓰기는 Web Locks로 직렬화합니다. Python 패키지는 빌드 시 다운로드하여 Pyodide 잠금 파일의 해시를 검증한 뒤 같은 사이트에서 제공합니다.

## 배포와 실행

Vercel Hobby 정적 사이트로 실행합니다. 프로덕션 빌드 명령은 `npm run build`, 결과 폴더는 `dist`입니다. API 키나 데이터베이스 설정은 필요하지 않습니다. Python 계산은 같은 사이트에서 제공하는 Pyodide와 웹 워커에서 실행됩니다. 첫 계산에는 런타임 다운로드 시간이 필요합니다.

```powershell
npm ci
npm test
npm run build
python scripts/preview.py
```

## 공개 데이터

- 시장 홈은 한국은행 ECOS의 통계표·항목·단위·관측일과 출처를 표시합니다. [ECOS 홈페이지 하단의 통계정보이용지침](https://ecos.bok.or.kr/)에 따라 이 서비스는 무료 비상업 연구용으로 운영합니다. 타 기관 작성 자료의 영리 이용에는 해당 작성기관의 승인이 필요합니다. 금리 변화와 스프레드는 터미널이 계산한 값입니다.
- 수익률 곡선은 시장 개요와 같은 ECOS 국고채 지표금리 및 미 재무부 파금리에서 산출합니다. 종목 검색은 미 재무부 경매 원표에서 검증한 미국 고정금리 국채 62종과 합성 검산 5종을 구분합니다. 미국 발행조건의 수집일과 원표 링크는 종목 상세에서 확인할 수 있습니다. [미 재무부 경매 자료](https://fiscaldata.treasury.gov/datasets/treasury-securities-auctions-data/)
- 미국은 미국 재무부 작성 명목 일별 파금리 연간 CSV와 당월 CSV를 사용합니다. 연방정부 작성 공개 통계이며 로고나 제3자 콘텐츠는 포함하지 않습니다. [공식 통계](https://home.treasury.gov/policy-issues/financing-the-government/interest-rate-statistics)
- 기준일과 UTC 수집 시각은 스냅숏에 포함합니다. 거래소 원문과 ECOS는 서로 다른 시장 자료입니다. 인증 경로 및 키, 개인 PC의 장부, 파일 업로드 기능은 공개 배포 구성에 포함되지 않습니다.
- 가격 계산기의 기본 채권과 T06은 합성 예제입니다. 백테스트는 미국 공식 관측 금리 위에 가상 무이표채와 거래비용을 적용한 모형으로, 실제 매매 성과나 당시 공표 빈티지를 재현하지 않습니다.

## 갱신

GitHub Actions의 **Refresh public rates**가 한국시간 화~토 09:23에 미국 재무부 자료를 수집합니다. 시장 홈의 ECOS는 `ECOS_API_KEY`가 설정된 환경에서 `python scripts/refresh_ecos.py`로 수집하고 `python scripts/terminal_data.py`로 화면 자료를 생성합니다. 공개 저장소 관리자가 같은 이름의 GitHub Actions secret을 설정하면 예약 작업에서도 갱신합니다. 키가 없는 실행은 검증된 기존 ECOS 관측을 사용합니다. 시장별 마지막 데이터 갱신 시각은 개별 표시합니다. 예약 실행은 지연될 수 있습니다. 관리자는 Actions에서 **Run workflow**로 즉시 실행할 수 있습니다. 원표 구조·기존 관측일 누락 검사, Python 계산 시험과 웹 빌드를 통과한 변경분만 `main`에 게시합니다. 공개 시장 홈은 접속하거나 ‘최신 원천 조회’를 누를 때마다 Vercel의 Python 함수로 한국은행 ECOS, 미국 재무부, 뉴욕 연은을 병렬 조회합니다. 기존 공개 이력에 신규·정정 관측을 반영하고 같은 관측일의 스프레드와 기간별 bp를 다시 계산합니다. 화면의 원천 조회 완료 시각은 한국시간이며 표의 관측일은 지표별 원자료 날짜입니다. 실패한 원천은 저장본 사용으로 표시합니다. 고정 링크는 명시된 공개 저장본을 재현합니다. Vercel 운영 프로젝트의 Sensitive 환경변수 `ECOS_API_KEY`를 변경한 경우 재배포해야 적용됩니다. 수집 또는 공개 저장소 연결 실패 시 기존 배포 데이터와 그 기준일을 표시할 수 있습니다. 가격 및 전략 계산은 화면이 선택한 동일한 스냅숏을 사용합니다.

최신 조회의 연준 목표 범위 카드는 연준 통화정책 RSS에서 최신 FOMC 성명을 읽어 발표된 목표 범위와 변동폭을 표시하고 시행지침의 효력일을 별도로 표시합니다. 한국은행 기준금리 카드는 공식 기준금리 변경 이력에서 현재 수준과 직전 변경 대비 변동폭을 읽습니다. 정책 원문 확인에 실패하면 카드에 오류를 표시합니다. 일별 표와 고정 조회에서 연준 목표 범위는 뉴욕 연은 EFFR 관측일 기준입니다. SOFR 카드의 다음 정기 공시는 뉴욕 오전 8시경을 한국시간으로 변환합니다. 주말과 미국 채권시장 휴일을 건너뛰고 서머타임을 반영합니다. 미국 10년물 카드의 수치는 미 재무부 일별 파 수익률입니다. ‘10년물 장중 수익률 보기’에서 TradingView의 미국 10년물 현물 수익률 페이지를 엽니다. 공급자가 TVC:US10Y의 외부 위젯 표시를 제한하므로 장중 숫자는 원문에서 조회합니다. CSV·bp 비교·과거 조회에는 공식 일별 관측을 사용합니다.

시장 홈의 미국 국채 시계열은 2023년 12월부터 미 재무부 연도별 CSV와 당해 연도 일별 관측을 합칩니다. 완료 연도 원표를 다시 수집하려면 프로젝트 루트에서 `python scripts/treasury_history.py`, `python scripts/terminal_data.py`를 순서대로 실행합니다. 연도별 원문 주소와 SHA-256은 `scripts/treasury_reference.json`에 기록합니다.

시장 홈은 만기별 실제 관측일을 기준으로 전일과 전주 변동을 bp로 표시합니다. 전일은 직전 시장 영업일, 전주는 7달력일 전이 기준이며 결측 시 최대 5영업일까지 소급합니다. 비교일을 직접 고르는 기간 비교와는 별도로 표시합니다. 시장 홈의 국내 관측일은 ECOS에 실제로 수록된 각 계열의 마지막 날짜입니다.

Windows에서 수동으로 갱신하려면 `python -m pip install httpx beautifulsoup4 holidays python-dateutil` 후 `python scripts/refresh.py`, `npm ci`, `npm test`, `npm run build`를 순서대로 실행합니다. 검증한 공개 데이터 파일을 이 저장소의 main에 푸시합니다. 사이트 코드 변경 시에는 이 공개 프로젝트 폴더에서 `npx vercel deploy --prod --yes --project fixed-income-terminal-public --scope ssungjupark`를 실행합니다. 금리 데이터만 변경된 경우 별도 Vercel 재배포는 필요하지 않습니다.

## 금융 검산

가격은 종목의 평가 프로필과 결제일 기준이며 세전, 액면 100당으로 표시합니다. 미국 할인계수는 반기 가상 파채의 재가격 오차가 1e-8 이내일 때 저장합니다. 연속제로 노드 충격과 YTM 충격에는 각각 별도의 재가격을 사용합니다. Bullet, Barbell, Ladder는 같은 초기 NAV 100에서 시작하며, 월말 신호 다음 영업일에 거래합니다. 실제 Python 엔진에서 실행한 테스트는 가상채 clean 가격 96.2829015972, YTM 역산 6%, T06 보유수익과 손익분기, 실측 곡선의 충격 재가격과 백테스트를 검증합니다.

공개 사이트 인수 시험은 데스크톱 1440×900과 모바일 390×844 뷰포트에서 수행했습니다. 2026-12-04 미국 곡선의 2년 가상 무이표채 +25bp 재가격은 90.960358 → 90.506691, 기본 세 전략의 232거래일 비용 후 수익률은 −1.42360%, −0.47750%, −0.40282%입니다. 별도 로컬 원본 엔진이 있는 환경에서는 `node tests/runtime.mjs | python tests/reference.py 경로/로컬엔진루트`로 양쪽 수치를 대사합니다.

런타임 출처와 라이선스는 [THIRD_PARTY.md](THIRD_PARTY.md)에 정리했습니다.
