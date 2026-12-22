# P대로

P대로는 가고 싶은 곳을 먼저 고르고 여행하며 일정을 바꾸는 사람을 위한 SSAFY 관통 프로젝트입니다. 찜한 장소를 일정에 넣고, 실제 방문과 지출을 기록하고, 공개할 일정만 골라 다른 여행자와 공유할 수 있습니다.

## 역할과 구현 범위

| 담당 | 계획 | 구현 및 확인 범위 |
| --- | --- | --- |
| A | 계정, 여행 계획, 교통편 비교, AI 일정 제안 | 회원·여행·일정 관리, 수동 항공편, 교통 후보 선택과 저장, AI 일정 제안·승인·취소·이력과 승인 후 영향 구간 재선택 검증 |
| B | 탐색·추천, 해외 지도, 여행 기록, 커뮤니티, 공통 UI | 국내외 관광지, 찜·추천, 지도·경로, 방문·지출·준비물, 글·댓글·좋아요·팔로우, 코스 복제, 챌린지 참여와 취소 |
| 공동 | 통합 검증 | 새 DB 설치, 회귀 테스트, API 계약 확인 |

챌린지 달성 판정은 보류했습니다. 실행 기준은 로컬 개발 환경이며 배포 URL은 아직 없습니다.

## 로컬 실행

Python 3.11과 Node.js 24를 사용합니다. 아래 명령은 Windows PowerShell에서 실행합니다.

터미널 1에서 프로젝트 루트를 기준으로 시작합니다. **새 DB를 설치할 때** 아래 순서로 실행합니다. 기존 DB는 먼저 백업하고 `migrate` 후 누락된 데이터만 추가하세요. 같은 키의 행을 다시 불러오면 직접 수정한 값이 바뀔 수 있습니다.

```powershell
cd backend
python --version
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py loaddata fixtures/regions.json fixtures/kr_destinations.json fixtures/overseas_cities.json fixtures/overseas_destinations.json fixtures/catalog_enrichment.json fixtures/destination_content.json
.\.venv\Scripts\python.exe manage.py check_destination_data --minimum 500
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

`python --version`이 3.11인지 확인하고, 다르면 설치된 Python 3.11 실행 파일의 절대 경로로 가상환경을 생성합니다. 국가·통화 및 기본 관광지 fixture에 전국 보강 fixture를 이어서 불러옵니다. 최종적으로 국내 161개 도시·군과 해외 8개 도시의 장소 7,515곳(음식점·먹거리 1,929곳)을 제공합니다. 음식점을 제외한 필수 정보 검증 관광지도 500건 기준을 충족합니다. 가입 후 여행 만들기에서 방문 도시를 선택할 수 있습니다.

TravelProfile 생성 전에는 KRW 행이 있어야 합니다. 기존 회원 프로필을 생성하는 데이터 migration을 추가할 때는 전체 `migrate` 후 fixture 로드보다 먼저 데이터가 필요하므로, A·B가 seed와 backfill 의존성을 별도로 맞춥니다. [B 모델·마이그레이션 계약](docs/progress-b.md)을 확인합니다.

터미널 2에서 프로젝트 루트를 기준으로 프론트엔드를 시작합니다.

```powershell
cd frontend
npm.cmd ci
npm.cmd run dev
```

브라우저에서 `http://127.0.0.1:5173/`을 열면 Vite가 `/api` 요청을 Django로 전달합니다. 백엔드 설정이 필요하면 `backend/.env.example`을 `backend/.env`로 복사해 사용합니다. 키 없는 초기 실행이 가능합니다. `DJANGO_DEBUG=0`인 환경에서는 `DJANGO_SECRET_KEY`와 서비스 호스트를 설정합니다.

첫 실행에는 추가 TourAPI 수집과 데모 회원 등록이 필요하지 않습니다. 아래 선택 절차는 별도 환경에서만 사용하세요.

## 로컬 검증

백엔드 디렉터리에서 실행합니다.

```powershell
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.\.venv\Scripts\python.exe manage.py migrate --check
.\.venv\Scripts\python.exe verify_install.py
.\.venv\Scripts\python.exe manage.py test
```

`verify_install.py`는 임시 SQLite에서 전체 마이그레이션을 실행하고 기본 데이터와 데모 커뮤니티를 두 번 적재합니다. 국내 원본 fixture의 SHA-256, 지역·관광지 ID, 외래 키, 글·댓글 작성자와 최소 수량을 검사하고 임시 DB를 정리합니다. 개발 DB를 수정하지 않습니다.

SQLite 동시 요청 테스트는 두 연결이 같은 임시 파일 DB를 사용할 때 실행합니다. 백엔드 디렉터리에서 아래 명령으로 재현할 수 있습니다.

```powershell
@'
import os
from pathlib import Path
from tempfile import TemporaryDirectory

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
os.environ["PYTHON_DOTENV_DISABLED"] = "1"

import django
from django.conf import settings
from django.core.management import call_command

with TemporaryDirectory(prefix="pdaero-races-") as folder:
    settings.DATABASES["default"]["TEST"] = {"NAME": str(Path(folder) / "test.sqlite3")}
    django.setup()
    call_command("test", "tests.test_sqlite_concurrency", interactive=False)
'@ | .\.venv\Scripts\python.exe -
```

프론트엔드 디렉터리에서 `node --test tests/catalogRoute.test.js tests/communityRoute.test.js`와 `npm.cmd run build`를 실행합니다.

## 추천 방식과 생성형 AI 활용

추천은 [서버의 유형별 점수 계산](backend/destinations/search.py)을 사용합니다. 선택 지역·검색 조건에 맞는 유효한 장소 중 내가 방문했거나 찜한 곳을 제외합니다. 각 후보의 유형이 내 선호에 포함되면 3점, 같은 유형의 찜 한 곳당 1점, 서로 다른 방문지 한 곳당 1점(방문 점수 최대 3점)을 더합니다. 점수가 같으면 이름, ID 순입니다.

문화시설을 선호하고 박물관 한 곳을 찜한 뒤 다른 전시관을 두 번 방문했다면 새 문화시설의 점수는 5점입니다. 한 장소를 여러 번 방문해도 한 곳으로 셉니다. 기록이 없으면 조건에 맞는 목록과 일반 안내가 표시됩니다. 개인 메모는 점수 계산에서 제외합니다.

개발 과정에서 Codex를 사용해 화면과 API를 연결하고 실패 사례를 재현할 테스트를 작성했습니다. 서비스는 여행 AI 대화, 일정 제안, 선택형 준비물 추천에 GMS를 사용합니다. 일정 제안은 30분 동안 유효하며 사용자가 승인하면 여행 계획에 반영됩니다. 기본 준비물 추천과 관광지 점수 계산은 로컬에서 동작합니다.

## 핵심 데이터 관계

```mermaid
erDiagram
    Currency ||--o{ Country : default_currency
    Country ||--o{ City : contains
    City o|--o{ Destination : contains
    User ||--o| TravelProfile : configures
    Currency ||--o{ TravelProfile : base_currency
    Country o|--o{ TravelProfile : departure_country
    User ||--o{ Favorite : saves
    Destination ||--o{ Favorite : saved_as
    User ||--o{ Trip : owns
    Trip ||--o{ TripCity : visits
    City ||--o{ TripCity : selected_for
    Trip ||--o{ Itinerary : plans
    Destination o|--o{ Itinerary : links
    Trip ||--o{ VisitRecord : records
    Trip ||--o{ Expense : spends
    User ||--o{ Post : writes
    Post ||--o{ Comment : receives
    Post ||--o| SharedCourse : publishes
    Trip o|--o{ SharedCourse : source_trip
    SharedCourse ||--o{ SharedCourseItem : includes
    SharedCourse o|--o{ CourseCopy : copied_from
    Trip ||--o| CourseCopy : imported_as
```

## 통합 중 발견한 문제와 해결

- 회원과 지역 마스터가 서로를 참조해 초기 설치 순서가 중요했습니다. 두 앱의 최초 테이블을 먼저 만들고 `accounts.0002`에서 프로필을, `destinations.0002`에서 찜을 추가합니다. 새 DB 검증으로 의존성을 확인합니다.
- 공개 당시에는 유효했던 관광지가 만료돼도 이름이 남았습니다. 상세 조회와 새 복제 시 현재 제공 상태를 다시 검사합니다. 이용할 수 없는 장소의 이름과 링크를 숨기며, 기존 복제본은 유지합니다.
- 상세를 보고 돌아오면 검색 조건이 사라졌습니다. 검색 조건과 페이지를 URL에 저장하고 로그인 후 복귀할 때 허용한 내부 경로만 사용합니다.

## 개발 문서

- [API 및 DTO 계약](docs/api-contract.md)
- [외부 API 검증 기록과 재검증 기준](docs/validation.md)
- [개발 진행 기록](docs/progress.md)
- [팀 작업 안내](AGENTS.md)

## Git 협업

`master`를 팀 통합 브랜치로 사용합니다. `master`에서 작업 브랜치를 만들고, 변경 사항은 작업 브랜치로 push한 뒤 `master` 대상 MR에서 리뷰받습니다. 커밋 예시는 `chore(config): 프로젝트 초기 설정`입니다.

## 디자인 화면과 관광지 수집

디자인 기준 및 화면별 연동 상태는 [프론트엔드 디자인 기록](docs/frontend-design.md)을 참고합니다. 내 여행에서 여행과 방문 도시를 관리하고, 일정 상세에서 일반 일정, 관광지, 수동 국제선을 추가할 수 있습니다. `/profile`은 `/mypage`와 같은 화면입니다. 여행별 방문 기록과 지출은 각 여행 상세 메뉴에서 관리합니다.

여행을 만들려면 활성 방문 도시가 한 곳 이상 필요합니다. 관광지를 일정에 연결하려면 해당 관광지와 방문 도시의 기준 데이터가 필요합니다.

본문 Pretendard는 로컬 파일, 제목 세방고딕은 고정 버전 CDN 웹폰트입니다. 세방고딕 로딩에는 인터넷 연결이 필요합니다. 그라데이션 배경을 사용하지 않습니다.

### 국내 관광지 697곳 불러오기 (NF1303)

공공데이터포털의 [전국관광지정보표준데이터](https://www.data.go.kr/data/15021141/standard.do) 251곳과 [전국박물관미술관정보표준데이터](https://www.data.go.kr/data/15017323/standard.do) 446곳을 포함합니다. 별도 API 키 없이 빈 DB에서 재현할 수 있습니다. 가상환경을 활성화한 뒤 `backend`에서 실행합니다.

```powershell
python manage.py migrate
python manage.py loaddata fixtures/regions.json fixtures/kr_destinations.json
python manage.py check_destination_data --minimum 500
```

지역 마스터가 이미 있으면 `fixtures/regions.json`을 생략하세요. 관광지 파일에는 국내 도시 18개도 포함됩니다. 기존 DB에서 같은 자연키의 도시·장소를 직접 편집했다면 재적재 시 해당 설정이 초기화될 수 있습니다. `/destinations`에서 검색한 뒤 로그인하면 찜과 맞춤 추천을 이용할 수 있습니다.

데이터 갱신 시 위 두 페이지에서 JSON 파일을 각각 받아 `python manage.py build_standard_fixture sites.json museums.json`을 실행합니다. 원본은 저장소 밖에 두고, 생성된 `fixtures/kr_destinations.json`과 `fixtures/kr_destinations.manifest.json`을 함께 검토하세요. 빌드 명령은 DB를 수정하지 않습니다. 기존 DB에 다시 적재해도 과거 파일에만 있던 행은 자동 삭제되지 않습니다.

### 선택 사항 · TourAPI 추가 수집

TourAPI를 별도로 사용할 때만 `backend/.env`의 `DATA_GO_KR_KEY`에 사용 가능한 키를 로컬로 설정한 뒤 backend 폴더에서 실행합니다. 키는 Git/채팅에 올리지 않습니다.

```powershell
.\.venv\Scripts\python.exe manage.py collect_tourapi --minimum 500 --limit 600
.\.venv\Scripts\python.exe manage.py load_tourapi_fixture fixtures/tourapi_destinations.json
.\.venv\Scripts\python.exe manage.py check_destination_data --minimum 500
```

실수집 fixture와 manifest는 생성 후 출처·제외 필드·수량을 확인합니다. 기본 지역 fixture의 18개 행이나 합성 테스트 데이터는 관광지 500개 기준에 포함하지 않습니다.

## 커뮤니티와 해외 API 로컬 확인

가상환경을 활성화한 뒤 `backend`에서 실행합니다.

```powershell
python manage.py migrate
python manage.py test community tests.test_overseas
```

커뮤니티는 `/community`에서 확인합니다. **비어 있는 데모 DB에서만** 마이그레이션 후 `python manage.py loaddata fixtures/community.json`을 실행하세요. 로그인할 수 없는 합성 사용자 2명과 글 3건, 댓글 3건을 생성합니다. 고정 ID를 사용하므로 기존 DB에서는 같은 ID의 데이터를 덮어쓸 수 있습니다.

해외 어댑터의 실제 호출에는 백엔드 환경 변수 `GOOGLE_MAPS_SERVER_KEY`가 필요합니다. 합성 테스트는 키 없이 실행할 수 있습니다. [지원 범위](docs/api-contract.md)와 [검증 현황](docs/validation.md)을 참고하세요.

## 여행 기록·지출 및 해외 도시

기존 환경은 `backend`에서 `python manage.py migrate`를 실행합니다. 해외 도시가 아직 없는 DB에서는 국가와 통화가 있는지 확인한 뒤 `python manage.py loaddata fixtures/overseas_cities.json`을 실행하세요. 빈 DB에서는 `fixtures/regions.json`을 먼저 불러옵니다. 이미 같은 도시 키로 관리 중인 데이터는 fixture를 재적재하면 덮어쓸 수 있습니다.

- 여행 상세의 **방문 기록**에서 일정과 별개로 실제 방문 장소와 현지 시각을 기록합니다.
- **예산·지출**에서 원본 통화와 금액을 입력합니다. 다른 통화는 직접 환율을 입력하거나 미환산으로 저장합니다. 지출일 기준 참고 환율은 별도로 조회하며 자동 저장하지 않습니다.
- 해외 도시가 등록되면 `python manage.py loaddata fixtures/overseas_destinations.json`으로 해외 관광지 17곳을 추가합니다. 국내 697곳과 별도로 관리하며 각 상세 페이지에서 Wikidata 원본을 확인할 수 있습니다.
- 여행 상세에서 같은 날 연속으로 등록한 해외 관광지 두 곳의 길찾기 링크를 열 수 있습니다. 앱 내 지도는 `frontend/.env`의 브라우저 전용 `VITE_GOOGLE_MAPS_BROWSER_KEY`, 운영용 지도 ID는 `VITE_GOOGLE_MAP_ID`로 설정하세요. 선택 구간을 앱에 그릴 때는 `backend/.env`의 `GOOGLE_MAPS_SERVER_KEY`도 필요합니다. 서버 키를 프론트엔드에 넣지 마세요. 설정 후 해당 서버를 다시 시작합니다.
- 방문 기록에서 **관광지 찾기**로 장소를 연결하면 맞춤 추천에 반영됩니다. 지출 기간을 지정하면 내역과 합계, 분류별 차트가 함께 변경됩니다. 항공비는 전체 인원 기준으로 입력하며 여행 전체 예상 비용에 포함됩니다.

## 공유 코스와 준비물

- 백엔드에서 `python manage.py migrate`를 실행합니다. 두 앱의 신규 마이그레이션은 기존 trips 0004 이후에 실행됩니다. records 0001도 함께 받아야 합니다.
- 여행 상세의 **공유하기**에서 방문·활동을 고르고 새 제목과 소개를 작성합니다. 공개 미리보기에서 내용과 공개 범위를 확인하세요. 커뮤니티의 **공유 코스**에서 도시나 코스명으로 검색하고 **내 여행에 저장**을 선택하면 별도의 초안이 생깁니다. 게시글 수정에서 나만 보기로 변경하면 새 복제를 막을 수 있습니다.
- 공유 후 연결한 관광지나 도시가 제공되지 않으면 새 복제는 중단되고 코스 상세에 이유가 표시됩니다. 이미 저장한 여행은 유지됩니다.
- 여행 상세의 **준비물**에서 직접 입력하거나 추천을 편집해 필요한 항목만 추가합니다. 기본 추천은 외부 호출 없이 동작합니다. AI 추천을 별도로 선택하면 서버의 `GMS_BASE_URL`, `GMS_MODEL`, `GMS_API_KEY`를 사용해 AI 대화와 같은 GMS Responses API를 호출합니다.
- 해외 일정의 지도 표시와 경로 조회는 각각 버튼을 눌러 실행합니다. 국내 일정 상세는 연결된 관광지를 선택하면 위치 지도를 자동으로 표시합니다. 무료 사용량은 앱에서 확인할 수 없습니다. 외부 키를 사용하지 않으려면 해당 키를 비워 두고 서버를 재시작하세요. 장소 목록 및 외부 길찾기 링크는 그대로 사용할 수 있습니다.

## 공개 프로필과 여행 챌린지

백엔드에서 `python manage.py migrate`를 실행하세요. `community.0003_social_challenges`는 코스 공유 마이그레이션인 `community.0002_courses_checklist` 다음에 적용됩니다.

- 게시글 또는 댓글의 작성자 이름을 누르면 해당 회원의 공개 글과 코스를 볼 수 있습니다. 로그인하면 팔로우와 해제, 팔로워·팔로잉 목록, 공개 게시글 좋아요를 사용할 수 있습니다.
- 커뮤니티의 **팔로잉 소식**에서 팔로우한 회원의 공개 글을 모아 봅니다. **여행 챌린지**에서 회원이 챌린지를 만들고 진행 중인 챌린지에 참여할 수 있습니다. 마이페이지의 **내 챌린지**에서 참여 내역을 확인하고 취소할 수 있습니다.
- 등록한 시간대에서 시작일부터 종료일까지 참여할 수 있습니다. 참여자가 있으면 작성자는 제목과 소개만 수정할 수 있습니다. 목표는 안내용이며 진행률과 달성 여부는 계산하지 않습니다.


## 전국 관광지·음식점 및 공개 요금 보강

2026-12-21 수집 기준으로 국내 161개 도시·군과 기존 해외 8개 도시에 총 7,515곳(관광지 2,284, 문화시설 1,744, 레포츠 1,558, 음식점·먹거리 1,929)을 제공합니다. 전국 목록을 확인한 뒤 도시·유형별 최대 12곳을 골라 보강한 대표 데이터이며, 모든 업소를 망라한 목록은 아닙니다. 기존 장소 ID와 찜·일정 연결은 유지합니다.

TourAPI의 최신 법정동 코드와 기본 사실 정보를 사용하며, 해외 장소는 Wikidata CC0와 검토한 업체·관광청 공식 안내의 이름·위치·메뉴·가격 사실만 사용합니다. 사진·소개문·원문 응답은 보강 fixture에 넣지 않습니다. 수집 증빙과 수량은 `backend/fixtures/catalog_enrichment.manifest.json`에 있습니다.

관광지 목록의 **유형 → 음식점**으로 식당과 먹거리를 찾습니다. 목록·상세에서 공개 요금, 메뉴, 조회일 및 출처를 확인할 수 있습니다. 공개 요금은 302곳(음식점 2곳)에서만 확인됐습니다. 나머지는 **가격 미확인**이며 무료 또는 평균 식비로 추정하지 않습니다. 서로 다른 메뉴·인원·통화·조건의 요금 문구를 여행 예산에 자동 합산하지 않습니다. 해외 공식 음식점 4곳은 좌표를 추정하지 않았으므로 앱 내 지도에 표시되지 않을 수 있습니다.

**새 DB**는 위 로컬 실행의 기본 fixture 4종과 `fixtures/catalog_enrichment.json`을 순서대로 불러옵니다. 보강 fixture의 새 DB 재현과 두 번 적재 검증은 backend에서 실행합니다.

```powershell
.\.venv\Scripts\python.exe verify_catalog_install.py
```

**기존 DB**는 백업한 뒤 backend에서 실행합니다. 후보 파일의 공급원 ID와 같은 도시의 정규화한 이름·주소·좌표를 확인해 중복을 재사용하며, 기존 이름·분류·ID·도시 설정을 덮어쓰지 않습니다.

```powershell
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py import_catalog_enrichment fixtures/catalog_candidates.json
```

최신 수집은 `backend/.env`의 `DATA_GO_KR_KEY`가 필요하며 API 호출 한도를 사용합니다. 먼저 별도 후보 파일에 수집하고 수량·누락·중복과 출처를 검토한 뒤 반영하세요.

```powershell
.\.venv\Scripts\python.exe manage.py collect_catalog_enrichment --output fixtures/catalog_candidates_new.json --per-city-category 12 --details-limit 750
.\.venv\Scripts\python.exe manage.py import_catalog_enrichment fixtures/catalog_candidates_new.json
```

AI 일정은 필수 장소를 유지한 뒤 도시·유형을 순환해 최대 18곳의 후보를 고릅니다. 선호 유형은 먼저 고려하되 오래된 문화시설 ID만으로 후보를 채우지 않습니다. 장소명·주소·메뉴·요금의 AI 전송 정책은 그대로 유지합니다.


## 관광지 사진·소개문 (2026-12-21)

국내 관광지·문화시설·레포츠에 대표 사진과 소개문을 추가했습니다. 목록에서는 대표 사진과 소개문 3줄, 상세에서는 큰 사진과 전체 소개문을 표시합니다. 사진 제공자·공공누리 유형·원본 링크와 소개문 출처·조회일을 함께 안내합니다. 사진이 없거나 로딩에 실패하면 기본 아이콘을, 소개문이 없으면 준비 중 안내를 표시합니다.

먼저 국내 6개 도시 30곳에서 소개문 30곳·사진 26곳을 검증한 뒤 전국으로 확대했습니다. 현재 161개 도시의 사진 4,753곳(Type1 2,037, Type3 2,716)과 소개문 997곳을 확보했습니다. TourAPI 공통정보 조회가 HTTP 429 및 `LIMITED_NUMBER_OF_SERVICE_REQUESTS_EXCEEDS_ERROR`를 반환해 추가 소개문 수집은 중단한 상태입니다. 연결된 나머지 소개문 4,173곳은 한도 복구 후 이어받을 수 있으며, 원본 ID를 안전하게 연결하지 못한 장소에는 임의의 사진·소개문을 붙이지 않습니다. 음식점과 해외 사진은 이번 수집 범위에 포함하지 않았습니다.

기존 장소는 그대로 두고 별도 DestinationContent 모델(destinations.0004)에 허용된 콘텐츠 필드만 저장합니다. Type3 사진은 원본 비율 전체를 표시하고 자르기·필터·문구 덧씌우기를 적용하지 않습니다. 사진 파일·원문 응답·키는 저장하지 않으며, 사진·소개문을 AI에 전송하지 않습니다. 보강 자료는 `fixtures/destination_content.json`, 출처·이용조건·수량·호출 한도 상태는 같은 이름의 manifest에서 확인합니다.

기존 환경은 backend에서 마이그레이션 후 콘텐츠 fixture만 불러옵니다. 관광지 ID와 찜·일정 연결은 유지합니다.

```powershell
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py loaddata fixtures/destination_content.json
```

호출 한도가 복구된 뒤 추가 소개문은 아래 명령으로 이어받습니다. 완료한 소개문은 건너뛰며, 한도 오류 시 진행 상태와 fixture를 저장하고 중단합니다. `--national`은 전체 사진 참조를 재조회할 때만, `--refresh`는 기존 소개문도 다시 확인할 때만 사용하세요.

```powershell
.\.venv\Scripts\python.exe manage.py sync_destination_content --limit 500 --workers 2 --export fixtures/destination_content.json
```

새 DB에서는 기본·전국 보강 fixture 다음에 콘텐츠 fixture를 불러옵니다. `verify_catalog_install.py`는 이 순서로 새 임시 SQLite에 두 번 적재하고 장소·도시·콘텐츠 수량과 외래 키를 검증하며 개발 DB는 수정하지 않습니다.


### 국내 교통편 주소 검색

로그인 후 `/transport`의 **주소로 길찾기**에서 출발지 주소와 도착지 주소를 검색하고 각각 결과를 선택한다. 도로명·지번 주소 또는 장소명을 사용할 수 있으며 입력을 바꾸면 결과를 다시 선택해야 한다. 이후 택시·도보·대중교통을 선택해 **교통편 조회**를 누른다. 주소 검색에는 기존 백엔드 `KAKAO_REST_API_KEY`를 사용하며 추가 브라우저 키는 필요하지 않다. 교통수단별 조회 가능 여부는 기존 공급원 설정과 지원 범위에 따른다. 시간표 탭에서도 주소·장소명을 검색하고 결과를 선택하면 주변의 공식 TAGO 역·터미널·공항과 코드가 자동으로 연결된다. 후보 버튼으로 이용할 곳을 바꿀 수 있다. 주소나 교통수단을 바꾸면 코드를 다시 연결한다. 시간표는 선택한 역·터미널·공항 사이의 운행편이며 주소에서 해당 지점까지의 이동은 포함하지 않는다.

국내 교통 검색은 도착 마감이나 유가 입력 없이 조회한다. 택시는 카카오 길찾기가 제공하는 1대 기준 예상 운임을 표시하며, 연료비·오피넷 조회는 사용하지 않는다. 실제 요금은 교통 상황·할증·통행료 등에 따라 달라질 수 있다.


## 국내 도시 이름 표기

국내 도시 선택과 관광지의 지역명은 전체 행정구역으로 표시합니다. 예: 서울특별시, 대전광역시, 경기도 수원시, 경기도 안산시, 강원특별자치도 고성군. 도시 ID·city_key와 장소·여행·찜 연결은 유지합니다. 기존 설치에서 짧은 도시 이름이 남아 있다면 `cd backend` 후 `python manage.py normalize_city_names`로 미리 보고 `python manage.py normalize_city_names --apply`로 이름만 갱신합니다. 새 fixture 적재와 수집·가져오기에서도 같은 기준을 사용합니다. 해외 도시는 기존 이름을 유지하며 확인되지 않은 행정구역을 추정하지 않습니다.


## 국내 일정의 관광지 위치 지도

국내 여행의 일정 상세에서 관광지가 연결된 일정을 선택하면 해당 장소의 실제 Google 지도를 표시합니다. 지도를 끌어 이동하거나 확대하고 전체 화면으로 볼 수 있습니다. 다른 관광지를 선택하면 중심과 마커가 이동하며, 지도 아래에는 크게 보기 링크와 장소 정보 출처가 표시됩니다.

기존 `frontend/.env`의 브라우저 전용 `VITE_GOOGLE_MAPS_BROWSER_KEY`와 Google Maps JavaScript API 설정을 재사용합니다. 운영 환경에서는 `VITE_GOOGLE_MAP_ID`도 설정합니다. 허용 HTTP referrer에 실행 중인 프런트 주소가 포함돼야 합니다. 서버 키를 복사하거나 브라우저 키의 도메인 제한을 해제하지 마세요.

지도는 기존 관광지 상세 API의 공개 좌표로 표시하며 DB나 API 계약을 바꾸지 않습니다. 관광지 연결이 없는 직접 입력·AI 제안 장소는 저장된 장소명과 방문 도시로 DB를 먼저 확인하고, 없으면 Google Places 이름 검색을 실시간으로 실행합니다. 검색 결과가 있으면 첫 번째 후보를 지도에 바로 표시합니다. 후보가 여러 개이거나 지역이 불확실하면 장소·주소를 확인하라는 알림을 함께 표시하고, 여러 후보는 펼침 목록에서 다른 장소로 변경할 수 있습니다. 좌표가 없는 장소는 안내를 표시합니다. 지도 연결 실패 시에는 좌표 기반 외부 지도 링크를 사용할 수 있습니다. 위치 표시는 실제 이동 경로나 소요시간 검증을 의미하지 않습니다.

이름 검색에는 기존 백엔드 `GOOGLE_MAPS_SERVER_KEY`와 Places API (New)를 사용합니다. 검색 결과·좌표·이름·주소는 DB나 브라우저 저장소에 보관하지 않고 현재 화면의 지도에만 사용합니다. 지도 아래의 Google Maps 출처 및 제공된 제3자 출처를 함께 표시합니다. 지도에서 위치를 확인해도 영업·운영 여부나 여행 일정의 관광지 연결이 자동으로 확정되지는 않습니다.


## 가입과 로그인 화면 이동

회원가입을 완료하면 자동으로 로그인되고 완료 모달 없이 홈으로 이동합니다. 비로그인 상태에서는 찜한 여행지 메뉴가 보이지 않습니다. 내 여행·마이페이지와 하위 화면, 찜 목록·여행 취향 분석에 접근하면 로그인 화면으로 이동하고, 로그인 후 원래 화면으로 돌아옵니다. 세션을 확인하는 동안에는 보호 화면을 먼저 열지 않습니다.

## 국내 대중교통 공급원과 장소 확인

대중교통은 기존 `KAKAO_REST_API_KEY`가 있으면 카카오맵을 기본으로 사용합니다. `DOMESTIC_TRANSIT_PROVIDER=KAKAO_TRANSIT` 또는 `ODSAY`로 명시할 수 있습니다. 카카오 키 없이 ODsay 키만 있는 기존 환경은 ODsay를 유지합니다. 키 값은 백엔드에만 둡니다. [카카오맵 공식 REST 문서](https://developers.kakao.com/docs/ko/kakaomap/rest-api)의 대중교통 경로 조회를 연결했습니다. 소요시간(초)·거리(m)·환승·1인 기준 참고 운임을 표시하며, 운임 누락은 0원이 아닌 미확인입니다. 출발 시각을 입력해도 해당 날짜의 실제 시간표를 보장하지 않는 예상 경로입니다.

2026-12-22 현재 ODsay 실호출은 `ApiKeyAuthFailed`로 인증 거절됐습니다. 현재 키를 중복 인코딩하는 문제는 재현되지 않았습니다. ODsay를 사용하려면 [공식 가이드](https://lab.odsay.com/guide/guide)에 따라 서버 플랫폼용 키, 등록한 서버 외부 IP, 애플리케이션·서비스 활성 상태를 확인한 뒤 다시 조회해야 합니다. 계정 설정 중 어느 항목이 원인인지는 API 응답만으로 확정하지 않았습니다.

AI 초안의 국내 미확인 장소와 저장된 국내 방문·활동 일정에는 카카오맵 장소 확인 링크가 표시됩니다. 저장된 원래 장소명과 방문 지역명으로 검색합니다. 지도 미리보기에서 받은 Google 정보는 카카오 API 입력에 사용하지 않습니다. 관광지 연결이 없어 확인된 좌표가 없는 일정은 교통편 비교에서 주소를 검색·선택해야 하며 도시 중심 좌표로 대신 조회하지 않습니다. 대중교통 응답은 현재 조회 화면에만 표시하고 저장·캐시·AI 전송·추천 계산 권한은 확대하지 않습니다.

## 일정 확정 전 이동시간 검사

AI 초안 승인과 상담 화면의 직접 순서·시간 수정은 저장 전에 시간 겹침과 이동시간을 다시 검사합니다. 선택한 교통편의 출발 시각을 놓치거나 도착 예정 시각이 다음 일정보다 늦으면 반영을 막습니다. 지난 일정·고정 일정·방문 완료·항공 일정은 AI가 옮기거나 삭제하지 못합니다. 이미 지난 시각으로 새 일정을 추가하는 것도 막습니다.

직접 작성 화면의 **일정 검증**에서도 같은 구간별 결과를 확인할 수 있습니다. 이동시간 부족, 교통편 조회 실패, 시각·위치·교통편 미확인을 구분합니다. 확인되지 않은 구간은 경고와 함께 일정을 반영할 수 있으므로 교통편에서 확인해야 합니다. 역·터미널 시간표에는 관광지에서 역까지의 접근시간이 포함되지 않아 전체 이동 가능으로 확정하지 않습니다.

현재 프로젝트 정책에서 Kakao·TMAP·ODsay·Google 경로의 시간 비교 계산이 허용되지 않은 경우에는 자동 계산을 하지 않고 미확인으로 표시합니다. 저장이 허용된 TAGO 시간표와 계산 허용 필드만 검사에 사용하며, 만료·변경된 선택은 다시 선택하도록 안내합니다. 제한된 응답이나 검증 결과를 AI 초안·계획 스냅샷에 보관하거나 LLM으로 보내지 않습니다.

## 직접 일정의 관광지 검색과 팔로우 목록 사진

일정 추가·수정 폼의 **관광지 연결 (선택)**에서 이름·주소로 검색하면 선택한 도시의 DB 관광지를 처음 5개 표시합니다. 셀렉트 박스 대신 이름과 주소가 보이는 목록에서 바로 선택하고, **더 보기**로 5개씩 아래에 추가합니다. 선택하면 목록이 접히고 선택한 관광지의 요약과 **변경·연결 해제**가 표시됩니다. 변경 검색 중에도 기존 선택을 유지하고, 일정 도시를 바꾸면 검색 결과와 기존 장소 선택을 해제합니다. 관광지를 연결하지 않고 이름을 직접 작성해 저장할 수도 있습니다.

직접 작성 메뉴의 **관광지**를 누르면 나오는 오른쪽 목록도 10개씩 조회합니다. 전체 결과 수·현재/전체 페이지와 이전·다음 버튼을 표시하고, 도시 변경이나 찾기 실행 시 첫 페이지로 돌아갑니다. 페이지를 이동할 때는 마지막으로 실행한 검색 조건을 유지하며, 조회 실패 시 다시 시도할 수 있습니다. 목록에서 일정에 추가를 누르면 선택한 관광지가 일정 추가 폼에 연결됩니다.

내 프로필과 공개 프로필의 팔로워·팔로잉 목록에는 해당 회원의 프로필 사진이 표시됩니다. 사진이 없거나 불러오기에 실패하면 기본 이미지를 사용합니다. 관계 목록은 기존처럼 로그인 후 조회합니다.

## LLM·여행 통합 검증

합성 여행의 상담→초안→승인, 교통편과 방문 기록 저장, 여행 중 재조정 회귀는 `cd backend` 후 `python manage.py test tests.test_trip_workflow --noinput`으로 실행합니다. 일반 테스트는 실제 외부 API를 호출하지 않습니다. 별도로 실제 GMS 응답과 모바일 크기의 Chrome 화면도 확인했습니다. [실제/합성 검증 범위와 결과](docs/trip-workflow-validation.md).

## 게시판 사진

글쓰기·수정 화면에서 사진을 게시글당 10장까지 첨부합니다(JPEG·PNG·WebP, 한 장에 5 MiB·1,600만 픽셀 이하). **첫 번째 사진이 대표 사진**이며, 순서는 올린 순서입니다. 순서를 바꾸려면 삭제 후 다시 올립니다. 상세 화면은 사진 양옆의 화살표나 좌우 방향키로 넘기며, 슬라이드 효과가 적용되고 아래 점으로 현재 위치를 표시합니다. 목록에서 여행 후기는 대표 사진을, 자유 게시판은 첨부 아이콘을 표시합니다. 댓글에는 사진을 첨부하지 않습니다.

기존 DB는 `python manage.py migrate`를 한 번 실행해야 합니다(`community.0004_post_images`). 사진은 `backend/media/post_images/`에 저장되며 Git에 포함하지 않습니다.

## 글쓰기 카테고리

여행 후기·자유 게시판 목록에서 **글쓰기**를 누르면 그 게시판으로 고정됩니다. 전체 글 등 게시판을 고르지 않은 목록에서는 자유 게시판이 먼저 선택되고 바꿀 수 있습니다. 관광지 연결 항목은 여행 후기에서만 보입니다.
