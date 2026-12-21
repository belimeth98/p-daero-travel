# 팀원 B 진행 기록

## 2026-12-11 · 환경 검증 및 지역 마스터

### 오늘 할 일과 현재 상태

| 순서 | 작업 | 상태 |
| --- | --- | --- |
| 1 | 기존 저장소, User, DTO, 모델·API 명세, 마이그레이션 점검 | 완료 |
| 2 | Python 3.11 가상환경, 기존 의존성 설치, 기존 테스트·Vue 빌드 | 완료 |
| 3 | Currency, Country, City, CityServiceSupport와 독립 초기 migration | 완료 |
| 4 | 국가·통화 fixture, 지역 조회 API 4개 및 테스트 | 완료 |
| 5 | A에게 PK/FK 계약·migration 의존성·fixture 로드 조건 공유 | 공유용 내용 준비, A에게 실제 전송/합의는 미완료 |
| 6 | Vue 공통 레이아웃·라우터 확장 | 기존 기반 빌드만 검증. A 화면 URL 연결 협의 후 후속 작업 |

기존 초기 세팅이 `master`에 병합된 상태(d8ac60f)와 깨끗한 작업 트리를 확인했다. `git fetch origin` 후 fast-forward 확인 결과 이미 최신이었다. 저장소 AGENTS.md/README의 통합 브랜치 `master`를 적용해 `feature/destinations-master`에서 작업했다. 첨부 참고 자료의 `main`은 실제 저장소 기준과 다르다. 신규 프로젝트 생성, 원격 push, MR 생성, 병합은 수행하지 않았다.

### 생성·수정 파일

- `backend/destinations/models.py`: 지역 마스터 4개와 공통 시각 추상 모델. 코드 PK, PROTECT/CASCADE, UNIQUE/CHECK 제약.
- `backend/destinations/validators.py`: IANA 시간대 검사. 모델 검증은 `full_clean()`/ModelForm 경로에서 실행되며 일반 `save()`는 이를 자동 호출하지 않는다. 향후 수집 명령에서도 명시적으로 검증해야 한다.
- `backend/destinations/migrations/0001_initial.py`: 지역 모델만 생성. `dependencies = []`로 accounts 의존 없음.
- `backend/destinations/serializers.py`, `views.py`, `urls.py`: 공개 읽기 전용 API, 공통 페이지네이션/오류 형식, 필터 검증.
- `backend/destinations/tests.py`: 모델 10개, API 10개, migration graph 1개 테스트.
- `backend/fixtures/regions.json`: 국가·지역 9개, 통화 9개. 통화가 국가보다 먼저 배치됨.
- `backend/config/urls.py`: `path("api/v1/", include("destinations.urls"))` 한 줄 추가. 기존 auth 경로 뒤에 연결.
- `docs/progress-b.md`, `docs/progress.md`: B 작업 상세 및 공통 기록의 연결 항목.

`accounts` 코드·기존 migration, DTO/Enum, 설정, requirements.txt, package-lock.json은 변경하지 않았다. 지역 FK 계약은 아래 공유 항목에 기록했다. 공통 URL 연결과 지역 계약 변경 내용은 작업 중 사용자에게 먼저 알렸으며, 별도로 팀원 A에게 메시지를 전송하지 않았다.

### 구현된 API와 데이터 흐름

| GET 경로 | 입력/동작 |
| --- | --- |
| `/api/v1/countries/` | `search`, 활성 국가 목록 |
| `/api/v1/countries/{code}/cities/` | `search`, 해당 국가의 활성 도시 목록 |
| `/api/v1/currencies/` | 활성 통화 코드·이름·표시 소수 자릿수 |
| `/api/v1/cities/{id}/service-support/` | `mode`, `provider`, 기술 지원 기록과 운영 권한 미확인 표시 |

프론트 요청 → Vite `/api` 프록시 → `config/urls.py` → `destinations/urls.py` → View의 부모·필터 검사 → ORM 조회 → Serializer → 공통 페이지네이션 응답 순서다. 로그인 없이 조회 가능하며 쓰기 메서드는 405다. 존재하지 않거나 비활성인 부모는 404, 정상 빈 목록은 200이다. 좌표 Decimal은 JSON 문자열로 반환한다.

CityServiceSupport의 기능 구분 PLACE_SEARCH/ROUTE/MAP은 교통 DTO의 ServiceType(EXPRESS_BUS 등)과 다르므로 앱 내부 choices로 정의했다. Mode와 SupportStatus는 기존 공통 Enum을 사용한다. 기술 상태 `SUPPORTED`가 운영 권한을 부여하지 않는다. 현재 승인된 공급원 운영 정책 연결이 없으므로 응답 `operation_policy`는 `{ "status": "UNVERIFIED", "automatic_lookup_allowed": false }`다. 이 항목은 주요 필드만 있는 REST 명세를 구체화한 보수적인 초기 응답 계약이며, A와 프론트 연결 시 공유해야 한다. 후속 Adapter 단계에서 목적별 ProviderPolicy 판정에 연결한다.

현재 운영 fixture에는 도시와 서비스 지원 기록을 넣지 않았다. 도시 목록은 빈 배열이며, 합성 도시는 테스트 DB에서만 생성한다. 실제 도시 선정/자료 검증과 외부 지원 실호출은 후속 작업이다. 이번 fixture의 18개 마스터는 관광지 500개 요구사항에 포함되지 않는다.

통화별 minor_units: KRW/JPY/VND는 0, USD/AUD/EUR/CHF/SGD/TWD는 2. 2026-12-11에 [SIX ISO 4217 공개 목록](https://www.six-group.com/dam/download/financial-information/data-center/iso-currrency/lists/list-one.xml)과 대조했다. 표시 자릿수이며 현금 결제 단위나 경비 반올림 정책을 확정한 것은 아니다. fixture 시각은 초기 seed 기록 시각이며 외부 검증 시각이 아니다.

### A에게 공유할 모델·마이그레이션 계약

```text
accounts.0001_initial (기존 User) ─────────┐
                                         ├→ accounts의 다음 TravelProfile migration (A)
destinations.0001_initial (이번 마스터) ───┘
                │
                └→ 후속 Destination migration (B)
                      │
accounts.0001_initial ─┴→ 후속 Favorite migration (B)
```

현재 User와 마스터는 서로 독립적이다. TravelProfile과 Favorite가 서로 의존해야 하는 것은 아니다. 같은 앱이라도 후속 migration으로 분리하면 방향이 다른 FK를 안전하게 관리할 수 있다. Django는 숫자나 사람이 실행한 앱 순서가 아니라 `dependencies`로 순서를 정한다. [Django 5.2 migration dependencies](https://docs.djangoproject.com/en/5.2/topics/migrations/#dependencies)

1. A는 `accounts.0001_initial`을 수정하지 않고 다음 migration에서 TravelProfile을 생성한다. 예시 의존성은 `[("accounts", "0001_initial"), ("destinations", "0001_initial")]`이며, A의 실제 최신 accounts migration이 생겼다면 그 이름을 사용한다.
2. TravelProfile의 관계 대상은 문자열 `"destinations.Currency"`, `"destinations.Country"`. PK는 각각 대문자 3자리 코드와 2자리 코드다. 설계상 기준 통화는 필수·기본 KRW·PROTECT, 출발 국가는 nullable·PROTECT. A 모델의 실제 필드명은 A가 결정하고 B와 공유한다.
3. B의 ORM 속성은 `Country.default_currency` / `City.country`, 원시 FK 값은 `default_currency_id` / `country_id`, DB 열은 설계서대로 `default_currency_code` / `country_code`다. API는 `default_currency_code` / `country_code`로 내보낸다. City PK는 BigAutoField다.
4. Favorite 구현 시 `settings.AUTH_USER_MODEL`과 `migrations.swappable_dependency(settings.AUTH_USER_MODEL)`을 사용한다. 사용자 CASCADE, 관광지 PROTECT, `(user, destination)` UNIQUE를 후속 migration에서 적용한다. 현재 Destination/Favorite/TravelProfile 구현은 추가하지 않았다.
5. 모델·migration 파일을 함께 공유하고 A가 이 feature 변경을 받은 뒤 TravelProfile migration을 생성해야 한다. 원격 공유/리뷰/병합은 별도 사용자 요청 시 진행한다. 공유한 migration은 삭제·재생성하지 않고 후속 변경으로 관리한다.
6. **테이블 생성과 초기 데이터는 별개다.** `migrate`만으로 KRW 행은 생기지 않는다. 회원 프로필 생성/기존 회원 backfill 전에 `loaddata fixtures/regions.json`이 필요하다. 특히 A의 `RunPython`에서 프로필을 생성한다면 전체 migrate 후 fixture 로드로는 늦다. 마스터 migrate → fixture 로드 → backfill 순서를 별도 보장하거나, KRW seed data migration을 합의해 backfill 의존성에 넣어야 한다. 이번에는 data migration을 임의 추가하지 않았다.

### 실행한 명령과 실제 결과

Python 3.11.9, Django 5.2.20, DRF 3.18.3, Pydantic 2.14.4, Node.js 24.24.0, npm 11.16.0, Vite 8.4.2에서 실행했다. 기본 python은 3.12이므로 `C:\Users\User\AppData\Local\Programs\Python\Python311\python.exe`로 venv를 생성했다. npm 실행 파일이 없어 공식 npm 11.16.0 배포본을 Codex 작업 폴더 `work/npm/package/`에 받아 사용했다. 전역 Node/Python 설정은 바꾸지 않았다.

| 실행 명령/검증 | 실제 결과 |
| --- | --- |
| `git fetch origin`, `git merge --ff-only origin/master`, `git switch -c feature/destinations-master` | 최신 기준 확인·기능 브랜치 생성 |
| Python 3.11 `-m venv backend/.venv`, venv `-m pip install -r backend/requirements.txt` | 기존 requirements로 설치 완료 |
| backend/frontend `.env.example` → `.env` (없을 때만 복사) | 로컬 설정 준비, 실제 외부 키 입력 없음 |
| `python manage.py check`, 기존 `migrate --noinput`, 기존 `test -v 1` | 이슈 0건, 기존 migration 성공, 24/24 통과 |
| 공식 npm CLI로 `ci`, `run build` | lockfile 유지, 설치·빌드 성공 |
| `python manage.py makemigrations destinations --name initial` | B 독립 migration 생성 |
| `python manage.py test -v 2` | 기존 24 + 신규 21 = 45/45 통과 |
| `python manage.py makemigrations --check --dry-run` | No changes detected |
| scratch `check_clean_migrations.py destinations accounts` 및 반대 순서 | 각각 별도 빈 인메모리 DB에서 migration·fixture 2회 로드·FK 검사 통과 |
| `python manage.py migrate --noinput`, `loaddata fixtures/regions.json` | 개발 DB 적용, 18개 레코드 로드 |
| `python manage.py showmigrations accounts destinations` | 두 앱의 0001 모두 적용 표시 |
| Django `runserver 127.0.0.1:8000 --noreload`, Vite `--host 127.0.0.1 --port 5173 --strictPort` | 기동 성공 |
| HTTP 직접 및 Vite proxy의 countries/currencies/cities/CSRF | 200, 국가9·통화9·도시0, CSRF 쿠키 확인 |
| Vite 홈 HTTP | 200. 시각적 UI/사용자 브라우저 검증은 하지 않음 |
| `git diff --check`, 공통 코드·의존성 파일 diff | 공백 오류 없음, accounts/DTO/lockfile/requirements 변경 없음 |

검증용 개발 서버는 종료했다. 최초 npm CLI 경로 확인은 모듈 없음으로 실패했으며 공식 npm 배포본을 작업 폴더에 준비해 설치·빌드를 완료했다. 외부 교통/관광 API 실호출, A의 미래 TravelProfile/Favorite 통합, 도시 실데이터, GitLab CI, Vue 레이아웃 확장은 미검증/미구현이다.

### 다음 작업

먼저 A에게 위 의존성과 KRW 선행 로드를 공유한다. Vue 공통 레이아웃·화면 URL은 A 담당 화면과 연결 계약을 맞춘 뒤 확장한다. 다음 관광지 단계는 저장이 허용된 실제 자료 500개 이상 수집·정규화·중복 제거, Destination과 Favorite 후속 migration, 검색·추천·찜 테스트 순으로 진행한다.


## 2026-12-11 · 사용자 요청에 따른 재점검

### 구현 및 누락 사항 재점검

- 로컬 모델 명세 §4.2와 4개 모델의 필드, FK/삭제 정책, UNIQUE/CHECK, 시간대 검증, API 경로를 재대조했다. 이번 지역 마스터 범위에서 추가 기능 오류는 발견하지 못했다.
- `manage.py check`: 이슈 0건. `makemigrations --check --dry-run`: 변경 없음. `migrate --check`: 미적용 migration 없음.
- `manage.py test -v 1`: 45/45 재통과. `pip check`: 의존성 충돌 없음. `npm run build`: 성공.
- 별도 빈 인메모리 DB에서 destinations→accounts 및 accounts→destinations 적용과 fixture 반복 로드를 다시 검증했다. 국가9·통화9, FK 검사 정상.
- README의 시작 명령에 `loaddata fixtures/regions.json`이 빠져 있어 추가했다. Python 3.11 선택과 도시 빈 목록, 향후 TravelProfile backfill의 KRW 선행 조건도 명시했다.
- 이전 초기 세팅 기록에는 `.gitlab-ci.yml`을 추가했다는 내용이 있으나 현재 체크아웃과 추적 파일에는 해당 파일이 없다. GitLab 프로젝트의 외부 CI 구성 여부는 확인하지 않았다. 따라서 저장소에 자동 CI가 갖춰져 있다고 보고하지 않는다. 초기 세팅 담당 A와 확인할 항목으로 남긴다.
- 도시 실데이터·서비스 실호출 검증·승인된 ProviderPolicy 연결, A의 TravelProfile 통합, Vue 공통 레이아웃/라우터 확장은 여전히 후속 작업이다. 이번 검증 성공을 전체 프로젝트 완료로 간주하지 않는다.

### Git 브랜치와 push 준비 상태

- 현재 브랜치: `feature/destinations-master`. 로컬 master와 조회 당시 원격 master는 `d8ac60f`로 동일했다.
- `git ls-remote --heads origin master feature/destinations-master`에서 master만 반환됐다. 기능 브랜치는 아직 원격에 없다.
- 변경 사항은 아직 미커밋이며, 새 모델·migration·fixture 파일도 아직 미추적이다. `push`는 작업 파일 자체를 보내지 않으므로 먼저 `git add`와 `git commit`이 필요하다.
- 현재 브랜치를 유지하고 최초 push는 `git push -u origin feature/destinations-master`. 이후 MR 대상은 `master`다. `master`로 이동해 직접 push하지 않는다.
- 실제 stage/commit/push/MR/merge는 실행하지 않았다. 이 재점검에서는 README와 진행 기록만 보완했다.

## 2026-12-11 · 12월 12일 B 범위 및 디자인 요청 재점검

### 완료한 코드와 통합

- Destination/Favorite, 검색·상세·찜·기본 추천, TourAPI 수집·검증 명령은 현재 통합된 코드 기준으로 재검증했다. 이미 반영된 `load_tourapi_fixture`는 기존 도시 설정을 보존한다.
- 이번 변경에서 A의 TravelProfile을 읽어 본인 선호 유형 +3점과 유형별 찜 수를 합산하는 추천을 연결했다. 프로필 없음/다른 회원 취향/찜 결합을 테스트했다. 방문 이력 기반 추천은 아직 없다.
- 디자인 가이드의 5색, 제목 세방고딕·본문 Pretendard, 단색 배경을 적용했다. `docs/design`의 6개 화면과 모바일 배치를 구현하고 기존 인증 화면을 통합했다. 상세 범위와 미연결 버튼은 [디자인 적용 기록](frontend-design.md)에 정리했다.
- 기존 `/mypage`와 신규 `/profile`의 중복 이름 때문에 화면이 비는 현상을 발견해 alias로 수정했다. 공통 헤더의 세션 복원/로그아웃을 유지했다. 큰 금액의 소수 정밀도 손실, 서버 목록 첫 페이지만 표시하는 문제도 보완했다.

### 마이그레이션 순서 재검증

현재 그래프는 `destinations.0001`(독립 지역 마스터), `accounts.0001`(User), `accounts.0002`(두 0001에 의존하는 TravelProfile), `destinations.0002`(지역 0001 + swappable User 의존 Favorite/Destination)다. 서로의 0002를 참조하지 않아 순환이 없다. 새 모델/migration 변경은 없다.

- 빈 DB에서 accounts→destinations 및 반대 순서, 전체 migrate, 국가/통화 fixture 2회 로드와 FK 검사를 통과했다.
- 로컬 개발 DB에 새로 병합된 `accounts.0002_travel_profile`이 미적용된 상태를 발견했다. 적용 완료 후 `migrate --check`가 통과했다. KRW 마스터가 기존에 존재하며 프로필 생성 전에 필요하다.
- 전체 테스트 124/124, Django check, migration drift 검사, pip check 통과. Vue 빌드와 브라우저의 실제 인증·프로필·찜·추천 연결도 통과했다.

### 실제 관광지 500개는 미완료

`DATA_GO_KR_KEY` 미설정, 실수집 fixture 없음, 개발 DB의 유효 관광지 0개다. `check_destination_data --minimum 500`은 미달 오류를 반환했다. 합성 장소로 수를 채우지 않는다. 키 설정 후 backend에서 다음을 실행한다.

```powershell
.\.venv\Scripts\python.exe manage.py collect_tourapi --minimum 500 --limit 600
.\.venv\Scripts\python.exe manage.py load_tourapi_fixture fixtures/tourapi_destinations.json
.\.venv\Scripts\python.exe manage.py check_destination_data --minimum 500
```

수집 명령은 키·원본 응답·사진·개요를 기록하지 않고 허용 필드와 출처 manifest만 만든다. 실제 응답 필드 호환성/500개 확보/manifest 검토는 키 설정 후 별도 검증해야 한다.

### Git 상태

이번 확인 시 로컬 HEAD와 원격 master는 `e1c7ac3`였다. 작업 브랜치는 `feature/destinations-master`이며 원격 조회에서 해당 기능 브랜치는 반환되지 않았다(기존 upstream 추적 정보는 남아 있음). 이번 디자인/추천 변경은 미커밋이다. 이 작업에서는 commit/push/MR을 실행하지 않았다.

`master`로 이동할 필요는 없다. 변경 검토·작성자 정보 설정·커밋 후 `git push -u origin feature/destinations-master`로 기능 브랜치를 만들 수 있다. 원격 쓰기 권한과 push hook 성공은 아직 검증하지 않았다. 현재 Git 작성자 이름은 로컬 설정이 없고 이메일 설정은 `jingi2`이므로 본인의 표시 이름/이메일을 저장소 단위로 확인해야 한다.

추천 커밋 메시지: `feat(frontend): 디자인 가이드와 와이어프레임 적용`, `feat(destinations): 여행 취향 기반 추천 연동`.

## 2026-12-14 · 12/13 담당 작업 재개

- 여행 후기·여행 노하우·자유 게시판과 댓글을 세션 인증 및 CSRF에 연결했다. 검색, 정렬, 내 글, 나만 보기, 후기 관광지 연결을 지원한다.
- [API 계약](api-contract.md)에 Google Places 및 Routes 등록 키와 지원 범위를 기록했다. Google 서버 키 부재로 합성 테스트까지만 검증했다.
- 로컬 DB에 미적용 마이그레이션을 적용했다. 합성 커뮤니티 fixture는 테스트 DB에서만 확인했다. 실제 관광지 수집 실적에는 포함하지 않는다.
- 12/14 담당 범위인 해외 지도, 방문 기록, 경비·환율은 별도 작업이다.

## 2026-12-14 · 관광지 실데이터 500개 목표 달성

12/11 기록의 미완료 항목을 공공데이터포털 지방자치단체 표준데이터로 보완했다. `kr_destinations.json`은 도시 18건과 관광지·문화시설 697건을 포함한다. 초기 적재와 중복 검증은 [검증 기록](validation.md)에 정리했다. TourAPI 키와 실호출은 별도 연동 과제로 남아 있다.

## 2026-12-14 · 재개 지점

- 완료한 범위는 방문 기록 CRUD, 지출 CRUD, 원본 통화·수동 환율 보존, 미환산 구분, 잔액·차트, Frankfurter 참고 환율, 해외 도시 8곳 및 도시 단위 지도 연결이다. 여행 상세에서 방문 기록과 예산·지출로 진입한다.
- 다음에는 브라우저 전용 키로 내장 지도의 실제 표시와 인증 실패 처리를 확인한다. 현재 서버 map 응답은 해외 도시 중심만 제공한다. 해외 개별 장소와 실제 이동 경로는 Google Places 및 Routes의 조회·표시 정책을 적용한 뒤 연결해야 한다. 국내 지도는 별도 범위다.
- 방문 기록을 개인 추천에 반영하는 작업, 예상 비용에 항공편을 포함하는 작업, 지출 기간 필터의 화면 연결이 남아 있다. 현재 예상 비용은 선택된 유효 교통 구간의 확인된 금액만 집계한다.
- 전체 지출을 삭제한 뒤에는 기준 통화 변경을 허용했다. 정책이 바뀌면 별도 영구 잠금 여부를 팀과 결정한다.

## 2026-12-14 · 재개 후 완료 범위

- 방문 기록에서 관광지를 검색해 연결할 수 있다. 방문 추천은 본인이 방문한 관광지의 유형별 고유 개수를 사용한다. 반복 방문은 중복 가산하지 않는다.
- 실제 지출 내역·합계·차트에 기간 필터를 연결했다. 전체 여행의 예상 교통비에 같은 통화의 항공비를 더하고 금액 미입력·외화 항공편은 제외 건수로 표시한다.
- [해외 관광지 fixture](../backend/fixtures/overseas_destinations.json)를 도시 fixture 다음에 불러온다. 8개 도시 17곳을 추가했고 개발 DB에서 국내외 총 714곳을 확인했다. 모형이나 마이그레이션의 추가 변경은 없다.
- 키가 없는 환경에서 해외 관광지 방문 순서와 길찾기 링크를 확인했다. 다음 검증은 브라우저 키와 서버 키를 각각 설정한 뒤 도쿄 여행의 같은 날에 스카이트리와 도쿄 타워를 연속 등록하고 내장 지도에서 한 구간을 선택해 경로선을 확인하는 것이다. 실제 Google 타일·마커·경로선과 실시간 Places 조회는 미검증이다.

## 2026-12-15 · 14일 실연동과 15일 B 작업

- Google Places 세 가지 조회와 도쿄 도보 경로, 지도 타일·마커·경로선을 확인했다. 외부 응답과 키는 저장하지 않았다.
- 여행 상세의 공유하기와 준비물, 커뮤니티의 공유 코스 탭을 연결했다. 기존 후기 게시판에 코스를 연결하고 공개 게시물에서만 가져오기를 허용한다. 사용자 작성 개인 일정명은 자동 공유하지 않는다. 연결 관광지가 없는 경우 방문·활동 유형으로 대체한다.
- 복제본은 KRW 기본 초안이다. 복제 시 일차와 순서를 유지하고 현지 시각을 새 날짜에 맞게 다시 계산한다. 일정 검증과 여행 수정 화면에서 운영시간·이동비·여행 조건을 재확인한다. 원본 삭제나 비공개 전환은 기존 복제본에 영향을 주지 않는다.
- 날짜별 출발 안내와 체크리스트 진행률은 개인 여행에서만 표시한다. AI 설정이 없을 때는 국내외 여행과 선택 활동을 반영한 기본 추천을 제공한다. 실제 LLM 요청은 미검증이다.

## 2026-12-15 · 12/16 B 담당 선작업

- 공개 프로필에서 공개 글과 코스를 분리했다. 팔로워·팔로잉, 팔로잉 소식, 게시물 좋아요 및 댓글 작성자 연결을 추가했다. 비활성 회원의 글·코스·댓글과 참여 정보는 삭제하지 않고 공개 조회에서 제외한다.
- 챌린지 목록, 상세, 생성, 작성자 편집·삭제, 참여·취소, 참여 목록과 내가 만든 목록을 연결했다. 기간은 챌린지에 등록된 현지 시간대를 기준으로 한다.
- 사용자 요청에 따라 챌린지의 방문 기록 집계와 달성 판정은 보류했다. 참여는 관계가 존재하는 동안 유지하고 취소 시 관계를 삭제한다. 참여자가 있을 때 제목과 소개만 수정할 수 있도록 제한한 것은 임시 정책이다.
- community 0003은 기존 community 0002, destinations 0002와 사용자 모델에 의존한다. 기존 계정·여행·지역 모델의 수정이나 마이그레이션 교체는 없다. 외부 API 호출 없이 로컬에서 검증했다.

## 2026-12-15 · W4-01 화면·fixture·회귀 검증 (12/17 계획)

- 작업 브랜치는 `feature/destinations-master`다. 계정·지역·여행 공통 모델 및 마이그레이션 변경은 없다. A와 공유할 부분은 로그인 복귀 경로 추가와 코스 상세의 `can_copy` 필드다. 기존 로그인 분기와 여행 복귀 쿼리를 유지했다.
- 공개 이후 만료된 관광지 이름이 남는 현상을 테스트로 재현했다. 제공 가능 여부를 상세와 신규 복제 시점에 확인한다. 기존 공개 글과 이미 생성한 개인 여행은 보존한다.
- 검색 목록과 상세의 왕복, 찜 해제 후 빈 목록, 추천에서 새로 찜한 장소 제외, 만료 및 정상 코스 비교, 챌린지 참여·취소까지 격리된 환경에서 확인했다. 진행률이나 달성 판정은 추가하지 않았다.
- 새 DB 설치와 재적재, 회귀 시나리오 및 환경은 [검증 기록](validation.md)에 남겼다. 비용이 발생할 수 있는 외부 API는 이번 검증에서 호출하지 않았다.

## 2026-12-15 · 12/18 계획의 화면과 커뮤니티 검증

- 이용 불가 관광지를 연결한 후기에서 상세 링크를 숨긴다. 제목·본문·공개 범위만 수정할 때 원래 연결은 유지하고 새로 만료된 장소를 연결하는 요청은 거부한다. 게시글 `destination_id`의 null 처리 변경은 [API 계약](api-contract.md)에 기록했다.
- 좋아요, 팔로우, 참여, 코스 복제에 대한 OPTIONS 요청의 서버 오류를 수정했다. 공통 모델과 마이그레이션은 그대로다.
- 글 목록의 조건을 상세·수정·취소·삭제 이후에도 보존한다. 마지막 페이지를 삭제하면 유효한 첫 페이지로 복귀한다. 공유 코스 검색 초기화는 코스 목록에 남는다.
- 두 계정의 후기 공개 범위 검증과 홈 검색 반응형 검사를 통과했다. 병합 후 최종 빌드와 화면을 다시 확인한다.

## 2026-12-15 · 12/19 개발 보완

- 신규 지정 과제가 없는 보완 기간에 요구사항의 P0 분석 두 건을 구현했다. 여행 상세에서 시간·동선 분석을, 마이페이지 및 탐색 메뉴에서 여행 취향 분석을 연다.
- 계획과 실제 기록을 분리했다. 실제 경로가 없으면 이동 시간·거리를 추정하지 않는다. 취향은 현재 조회 가능한 관광지의 유형별 방문과 찜을 각각 집계한다.
- 도시명 검색으로 주소가 없는 관광지도 찾는다. 공통 모델, 마이그레이션, 추천 가중치, 챌린지 판정은 변경하지 않았다. [API 계약](api-contract.md) 및 [검증 기록](validation.md)을 참고한다.


## 2026-12-21 · 관광지 유형 편중 및 추가 수집 가능 여부 확인

- 사용자 요청으로 JSON 및 개발 DB를 읽기 전용으로 집계했다. 국내 697곳은 CULTURE 446곳, ATTRACTION 251곳이며 LEISURE는 없다. 대전은 CULTURE 19곳, ATTRACTION 11곳이다.
- 제시된 화면의 12개 장소는 대전 관광지 PK 오름차순 첫 12개와 일치한다. assistant/proposals.py의 generation_context는 필수·선호 장소를 우선하고 PK 순서로 최대 18곳을 선택한다. 기본 대전 후보 18곳은 CULTURE 13곳과 ATTRACTION 5곳이다. AI에는 장소 이름·유형이 아닌 참조와 도시 슬롯 등만 전달된다.
- 설정된 TourAPI 키로 대전 ATTRACTION 및 LEISURE 첫 페이지를 각 1회 실제 조회했다. 공급원 전체 수량은 각각 131건, 24건이며 검사한 100건, 24건은 기존 정규화 검사를 통과했다. 실제 추가 수량은 기존 데이터와 이름·주소·좌표 중복 확인 후 결정해야 한다. 키와 원문 응답은 저장하지 않았다.
- 최신 일정 후보의 승인 불가 사유는 BUDGET_UNVERIFIED다. 이번 확인에서는 DB·fixture 및 AI 코드를 변경하지 않았다.

## 2026-12-21 · 전국·해외 관광지 및 음식점·공개 요금 보강

- 사용자 요청 범위는 국내 전국과 기존 해외 8개 도시다. 백업 후 feature/catalog-food-prices에서 진행했고 기존 사용자 변경과 .env 파일을 보존했다.
- 새 장소 6,801곳을 추가해 전체 7,515곳, 음식점 1,929곳을 제공한다. 국내 161곳·해외 8곳의 도시를 지원한다. 음식점 유형·메뉴·공개 가격·출처·조회일 화면과 가격 미확인 처리를 추가했다.
- Destination 0003 마이그레이션, 명시적 요금·메뉴 정책 및 반복 가능한 전국 수집·안전한 추가 명령을 구현했다. 기존 장소의 ID·수동 이름·찜·일정 외래 키는 유지했다. 원본 697곳 fixture는 변경하지 않았다.
- 전체 공개 요금 302곳 중 음식점은 2곳이다. 확인하지 못한 가격은 표시를 구분하며 여행 예산에 자동 합산하지 않는다. 해외 공식 식당 4곳의 미확인 좌표도 추정하지 않았다.
- AI 담당 코드의 변경은 generation_context 후보 선택에 한정했다. 필수 장소를 유지한 뒤 도시·유형을 순환해 음식점·야외·문화시설을 섞으며 기존 AI 전송 필드와 승인·예산 로직은 유지했다. 음식점 선호는 기존 공통 카테고리 계약으로 확장했다.
- Django 전체 299건(1건 건너뜀), 프론트 테스트 10건·빌드, 새 DB 보강 fixture 두 번 적재·FK, 실제 API 조회 및 시스템·마이그레이션 검사를 확인했다. 상세 증빙은 validation.md 및 수집 manifest에 기록했다. 커밋·push·MR은 진행하지 않았다.

## 2026-12-21 · 관광지 사진·소개문

- 사용자 승인 순서에 따라 국내 30곳 시범 → 화면 검증 → 전국 확대를 수행했다. 별도 DestinationContent와 0004 마이그레이션, 사진·소개문 API 필드, 목록/상세 및 누락·이미지 오류 기본 화면을 추가했다.
- 현재 사진은 국내 161개 도시 4,753곳, 소개문은 997곳이다. TourAPI 소개문 조회의 호출 한도(HTTP 429/표준 한도 오류)로 나머지는 대기 중이다. 이미 완료한 자료를 건너뛰는 재개 명령과 즉시 중단·진행 보존 회귀를 구현했다.
- Type1·Type3만 승인하며 사진별 출처·이용조건·원본 링크를 표시한다. Type3는 자르지 않는다. 소개문은 원문 개요를 안전한 텍스트로 표시한다. 저장된 콘텐츠 조회에서 외부 API를 호출하지 않고 AI 전송·추천 계산 권한은 열지 않았다.
- 전체 Django 308건(1건 건너뜀), 프론트 10건과 빌드, 새 DB 콘텐츠 두 번 적재·FK, 기존 장소/도시 보존 및 실제 사진 로딩·출처 화면을 확인했다. 데이터와 한도 상태는 destination_content.manifest.json에 기록했다. 커밋·push·MR은 수행하지 않았다.
