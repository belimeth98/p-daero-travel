# P대로 — AI 여행 매니저

> 계획대로 안 돼도 괜찮아.

P대로는 계획 짜기가 어렵고, 여행 중에 일정이 자주 바뀌는 사람을 위한 SSAFY 관통 프로젝트입니다. 가고 싶은 곳을 고르면 AI와 상담해 일정 초안을 만들고, 여행 중에는 일정을 다시 조정하며, 다녀온 코스를 다른 여행자와 나눕니다.

**기술 스택:** Python 3.11 · Django 5.2 · Django REST Framework · SQLite · Vue 3 · Vite · SSAFY GMS

![P대로 홈](screenshot/01_홈.png)

---

## A. 팀원 정보 및 업무 분담

2인 1팀이며, 기능 단위로 각자 백엔드와 화면을 함께 맡았습니다.

| 구분 | 팀원 | 주 담당 |
| --- | --- | --- |
| A | 김승희 | 계정·프로필, 여행·일정 CRUD, 국내 교통·지도, 수동 항공편, AI 일정 제안·승인, 일정 검증, 웹페이지 디자인 |
| B | 정진기 | 관광지 데이터·탐색·추천, 해외 장소·지도·항공편, 여행 기록·지출, 커뮤니티, 공통 UI |
| 공동 | — | 통합 테스트, API 계약, 문서, 발표 |

위 표는 주 담당 기준입니다. 통합 단계에서는 서로의 영역도 함께 고쳤습니다.

## B. 목표 서비스와 구현 정도

### 목표

관광지 탐색 → 이동 확인 → 일정 생성 → 여행 중 재계획 → 기록·공유를 한 곳에서 지원합니다. 대상 지역은 국내와 해외 8개 국가·지역(일본, 미국, 호주, 이탈리아, 스위스, 싱가포르, 대만, 베트남)입니다.

### 구현 정도

| 기능 | 상태 | 비고 |
| --- | --- | --- |
| 회원가입·로그인·프로필·탈퇴 | 구현 | 세션+CSRF, 2시간 미사용 시 만료, 닉네임 중복 차단 |
| 관광지 탐색·상세·찜·주변 장소 | 구현 | 국내 161개 도시·군, 해외 14개 도시, 장소 8,525곳 |
| 맞춤 추천 | 구현 | [D 참고](#d-추천-알고리즘) |
| 여행·일정 관리, 일정 검증 | 구현 | 시간 겹침·이동시간·고정 일정 검사 |
| AI 상담 → 일정 초안 → 승인·재조정 | 구현 | GMS 사용 |
| 지도 | 구현 | 국내 카카오맵, 해외 Google Maps (해외 기능은 Beta 표시) |
| 교통편 | 부분 구현 | 카카오맵에서 확인하고 직접 저장. 국제선은 수동 등록과 검색 링크 |
| 교통편 시간·요금 비교 | 미구현 | 외부 교통 데이터의 저장·가공이 API 정책상 허용되지 않음 |
| 여행 기록·예산·지출·분석 | 구현 | 금액은 사용자가 직접 입력한 값만 저장 |
| 준비물 체크리스트 | 구현 | 기본·계절·활동 추천, AI 추천은 선택 |
| 커뮤니티 | 구현 | 후기·자유 게시판, 댓글, 사진(게시글당 10장), 좋아요, 팔로우 |
| 공유 코스·내 여행으로 가져오기 | 구현 | 원본과 독립된 복제본 |
| 여행 챌린지 | 범위 제외 | 메뉴 노출하지 않음 |
| 배포 | 완료 | Railway (G 항목 참고) |

## C. 데이터베이스 모델링 (ERD)

```mermaid
erDiagram
    Currency ||--o{ Country : default_currency
    Country ||--o{ City : contains
    City ||--o{ CityServiceSupport : supports
    City o|--o{ Destination : contains
    Destination ||--o| DestinationContent : has

    User ||--o| TravelProfile : configures
    User ||--o{ Favorite : saves
    Destination ||--o{ Favorite : saved_as

    User ||--o{ Trip : owns
    Trip ||--o{ TripCity : visits
    City ||--o{ TripCity : selected_for
    Trip ||--o{ Itinerary : plans
    TripCity o|--o{ Itinerary : groups
    Destination o|--o{ Itinerary : links
    Itinerary ||--o| FlightSchedule : detail
    Itinerary ||--o{ RouteSegment : departs
    Itinerary ||--o{ RouteSegment : arrives

    Trip ||--o{ VisitRecord : records
    Trip ||--o{ Expense : spends
    RouteSegment o|--o| Expense : fare
    Trip ||--o{ ChecklistItem : prepares

    User ||--o{ ChatSession : talks
    Trip o|--o{ ChatSession : about
    ChatSession ||--o{ ChatMessage : contains
    Trip ||--o{ AIProposal : proposes
    Trip ||--o| TripGuide : guides

    User ||--o{ Post : writes
    Destination o|--o{ Post : reviewed_in
    Post ||--o{ PostImage : attaches
    Post ||--o{ Comment : receives
    Post ||--o{ PostLike : liked
    User ||--o{ Follow : follows
    Post ||--o| SharedCourse : publishes
    Trip o|--o{ SharedCourse : source_trip
    SharedCourse ||--o{ SharedCourseItem : includes
    SharedCourse o|--o{ CourseCopy : copied_from
    Trip ||--o| CourseCopy : imported_as

    User ||--o{ Challenge : creates
    Challenge ||--o{ ChallengeParticipation : joins
```

| 앱 | 모델 | 역할 |
| --- | --- | --- |
| accounts | User, TravelProfile | 회원, 여행 취향·기준 통화 |
| destinations | Currency, Country, City, CityServiceSupport, Destination, DestinationContent, Favorite | 지역 기준 정보, 장소, 소개글·사진, 찜 |
| trips | Trip, TripCity, Itinerary, FlightSchedule | 여행과 일정 |
| transport | RouteSegment | 일정 사이 이동 |
| records | VisitRecord, Expense, ChecklistItem | 방문·지출·준비물 |
| assistant | ChatSession, ChatMessage, AIProposal, TripGuide | 대화, 일정 제안 |
| community | Post, PostImage, Comment, PostLike, Follow, SharedCourse, SharedCourseItem, CourseCopy, Challenge, ChallengeParticipation | 커뮤니티·코스 공유 |

설계에서 신경 쓴 점:

- **장소와 콘텐츠 분리:** 사진·소개글은 출처와 라이선스가 있어 `DestinationContent`에 따로 저장합니다.
- **복제 독립성:** 코스를 가져오면 새 여행이 만들어지며, 원본을 고치거나 지워도 복제본은 남습니다.
- **동시 수정 방지:** 여행의 계획 버전을 확인해, 그사이 바뀐 일정에는 AI 제안을 반영하지 않습니다.

## D. 추천 알고리즘

외부 추천 서비스 없이 서버에서 [관광 유형별 점수](backend/destinations/search.py)를 계산합니다.

**1. 후보:** 검색 조건에 맞는 장소에서 이미 찜했거나 방문한 곳을 뺍니다. 지역을 고르지 않았고 찜·방문한 도시의 후보가 충분하면, 그 도시들 안에서 추천합니다.

**2. 점수:** 후보의 유형(관광지·문화시설·레포츠·음식점)마다 계산합니다.

```text
점수 = (선호 유형이면 3) + (같은 유형의 찜 수) + min(같은 유형의 방문 장소 수, 3)
```

**3. 정렬:** `점수 + 같은 지역 가산점 2` → 사진·소개글이 준비된 정도 → 이름 → ID

**4. 추천 이유:** 선호 유형, 찜, 방문, 지역 중 해당하는 근거를 문장으로 함께 보여 줍니다.

예: 문화시설을 선호하고, 박물관 1곳을 찜했고, 다른 전시관 1곳을 방문했다면 새 문화시설은 3 + 1 + 1 = **5점**입니다. 개인 메모와 직접 입력한 장소명은 분석하지 않습니다.

| 맞춤 추천 | 찜한 장소 |
| :---: | :---: |
| ![맞춤 추천](screenshot/05_맞춤_추천.png) | ![찜한 장소](screenshot/06_찜한_장소.png) |

**AI 일정 초안의 후보 선정**은 [별도 규칙](backend/assistant/candidate_selection.py)을 사용합니다. 이번 상담에서 원한 장소 → 찜 → 선호 유형 → 이력 있는 유형 → 나머지 순으로 나누고, 같은 단계 안에서는 도시와 유형을 번갈아 골라 한 유형에 몰리지 않게 합니다.

## E. 핵심 기능

### 1. 대화로 만드는 여행 일정
여행 테마를 고르고 AI와 대화하면 조건(여행 속도, 덜 걷기, 가고 싶은 장소, 일찍 마무리 등)이 정리됩니다. 답변 속 장소는 눌러서 사진과 설명을 미리 볼 수 있습니다. 초안을 만들면 서버가 날짜와 시간에 배치하고, **사용자가 승인해야** 실제 일정에 반영됩니다. 제안은 30분 동안 유효합니다.

| AI 상담 | 일정 초안 (승인 전) |
| :---: | :---: |
| ![AI 상담](screenshot/10_AI_상담_대화.png) | ![일정 초안 (승인 전)](screenshot/11_AI_일정_초안.png) |

### 2. 일정 검증
승인하거나 직접 고칠 때 시간 겹침과 이동시간을 다시 검사합니다. 지난 일정, 고정 일정, 방문 완료, 항공편은 AI가 옮기거나 지우지 못합니다. 도착·출발 공항의 여유 시간도 반영합니다.

| 여행 일정 | 직접 일정 관리 | 교통편 확인 |
| :---: | :---: | :---: |
| ![여행 일정](screenshot/09_여행_일정.png) | ![직접 일정 관리](screenshot/12_직접_일정_관리.png) | ![교통편 확인](screenshot/13_교통편.png) |

### 3. 관광지 탐색
국가·도시·유형·검색어로 찾고, 상세 화면에서 사진, 소개글, 지도, 5km 안의 주변 장소를 봅니다. 해외 장소는 한국어 위키백과 첫 문단(332곳)과 Wikimedia Commons 사진(401곳)을 작가·라이선스와 함께 표시합니다.

| 국내 탐색 | 상세·지도 | 해외 탐색 |
| :---: | :---: | :---: |
| ![국내 탐색](screenshot/03_관광지_탐색.png) | ![상세·지도](screenshot/04_관광지_상세_지도.png) | ![해외 탐색](screenshot/25_해외_관광지_탐색.png) |

### 4. 여행 기록과 분석
방문과 지출을 기록하면 여행별 비용과 취향을 요약합니다. 교통비를 입력하면 지출에 자동으로 연결됩니다.

| 예산·지출 | 방문 기록 | 여행 분석 |
| :---: | :---: | :---: |
| ![예산·지출](screenshot/15_예산_지출.png) | ![방문 기록](screenshot/16_방문_기록.png) | ![여행 분석](screenshot/17_여행_분석.png) |

### 5. 준비물 체크리스트
기간, 국내·해외, 계절, 활동에 따라 항목을 추천합니다. 뜻이 같은 항목은 중복으로 처리합니다.

| 준비물 체크리스트 |
| :---: |
| ![준비물 체크리스트](screenshot/14_준비물_체크리스트.png) |

### 6. 커뮤니티와 코스 공유
후기와 사진을 올리고, 공개할 일정만 골라 코스로 공유합니다. 다른 사람의 코스는 내 여행 초안으로 가져와 자유롭게 고칩니다.

| 커뮤니티 | 게시글·댓글 | 공유 코스 |
| :---: | :---: | :---: |
| ![커뮤니티](screenshot/18_커뮤니티.png) | ![게시글·댓글](screenshot/19_게시글_댓글.png) | ![공유 코스](screenshot/21_공유_코스_상세.png) |

로그인·회원가입, 마이페이지 등 전체 실행 화면은 [screenshot 폴더](screenshot/)에 있습니다. 캡처의 계정과 여행 데이터는 화면 확인용으로 만든 것입니다.

## F. 생성형 AI 활용

### 서비스 안에서 (SSAFY GMS Responses API)

| 기능 | AI가 하는 일 | 서버가 하는 일 |
| --- | --- | --- |
| 여행 상담 | 대화 이해, 조건 정리, 장소 제안 | 조건 검증, 장소를 실제 데이터와 연결 |
| 일정 초안·재조정 | 일정 대안 구성 | 형식·시간 검증, 승인 후 반영 |
| 여행 가이드 | 여행 속도·유형 선택지 제안 | 실제 장소는 로컬 DB에서 선택 |
| 준비물 추천(선택) | 준비물 이름 제안 | 중복 제거, 사용자가 고른 항목만 추가 |

원칙:

- AI 응답은 정해진 JSON 형식을 통과해야 사용합니다.
- AI가 만든 결과는 사용자 승인 전까지 일정을 바꾸지 않습니다.
- 저장이 제한된 외부 데이터와 관광지 사진·소개글은 AI에 보내지 않습니다.
- 대화 속 개인정보는 전송 전에 가립니다.

### 개발 과정에서

Claude Code와 Codex를 사용해 화면과 API 연결, 실패 사례를 재현하는 테스트, 코드 점검, 사용자 관점 QA를 진행했습니다. QA에서 LLM이 찾은 항목은 팀원이 확인해 반영 여부를 정하는 규칙을 두었습니다.

팀이 직접 판단한 사례:

- **AI가 임의로 채우지 않기:** 해외 초안에 빈 날이 생기는 문제를 AI가 장소를 자동으로 채워 해결하는 방안이 있었지만, 상담에서 언급하지 않은 내용은 추가하지 않는 동작을 유지했습니다.
- **QA 지적을 모두 따르지 않기:** 음식점 배치 지적 한 건은 의도한 동작으로 보고 수정하지 않았고, 화면을 가리던 고양이 "맨 위로" 버튼은 없애는 대신 스크롤한 뒤에 나타나도록 바꿨습니다.

## G. 서비스 URL

<https://p-daero-travel-production.up.railway.app>

Railway에 배포했습니다. `Dockerfile`로 Vue를 빌드해 Django가 함께 서비스하며, SQLite와 업로드 파일은 Volume에 저장합니다. 로컬 실행 방법은 H 항목에 있습니다.

## H. 기타

### 로컬 실행 (Windows PowerShell, Python 3.11, Node.js 24)

백엔드 (새 DB 기준):

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py loaddata fixtures/regions.json fixtures/kr_destinations.json fixtures/overseas_cities.json fixtures/overseas_destinations.json fixtures/catalog_enrichment.json fixtures/destination_content.json fixtures/overseas_places.json fixtures/domestic_landmarks.json fixtures/must_visit_100.json fixtures/wikimedia_content.json fixtures/community.json
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

프론트엔드 (다른 터미널):

```powershell
cd frontend
npm.cmd ci
npm.cmd run dev
```

`community.json`은 커뮤니티 예시 게시글과 댓글입니다. `http://127.0.0.1:5173/`에서 확인합니다. API 키 없이도 실행되며, AI·지도·실시간 사진은 `backend/.env.example`을 참고해 `backend/.env`에 키를 설정합니다.

### 데이터 출처와 이용 정책

- 국내: 한국관광공사 TourAPI(공공누리 1·3유형 사진), 전국관광지·박물관미술관 표준데이터
- 한국관광 100선 보강: 2025~2026 선정 100개 항목 중 빠져 있던 74곳 추가 ([보강 기록](docs/catalog-must-visit-100.md))
- 해외: Wikidata(CC0), 한국어 위키백과(CC BY-SA 4.0), Wikimedia Commons(파일별 CC0·퍼블릭 도메인·CC BY·CC BY-SA)
- 외부 데이터는 저장 허용이 확인된 필드만 저장합니다(기본 거부). 원본 응답과 API 키는 DB·로그·Git에 남기지 않습니다.

### 검증

백엔드 테스트 668건 통과(2건 건너뜀), 프론트엔드 테스트 118건 통과, Vite 빌드 성공(2026-12-24). 일반 테스트는 합성 데이터를 사용합니다. 자세한 범위와 미확인 항목은 [검증 기록](docs/validation.md)에 있습니다.

### 어려웠던 점과 해결

| 문제 | 해결 |
| --- | --- |
| API마다 응답 필드가 달랐다 | [공통 DTO](docs/api-contract.md)를 정의해 변환 |
| API마다 저장 가능 범위가 달랐다 | 공급원별 `ProviderPolicy`로 저장·표시·AI 전달을 나눔 |
| 교통 데이터는 저장·비교가 제한됐다 | 카카오맵에서 확인하고 직접 저장하는 방식으로 변경 |
| Vite 프록시가 Host를 바꿔 가입 요청이 403이 됐다 | 브라우저의 Host를 유지하도록 설정 |
| 도시 데이터를 다시 적재하면 기존 설정이 덮였다 | 참조 도시가 없을 때만 생성 |
| 해외 장소에 사진·소개글이 없었다 | 라이선스를 확인하는 Wikimedia 수집 명령 추가 |

### 배운 점과 느낀 점

#### 배운 점

- **API 호출에 성공해도 저장할 수 있는 것은 아니다.** 저장 권한이 확인되지 않은 외부 데이터는 저장하지 않기로 했습니다. 이 결정이 모델 설계와 AI 입력, 기능 범위까지 바꿨습니다. 교통편 비교는 카카오맵 확인 후 직접 입력하는 방식이 됐습니다.
- **HTTP 200이 성공을 뜻하지는 않는다.** ODsay는 인증 오류에도 200을 반환했고, 오피넷은 잘못된 키에 빈 결과를 줬습니다. 요금 0원과 미확인도 구분해야 했고, 그래서 공통 DTO와 오류 처리가 필요했습니다.
- **LLM의 답은 서버가 검증해야 한다.** "반영할게요"라고 답해도 초안에는 반영되지 않는 경우가 있었습니다. 뺀 장소가 다시 나오기도 했습니다. 승인 절차, 계획 버전 검사, 30분 만료, 형식 오류 시 재요청 같은 장치로 보완했습니다.
- **협업에서는 계약과 기록이 중요하다.** 마이그레이션과 API가 바뀌면 바로 공유해야 했습니다. 확인한 것과 확인하지 못한 것을 나눠 적어 두니 다음 작업을 정하기 쉬웠습니다.
- **테스트 통과와 사용하기 좋은 것은 다르다.** 자동 테스트가 통과한 상태에서도 화면을 직접 써 보면 가려진 버튼, 부족한 데이터, 이해하기 어려운 안내가 계속 나왔습니다.

#### 느낀 점

- 처음에는 기능을 많이 만드는 것이 목표였습니다. 뒤로 갈수록 덜어내는 결정이 더 어렵고 중요하다고 느꼈습니다. 직접 만든 교통편 검색을 걷어내고, 예산 기능을 뺐다가 직접 입력 방식으로 되살린 것이 그랬습니다.
- 내가 만든 화면은 익숙해서 문제가 보이지 않았습니다. 처음 쓰는 사람의 눈으로 다시 보는 시간을 더 일찍 가졌어야 했습니다.

### Git 협업

**브랜치 원칙:** `master`를 제출·통합 브랜치로 두고, `develop` 없이 단기 브랜치를 만들어 `master` 대상 MR을 엽니다. 공통 모델·DTO·API 계약은 바꾸기 전에 공유합니다.

**커밋 원칙:** `type(scope): 변경 목적 [요구사항 ID]` 형식을 사용하고, 기능 한 단계 완성·테스트 통과·버그 수정처럼 의미 있는 시점에 커밋합니다. 전체 내용은 [Git 협업 규칙](<docs/specifications/2-8 Git 협업 규칙 433d8af2d4a28143af18f43c60db931d.md>)에 있습니다.

| 브랜치 (`feature/`) | 용도 |
| --- | --- |
| `project-init` | 프로젝트 초기 구성 |
| `FR-ACC-001-signup`, `FR-ACC-002-login`, `accounts` | 회원가입, 로그인, 프로필 |
| `trips` | 여행·일정 관리 |
| `transport` | 교통편 |
| `assistant` | AI 상담과 일정 제안 |
| `frontend-navigation` | 메뉴와 화면 구조 |
| `b-update`, `b-final-audit` | 관광지·기록·커뮤니티 통합과 점검 |
| `destinations-master` | 관광지 탐색 |
| `trip-guided-planning`, `domestic-itinerary-map` | 일정 안내, 국내 일정 지도 |
| `community-post-photos`, `place-wiki-content` | 게시글 사진, 해외 장소 소개글·사진 |
| `catalog-food-prices` | 관광지·음식점 데이터 |
| `qa4-p2-fixes` | 4차 QA 지적 수정 |

**돌아보기:** 작업 브랜치와 `master` 병합 흐름, 커밋 형식은 대부분 지켰습니다. 다만 `xptmxm`, `update env`처럼 목적이 드러나지 않는 커밋이 일부 있었고, 병합한 브랜치를 삭제하기로 한 규칙은 일부만 지켰습니다. 디자인 작업에는 `codex/home-design` 브랜치도 사용했습니다.

**커밋 작성자 이름:** 커밋 기록에 팀원이 아닌 이름이 보이는 것은, git config에 남아 있던 이전 사용자 이름을 갱신하지 않고 커밋했기 때문입니다. "이승민"(`lsm`)으로 표시되는 커밋은 정진기가 작성한 것입니다.

**충돌 분석:** 병합 이력을 확인한 결과 충돌이 있었던 병합은 22건이었습니다.

| 유형 | 자주 충돌한 파일 | 원인 | 대응·개선 |
| --- | --- | --- | --- |
| 공용 문서 (대부분) | `docs/progress.md`, `validation.md`, `api-contract.md` | 두 사람이 같은 파일 끝에 기록을 추가 | 양쪽 기록을 모두 보존. 다음에는 담당자·날짜별 파일로 나누기 |
| 공통 코드 | `router/index.js`, `HomeView.vue`, `config/urls.py`, `LoginView.vue` | 서로 다른 기능이 같은 진입점을 수정 | 양쪽 변경을 합친 뒤 테스트 재실행. 공통 파일은 수정 전에 공유 |

**GitLab 기록** (2026-12-24 캡처)

![GitLab 커밋 그래프](screenshot/26_GitLab_커밋_그래프.png)

![GitLab 병합된 MR 목록](screenshot/27_GitLab_MR_목록.png)

![GitLab 커밋 목록](screenshot/28_GitLab_커밋_목록.png)

### 문서

- [발표 자료](docs/presentation/) · [실행 화면](screenshot/)
- [API 및 DTO 계약](docs/api-contract.md) · [진행 기록](docs/progress.md) · [검증 기록](docs/validation.md)
- [설계 문서](docs/specifications/) · [화면 디자인](docs/design/)
