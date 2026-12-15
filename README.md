# P대로

P들을 위한 여행가이드. 관광지 추천, 여행 일정, 교통편 비교, AI 재계획과 여행 코스 공유를 한 곳에서 제공하는 SSAFY 관통 프로젝트입니다.

## 로컬 실행

Python 3.11과 Node.js 24를 사용합니다. 아래 명령은 Windows PowerShell에서 실행합니다.

터미널 1에서 백엔드를 시작합니다.

```powershell
cd backend
python --version
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py loaddata fixtures/regions.json
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

`python --version`이 3.11인지 확인하고, 다르면 설치된 Python 3.11 실행 파일의 절대 경로로 가상환경을 생성합니다. `migrate`는 테이블을 만들고 `loaddata`는 국가 9개·통화 9개(KRW 포함)를 넣습니다. 현재 fixture에는 도시가 없으므로 도시 조회는 빈 목록이 정상입니다.

TravelProfile 생성 전에는 KRW 행이 있어야 합니다. 기존 회원 프로필을 생성하는 데이터 migration을 추가할 때는 전체 `migrate` 후 fixture 로드보다 먼저 데이터가 필요하므로, A·B가 seed와 backfill 의존성을 별도로 맞춥니다. [B 모델·마이그레이션 계약](docs/progress-b.md)을 확인합니다.

터미널 2에서 프로젝트 루트를 기준으로 프론트엔드를 시작합니다.

```powershell
cd frontend
npm.cmd ci
npm.cmd run dev
```

브라우저에서 `http://127.0.0.1:5173/`을 열면 Vite가 `/api` 요청을 Django로 전달합니다. 백엔드 설정이 필요하면 `backend/.env.example`을 `backend/.env`로 복사해 사용합니다. 키 없는 초기 실행이 가능합니다. `DJANGO_DEBUG=0`인 환경에서는 `DJANGO_SECRET_KEY`와 서비스 호스트를 설정합니다.

수집한 TourAPI 관광지 fixture를 적용할 때는 지역 마스터를 불러온 DB에서 아래 명령을 실행합니다. 이 명령은 참조 도시가 없을 때만 생성하고, 기존 도시의 이름·좌표·활성 설정을 유지합니다.

```powershell
.\.venv\Scripts\python.exe manage.py load_tourapi_fixture fixtures/tourapi_destinations.json
```

## 로컬 검증

백엔드 디렉터리에서 실행합니다.

```powershell
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.\.venv\Scripts\python.exe manage.py test
```

프론트엔드 디렉터리에서 `npm.cmd run build`를 실행합니다.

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
- 여행 상세의 **준비물**에서 직접 입력하거나 추천을 편집해 필요한 항목만 추가합니다. 기본 추천은 외부 호출 없이 동작합니다. AI 추천은 별도로 선택해야 하며 서버의 `LLM_BASE_URL`(HTTPS API 기본 경로), `LLM_MODEL`, `LLM_API_KEY`가 설정된 경우에만 chat/completions로 요청합니다. 공급자 계약과 비용을 확인한 뒤 설정하세요.
- 실제 지도 표시와 경로 조회는 각각 버튼을 눌러야 실행됩니다. 무료 사용량은 앱에서 확인할 수 없습니다. 외부 키를 사용하지 않으려면 해당 키를 비워 두고 서버를 재시작하세요. 장소 목록 및 외부 길찾기 링크는 그대로 사용할 수 있습니다.

## 공개 프로필과 여행 챌린지

백엔드에서 `python manage.py migrate`를 실행하세요. `community.0003_social_challenges`는 코스 공유 마이그레이션인 `community.0002_courses_checklist` 다음에 적용됩니다.

- 게시글 또는 댓글의 작성자 이름을 누르면 해당 회원의 공개 글과 코스를 볼 수 있습니다. 로그인하면 팔로우와 해제, 팔로워·팔로잉 목록, 공개 게시글 좋아요를 사용할 수 있습니다.
- 커뮤니티의 **팔로잉 소식**에서 팔로우한 회원의 공개 글을 모아 봅니다. **여행 챌린지**에서 회원이 챌린지를 만들고 진행 중인 챌린지에 참여할 수 있습니다. 마이페이지의 **내 챌린지**에서 참여 내역을 확인하고 취소할 수 있습니다.
- 등록한 시간대에서 시작일부터 종료일까지 참여할 수 있습니다. 참여자가 있으면 작성자는 제목과 소개만 수정할 수 있습니다. 목표는 안내용이며 진행률과 달성 여부는 계산하지 않습니다.
