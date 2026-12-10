# Fixed Income Terminal · Public Edition

[공개 터미널 바로 열기](https://fixed-income-terminal-public.vercel.app) · [가격 계산기](https://fixed-income-terminal-public.vercel.app/analysis.html#price) · [전략 비교](https://fixed-income-terminal-public.vercel.app/analysis.html#backtest)

금융권 취업 포트폴리오용 한·미 국채 분석 터미널. 방문자는 로그인 없이 금리와 과거 변동을 비교하고 가격, YTM, 듀레이션, DV01, 금리 충격, 캐리·롤다운 및 세 가지 가상채권 전략을 계산할 수 있습니다.

## 시장 홈

기본 주소와 `/market`은 로컬 Fixed Income Terminal의 React 시장 화면과 동일한 글로벌 CSS를 사용합니다. 시장·원천 필터, 지표 검색과 선택, 정보가용시각, 기준일, 고정 링크, 월간·분기 시계열, CSV와 테마 전환을 지원합니다. 채권 계산과 전략 분석은 사이드바에서 연결됩니다. 개인 장부와 업로드는 비활성입니다.

시장 홈의 국내 지표는 로컬과 같은 한국은행 ECOS 16계열입니다. 기준금리(722Y001)와 시장금리(817Y002)의 국고채 8개 만기, AA−·BBB− 3년 및 AA− 민평, 콜·CD·CP·KOFR를 사용합니다. 한국 10년−3년, AA−−국고, BBB−−AA− 스프레드는 같은 관측일에서 계산합니다. 미국은 Treasury 일별 파금리와 뉴욕 연은 SOFR·EFFR·목표 범위입니다. `scripts/terminal_data.py`가 원본 시장 엔진의 비교식으로 일별 자료를 계산해 `site/data/terminal.json`을 생성합니다. 2024 검산용 미 국채는 재무부 원본에서 받은 별도 참조 구간을 사용합니다. 화면은 선택한 스냅숏의 생성 시각을 표시하고 과거 공표 빈티지(PIT) 요청을 제한합니다. 캘린더의 날짜 지정 항목은 `terminal/calendar.json`에 보존한 공식 일정 스냅숏입니다.

## 배포와 실행

Vercel Hobby 정적 사이트로 실행합니다. 프로덕션 빌드 명령은 `npm run build`, 결과 폴더는 `dist`입니다. API 키나 데이터베이스 설정은 필요하지 않습니다. Python 계산은 같은 사이트에서 제공하는 Pyodide와 웹 워커에서 실행됩니다. 첫 계산에는 런타임 다운로드 시간이 필요합니다.

```powershell
npm ci
npm test
npm run build
python -m http.server 4173 --bind 127.0.0.1 --directory dist
```

## 공개 데이터

- 시장 홈은 한국은행 ECOS의 통계표·항목·단위·관측일과 출처를 표시합니다. [ECOS 홈페이지 하단의 통계정보이용지침](https://ecos.bok.or.kr/)에 따라 이 서비스는 무료 비상업 연구용으로 운영합니다. 타 기관 작성 자료의 영리 이용에는 해당 작성기관의 승인이 필요합니다. 금리 변화와 스프레드는 터미널이 계산한 값입니다.
- 수익률 곡선 분석 화면의 한국 자료는 공공데이터포털의 **재정경제부 국채수익률 추이 정보**를 사용합니다. 포털에 명시된 이용허락범위는 제한 없음입니다. 연결된 국채전문유통시장 표에서 명목 지표채 3·5·10·20·30년만 수집합니다. [데이터와 이용 조건](https://www.data.go.kr/data/15068004/fileData.do)
- 미국은 미국 재무부 작성 명목 일별 파금리 연간 CSV와 당월 CSV를 사용합니다. 연방정부 작성 공개 통계이며 로고나 제3자 콘텐츠는 포함하지 않습니다. [공식 통계](https://home.treasury.gov/policy-issues/financing-the-government/interest-rate-statistics)
- 기준일과 UTC 수집 시각은 스냅숏에 포함합니다. 거래소 원문과 ECOS는 서로 다른 시장 자료입니다. 인증 경로 및 키, 종목 장부, 업로드 기능은 공개 배포 구성에 포함되지 않습니다.
- 가격 계산기의 기본 채권과 T06은 합성 예제입니다. 백테스트는 미국 공식 관측 금리 위에 가상 무이표채와 거래비용을 적용한 모형으로, 실제 매매 성과나 당시 공표 빈티지를 재현하지 않습니다.

## 갱신

GitHub Actions의 **Refresh public rates**가 한국시간 화~토 09:23에 미국 재무부 자료를 수집합니다. 시장 홈의 ECOS는 `ECOS_API_KEY`가 설정된 환경에서 `python scripts/refresh_ecos.py`로 수집하고 `python scripts/terminal_data.py`로 화면 자료를 생성합니다. 공개 저장소 관리자가 같은 이름의 GitHub Actions secret을 설정하면 예약 작업에서도 갱신합니다. 키가 없는 실행은 검증된 기존 ECOS 관측을 사용합니다. 별도 수익률 곡선 화면의 한국거래소 원표는 국내 Windows에서 갱신합니다. 시장별 마지막 데이터 갱신 시각은 개별 표시합니다. 예약 실행은 지연될 수 있습니다. 관리자는 Actions에서 **Run workflow**로 즉시 실행할 수 있습니다. 원표 구조·기존 관측일 누락 검사, Python 계산 시험과 웹 빌드를 통과한 변경분만 `main`에 게시합니다. 공개 시장 홈은 접속하거나 ‘최신 원천 조회’를 누를 때마다 Vercel의 Python 함수로 한국은행 ECOS, 미국 재무부, 뉴욕 연은을 병렬 조회합니다. 기존 공개 이력에 신규·정정 관측을 반영하고 같은 관측일의 스프레드와 기간별 bp를 다시 계산합니다. 화면의 원천 조회 완료 시각은 한국시간이며 표의 관측일은 지표별 원자료 날짜입니다. 실패한 원천은 저장본 사용으로 표시합니다. 고정 링크는 명시된 공개 저장본을 재현합니다. Vercel 운영 프로젝트의 Sensitive 환경변수 `ECOS_API_KEY`를 변경한 경우 재배포해야 적용됩니다. 수집 또는 공개 저장소 연결 실패 시 기존 배포 데이터와 그 기준일을 표시할 수 있습니다. 가격 및 전략 계산은 화면이 선택한 동일한 스냅숏을 사용합니다.

시장 홈은 만기별 실제 관측일을 기준으로 전일과 전주 변동을 bp로 표시합니다. 전일은 직전 시장 영업일, 전주는 7달력일 전이 기준이며 결측 시 최대 5영업일까지 소급합니다. 비교일을 직접 고르는 기간 비교와는 별도로 표시합니다. 시장 홈의 국내 관측일은 ECOS에 실제로 수록된 각 계열의 마지막 날짜입니다.

Windows에서 수동으로 갱신하려면 `python -m pip install httpx beautifulsoup4 holidays python-dateutil` 후 `python scripts/refresh.py`, `npm ci`, `npm test`, `npm run build`를 순서대로 실행합니다. 검증한 공개 데이터 파일을 이 저장소의 main에 푸시합니다. 사이트 코드 변경 시에는 이 공개 프로젝트 폴더에서 `npx vercel deploy --prod --yes --project fixed-income-terminal-public --scope ssungjupark`를 실행합니다. 금리 데이터만 변경된 경우 별도 Vercel 재배포는 필요하지 않습니다.

## 금융 검산

가격은 30E/360 정규 고정금리채, 세전, 액면 100 기준입니다. 미국 할인계수는 반기 가상 파채의 재가격 오차가 1e-8 이내일 때 저장합니다. 연속제로 노드 충격과 YTM 충격에는 각각 별도의 재가격을 사용합니다. Bullet, Barbell, Ladder는 같은 초기 NAV 100에서 시작하며, 월말 신호 다음 영업일에 거래합니다. 실제 Python 엔진에서 실행한 테스트는 가상채 clean 가격 96.2829015972, YTM 역산 6%, T06 보유수익과 손익분기, 실측 곡선의 충격 재가격과 백테스트를 검증합니다.

공개 사이트 인수 시험은 데스크톱 1440×900과 모바일 390×844 뷰포트에서 수행했습니다. 2026-12-04 미국 곡선의 2년 가상 무이표채 +25bp 재가격은 90.960358 → 90.506691, 기본 세 전략의 232거래일 비용 후 수익률은 −1.42360%, −0.47750%, −0.40282%입니다. 별도 로컬 원본 엔진이 있는 환경에서는 `node tests/runtime.mjs | python tests/reference.py 경로/로컬엔진루트`로 양쪽 수치를 대사합니다.

런타임 출처와 라이선스는 [THIRD_PARTY.md](THIRD_PARTY.md)에 정리했습니다.
