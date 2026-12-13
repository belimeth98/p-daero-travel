# 진행 기록

## 2026-12-11 · 프로젝트 초기 세팅

### 변경 사항

| 범위 | 적용 내용 | 요구사항 |
| --- | --- | --- |
| 백엔드 | `backend/config/`와 7개 앱 등록. `accounts.User`와 초기 마이그레이션, SQLite, DRF, 세션·CSRF·오류 처리 적용. | ACC-001~003 공통 기반, F1304 기반 |
| 프론트엔드 | `frontend/`에 Vue, Vite, Vue Router, Pinia, Axios, Bootstrap 설치. 홈 진입점과 Django 개발 프록시 구성. | NF1304 기반 |
| 외부 연동 | DTO v1.2 소스와 `docs/schemas.json` 배치, 기존 합성 테스트 이동. `backend/integrations/`에 Adapter 인터페이스, 등록 구조, 기본 차단 정책 추가. | F1302 기반 |
| 설정 및 협업 | `.gitignore`, `.gitlab-ci.yml`, 환경변수 예시, `AGENTS.md`, README와 API 문서 정리. | NF1301·NF1302 기반 |

### 실행한 명령과 결과

Python 3.11.7, Django 5.2.20, DRF 3.18.3, Pydantic 2.14.4, Node.js 24.18.0, npm 11.16.0 환경에서 확인했다.

| 명령 또는 점검 | 결과 |
| --- | --- |
| `python -m venv backend/.venv`, `pip install -r requirements.txt` | 가상환경 및 백엔드 의존성 설치 |
| `python manage.py check` | 이슈 0건 |
| `python manage.py makemigrations accounts` | `accounts.0001_initial` 생성 |
| `python manage.py makemigrations --check --dry-run` | 누락된 마이그레이션 없음 |
| `python manage.py migrate --noinput` | 빈 SQLite에 프로젝트·Django 기본 마이그레이션 적용 |
| `python manage.py test -v 2` | 24/24 통과. DTO 14, API·세션·CSRF 7, 공급원 정책 3 |
| `npm install`, `npm ci`, `npm run build` | lockfile 생성, 깨끗한 설치와 Vite 빌드 성공 |
| Django `runserver 127.0.0.1:8000 --noreload`, Vite `127.0.0.1:5173` | 홈 200. Django 직접 및 Vite 프록시를 통한 CSRF 엔드포인트 200과 CSRF 쿠키 발급 확인 |
| DTO 참조 ZIP 대조, `git check-ignore`, `git ls-files` | DTO와 스키마는 배포본과 바이트 단위로 일치. 실제 환경변수 파일·가상환경·빌드 산출물·로컬 DB·실호출 보고서 경로 제외 확인 |

### 확인한 차이와 처리

- 로컬 `master` 및 `origin/master`가 같은 초기 커밋을 가리켰고 `main`이 없었다. 초기 커밋을 기반으로 로컬 `feature/project-init`을 만들었다. GitLab 기본 브랜치 및 보호 설정은 팀에서 확정한다.
- 첫 Git 검사와 브랜치 생성에 폴더 및 `.git` 쓰기 권한이 필요했다. 해당 경로의 세션 권한을 적용한 뒤 브랜치를 생성하고 상태를 확인했다.
- 기존 국내 스모크의 DTO에는 중첩 참조 객체와 이전 운임·유가 필드명이 있다. [검증 기록](validation.md)에 차이를 남겼다. Adapter 구현 기준으로 Notion §13과 ZIP의 v1.2를 사용한다.
- 과거 원본 JSON을 보관했다는 Notion 기록은 당시 테스트 방식이다. 현재 작업에서는 담당자가 확인한 원본 미보관 상태를 적용했다. Notion 기록을 참고했고 이번 단계에 외부 공급원 실호출은 0건이다.
- 업스트림 호출 없는 로컬 검증만 실행했다. 공급원별 사용 권한, 실제 응답 호환성, 도메인 fixture 로드, GitLab에서의 CI 실행은 미검증이다.

### 다음 단계

회원가입·로그인과 여행 핵심 모델 및 CRUD를 명세와 맞춰 진행한다. 국내 Adapter를 구현할 때 해당 엔드포인트별로 필요한 호출만 재현하고, 응답 구조와 DTO 매핑 결과를 검증 문서에 기록한다.


## 2026-12-11 · Git 협업 기준 확인

- 사용자 안내에 따라 팀 통합 브랜치와 MR 대상을 `master`로 확정했다. README와 AGENTS.md에 반영했다.
- 초기 세팅은 로컬 `feature/project-init`에서 작업 중이다. 로컬 원격 추적 정보의 기본 브랜치는 `origin/master`다. GitLab 서버의 현재 기본 브랜치와 보호 설정은 이 세션에서 인증이 되지 않아 확인하지 못했다.

## 2026-12-11 · 팀원 B 지역 마스터

- `feature/destinations-master`에서 지역 모델 4개, 독립 migration, 국가·통화 fixture, 공개 조회 API를 구현했다.
- 기존 24개와 신규 21개 테스트 총 45개 통과. 빈 DB migration 순서 두 가지, fixture 재로드, Vue 빌드 및 HTTP 프록시를 확인했다.
- A의 TravelProfile 연결과 KRW 선행 로드 조건, 변경 파일, 명령과 후속 작업은 [B 작업 기록](progress-b.md)에 정리했다.


## 2026-12-11 · B 작업 재점검

- 전체 45개 테스트·Vue 빌드·migration 일치·패키지 호환성을 재검증했다.
- README에 초기 fixture 로드 명령과 Python 3.11/TravelProfile 데이터 선행 조건을 보완했다.
- 현재 체크아웃에 `.gitlab-ci.yml`이 없음을 확인했다. 잔여 작업과 기능 브랜치 push 방법은 [B 작업 기록](progress-b.md)에 추가했다.


## 2026-12-11 · 로컬 검증과 기능별 커밋

- `.gitlab-ci.yml` 제거 커밋(`5fb4fb8`)을 확인했다. Django 검사·테스트와 Vue 빌드는 작업자가 로컬에서 실행한다.
- 기능 단위로 검증한 후 커밋 시점과 추천 메시지를 사용자에게 공유하는 규칙을 AGENTS.md에 추가했다.

## 2026-12-11 · 회원가입 (FR-ACC-001)

- 로컬 `master`에 초기 세팅이 없어 `feature/project-init`을 기반으로 `feature/FR-ACC-001-signup`에서 작업했다.
- `backend/accounts/`에 `POST /api/v1/auth/signup/`과 가입 Serializer를 추가했다. Django 비밀번호 정책과 해싱을 재사용하고 비회원 CSRF를 검사한다. `frontend/src/`에 회원가입 폼과 Axios 호출, 홈 진입 링크를 추가했다. 전용 글꼴 파일이 없어 설치된 글꼴과 시스템 글꼴로 대체한다.
- Vite 문자열 프록시 설정은 요청의 Host를 대상 호스트로 바꿔 정상 Origin의 가입 POST도 403으로 반환했다. `frontend/vite.config.js`에서 브라우저가 사용한 Host를 유지하도록 설정하고, 정상 Origin 허용 및 외부 Origin 차단을 다시 검증했다.
- `python manage.py check` 이슈 0건. `python manage.py makemigrations --check --dry-run` 변경 0건. `python manage.py test` 35/35 통과(회원가입 11건 포함). `npm run build` 성공.
- 빈 임시 SQLite에 `migrate` 후 Vite·Django 로컬 서버로 `/signup` 및 가입 API를 HTTP 점검했다. CSRF 헤더 누락·다른 Origin은 403, 약한 비밀번호·중복 아이디는 400, 정상 가입은 201을 확인했다. 브라우저가 로컬 서버에 연결되지 않아 화면 클릭과 렌더링 검증은 남아 있다.
- 추천 커밋 메시지 `feat(accounts): 회원가입 구현 [FR-ACC-001]`

## 2026-12-11 · 로그인 (FR-ACC-002)

- 로컬 `master`에 초기 세팅이 없어 커밋된 회원가입 브랜치에서 `feature/FR-ACC-002-login`을 분기했다.
- `backend/accounts/`에 `POST /api/v1/auth/login/`을 구현했다. Django 인증을 통해 활성 사용자의 아이디와 비밀번호를 확인하고, 성공 시 `id`, `username`, `nickname`과 세션·갱신된 CSRF 쿠키를 반환한다. 잘못된 자격 증명과 비활성 계정에는 동일한 401을 반환한다.
- `python manage.py check` 이슈 0건, `python manage.py makemigrations --check --dry-run` 변경 0건, `python manage.py test -v 2` 44/44 통과(로그인 9건 포함).
- 빈 임시 SQLite에 마이그레이션을 적용하고 Django에 HTTP 요청을 보내 로그인 200, 잘못된 비밀번호 401, CSRF 누락·이전 토큰 403, 기존 로그인 세션 409와 쿠키 갱신을 확인했다.
- 프론트엔드 연동 시 로그인 폼에서 CSRF 쿠키를 받은 뒤 로그인 API를 호출하고, 이후 쓰기 요청은 갱신된 CSRF 쿠키를 사용한다. 상세 계약은 [API 계약](api-contract.md)에 기록했다.
- 추천 커밋 메시지 `feat(accounts): 로그인 구현 [FR-ACC-002]`

## 2026-12-11 · 로그아웃 (FR-ACC-003)

- `POST /api/v1/auth/logout/`을 구현했다. 인증과 CSRF 검사를 통과하면 현재 Django 세션을 종료하고 세션 쿠키를 만료 처리한 뒤 본문 없는 204를 반환한다.
- `python manage.py check` 이슈 0건, `python manage.py makemigrations --check --dry-run` 변경 0건, `python manage.py test -v 2` 50/50 통과(로그아웃 6건 포함). 로그아웃 후 기존 세션의 접근 차단, 다른 기기 세션 유지, 만료·미인증 세션과 CSRF 실패를 검증했다.
- 빈 임시 SQLite에 마이그레이션을 적용하고 실제 HTTP로 로그인과 로그아웃을 요청했다. CSRF 누락 403, 로그아웃 204와 쿠키 만료, 로그아웃 재요청 및 폐기한 세션 쿠키 재사용 시 401을 확인했다.
- 화면에서 연동할 때는 로그아웃 버튼으로 최신 CSRF 토큰과 함께 이 API를 호출하고, 204 응답 뒤 프론트엔드의 로그인 상태를 비운다.

## 2026-12-11 · 내 정보 조회·수정 (FR-ACC-004)

- `GET /api/v1/accounts/me/`는 로그인한 사용자의 `id`, `username`, `nickname`, `email`을 반환한다. `PATCH`는 닉네임과 이메일만 허용하며 전달된 필드만 저장한다. 이메일을 비울 때는 빈 문자열을 사용한다.
- `python manage.py check` 이슈 0건, `python manage.py makemigrations --check --dry-run` 변경 0건, `python manage.py test -v 2` 60/60 통과(내 정보 10건 포함). 본인 정보 범위, 잘못된 값·읽기 전용 필드·CSRF에 대한 거부, 기존 세션과 동시 변경 필드 보존을 검증했다.
- 빈 임시 SQLite로 마이그레이션을 적용한 뒤 실제 HTTP 요청으로 로그인 → 본인 조회 → 닉네임 수정·이메일 삭제 → 재조회 → 로그아웃을 확인했다. 다른 사용자 ID 전달, 수정 금지 필드 및 CSRF 누락도 검증했다.
- 프론트엔드에서 로그인 상태 확인이나 내 정보 화면을 연결할 때는 GET 응답을 사용하고, 수정 양식은 최신 CSRF 토큰과 변경한 필드를 PATCH로 보낸다.

## 2026-12-11 · master 병합 및 통합 오류 수정

- pull된 `master`(`ebcd177`)를 `feature/accounts`에 병합했다(`119ad02`). `backend/config/urls.py`에서 두 앱을 `/api/v1/` 아래에 등록해 계정 인증·내 정보와 관광지·찜·지역 API 경로를 함께 유지했다.
- 홈 화면의 중복 `<template>`을 제거하고 관광지·찜·회원가입 진입점을 한 화면에 배치했다.
- `collect_tourapi`는 관광지와 자연키 도시 참조만 출력한다. `load_tourapi_fixture`는 참조 도시가 없을 때만 생성하고, 기존 형식 fixture의 도시 레코드는 건너뛰어 도시 명칭·좌표·활성 상태를 보존한다. 관광지 로드에 실패하면 해당 로드에서 만든 신규 도시도 롤백한다.
- `manage.py check`와 `makemigrations --check --dry-run`, Django 테스트 101건, `npm run build`를 통과했다. 빈 임시 SQLite에 지역 fixture와 합성 관광지를 로드해 중복 방지, 기존 도시 상태 보존, 가입·로그인·내 정보·로그아웃과 관광지 조회를 확인했다.

## 2026-12-11 · 여행 취향 조회·수정 (FR-ACC-005)

- `GET/PATCH /api/v1/accounts/me/travel-profile/`을 구현했다. 본인 세션으로 조회·수정하고, 미설정 회원에게는 기본값을 반환한다. 첫 유효한 변경 요청이 있을 때만 1:1 프로필을 저장한다.
- B의 `Country`·`Currency` 마스터와 관광 유형 코드, 공통 교통수단·유종 Enum을 재사용했다. 입력에서 선택 불가 코드와 음수 예산·0 이하 연비를 거부하고, 선호 배열의 중복을 제거한다. 부분 수정은 전달된 필드만 저장한다.
- `accounts.0002_travel_profile`은 `accounts.0001_initial`과 `destinations.0001_initial`에 의존한다. 기존 회원 프로필의 일괄 생성은 필요하지 않다. 개발 DB에서 최초 저장 전 README 절차에 따라 지역 fixture를 로드한다.
- `python manage.py check` 및 `python manage.py makemigrations --check --dry-run`을 통과했다. `python manage.py test -v 2`에서 113/113 통과(여행 취향 12건 포함). 임시 SQLite에서 기존 회원 생성 → 마이그레이션 → 기본값 조회 → 지역 fixture 로드 → 부분 수정·재조회도 확인했다.
- 프론트 화면은 GET으로 값을 채우고 변경 필드와 최신 CSRF 토큰만 PATCH로 보낸다. 국가·통화 선택지는 기존 지역 마스터 API를 사용한다. 저장된 취향과 관광지 추천 점수의 연결은 추천 기능과 함께 검증한다.

## 2026-12-11 · 회원 탈퇴 (FR-ACC-006)

- `POST /api/v1/accounts/me/deactivation/`을 구현했다. 본인 세션과 CSRF, 현재 비밀번호, JSON의 명시적 탈퇴 확인값을 검증한다. 성공 시 계정을 비활성화하고 현재 세션을 종료한 뒤 본문 없는 204를 반환한다.
- 비밀번호 확인 중 다른 요청이 계정 상태나 인증 정보를 변경했다면 409를 반환한다. 계정 비활성화와 현재 DB 세션 종료는 한 트랜잭션에서 수행한다. 비활성 계정의 다른 세션과 이후 로그인은 인증 단계에서 거부된다.
- `python manage.py check` 및 `python manage.py makemigrations --check --dry-run`을 통과했다. `python manage.py test -v 2` 122/122 통과(탈퇴 9건 포함). 비밀번호 오류, 확인값과 CSRF, 다른 기기 접근·재로그인 차단, 연관 프로필 보존 및 세션 종료 실패 시 롤백을 검증했다.
- 임시 SQLite와 로컬 HTTP에서 두 세션으로 로그인한 뒤 탈퇴를 실행했다. 204와 현재 세션 쿠키 만료, 두 세션의 보호 API 접근 및 재로그인 401을 확인했다.
- 프론트엔드는 탈퇴 확인 화면에서 현재 비밀번호와 `confirm: true`를 최신 CSRF 토큰과 함께 보내고, 성공 시 화면의 인증 상태를 비운다. 탈퇴에 따른 연관 데이터 보존·삭제 세부 기준은 별도 확정이 필요하다.

## 2026-12-11 · 프론트엔드 로그인 연동 (FR-ACC-002)

- `feature/accounts`에서 작업했다. 상단 메뉴와 가입 완료 화면에서 `/login`으로 이동할 수 있다. 홈 시안에 맞춰 공통 헤더 오른쪽에 로그인과 회원가입을 배치했다.
- 로그인 요청 전에 CSRF 쿠키를 발급받는다. 로그인 성공 시 홈으로 이동해 상단 메뉴에 닉네임을 표시한다. 새로고침 시 `GET /api/v1/accounts/me/`로 세션을 확인하고, 이미 로그인한 사용자가 `/login`을 열면 현재 계정을 안내한다.
- `npm run build`를 통과했다. 임시 SQLite와 브라우저에서 가입 완료 → 로그인 → 홈 이동 → 새로고침 → 로그인 화면 재방문을 확인했다. 공백 아이디의 400 필드 오류와 잘못된 인증 정보의 401 안내도 확인했다.
- 디자인 가이드의 흰색 배경, 메인 회청색, 보조 청색, 연녹색 두 가지를 홈·공통 헤더·인증 화면에 적용했다. 버튼 글자는 대비를 위해 어두운 색을 사용했다. 브라우저에서 홈, 로그인, 회원가입의 배경과 버튼 색을 확인했고 `npm run build`와 `git diff --check`도 통과했다.
- 추천 커밋 메시지 `feat(frontend): 로그인 화면과 세션 연동 [FR-ACC-002]`

## 2026-12-11 · 프론트엔드 로그아웃 연동 (FR-ACC-003)

- 로그인 상태에서 상단 닉네임 옆에 로그아웃 버튼을 표시한다. CSRF 쿠키를 확인한 뒤 `POST /api/v1/auth/logout/`을 보내고, 성공(204) 또는 이미 종료된 세션(401)일 때 화면의 계정 상태를 비우고 홈으로 이동한다.
- 처리 중에는 버튼을 비활성화한다. 요청이 실패하면 로그인 상태를 유지하고 재시도 안내를 표시한다.
- `npm run build`와 `git diff --check`를 통과했다. 인메모리 SQLite와 합성 계정으로 브라우저에서 503 오류 안내 → 재시도 204 → 홈 이동 → 새로고침 후 비회원 상태를 확인했다. 로그아웃 전부터 열려 있던 다른 탭에서도 401 응답 후 비회원 상태로 전환되는 것을 확인했다.
- 추천 커밋 메시지 `feat(frontend): 로그아웃 버튼과 세션 종료 연동 [FR-ACC-003]`

## 2026-12-11 · 프론트엔드 마이페이지 내 정보 조회·수정 (FR-ACC-004)

- 상단 메뉴에 `/mypage`를 연결했다. 프로필 관리 와이어프레임의 사이드바, 프로필 카드, 기본 정보·계정 정보 패널을 적용했다. 저장한 여행지 메뉴는 기존 찜 목록으로 연결했다.
- `GET /api/v1/accounts/me/`로 아이디·닉네임·이메일을 조회한다. 저장할 때 CSRF 쿠키를 발급받고 편집한 필드만 `PATCH`로 보낸다. 이메일을 비워 저장할 수 있으며, 성공 응답의 닉네임은 상단 메뉴에도 반영된다.
- 비회원이 진입하거나 저장 도중 세션이 종료되면 로그인 화면으로 이동하고, 로그인 성공 후 마이페이지를 다시 연다. 취소하면 마지막 조회 또는 저장 값으로 돌아간다.
- `npm run build`, `git diff --check`, `python manage.py test tests.test_me` 10건을 통과했다. 인메모리 SQLite와 브라우저에서 비회원 진입 → 로그인 복귀, 두 필드 저장·새로고침, 상단 닉네임 갱신, 잘못된 닉네임 안내, 취소, 이메일 삭제와 세션 종료 후 저장을 확인했다.
- 추천 커밋 메시지 `feat(frontend): 마이페이지 내 정보 조회와 수정 [FR-ACC-004]`

## 2026-12-11 · 디자인 가이드·6개 와이어프레임 적용 및 B 추천 통합

- 사용자 요청으로 색상 5개/제목 세방고딕/본문 Pretendard/그라데이션 없는 배경과 6개 화면을 적용했다. 기존 인증/프로필 수정 흐름을 보존하고 라우트 이름 충돌을 수정했다.
- 여행 설정 API를 연결하고 본인 선호 관광 유형을 B 추천 점수에 반영했다. 전체 Django 테스트 124개, Vue 빌드, 빈 DB 양방향 migration 순서, 실계정 API를 사용하는 격리 브라우저 시나리오를 검증했다.
- 개발 DB의 누락된 accounts.0002를 적용했다. 실제 관광지 500개는 키 미설정으로 미완료이며, 여행/일정/지출 백엔드와 지도/공유 등은 연동 대기다.
- [화면별 구현·검증·미완료 범위](frontend-design.md), [B 상세 재점검과 push 준비](progress-b.md)를 참조한다. 이번 변경의 commit/push는 실행하지 않았다.

## 2026-12-13 · 여행 CRUD (12/12 계획 W1-04)

- A 담당 `Trip`·`TripCity`를 추가하고 B의 도시·통화 마스터를 참조한다. 새 여행에 방문 도시를 순서대로 저장한다. 출발 도시를 생략한 경우 한국을 기준으로 국내/해외를 구분한다. 공개 코스 출처 FK는 공유 코스 모델 도입 시 적용한다.
- `GET/POST /api/v1/trips/`와 `GET/PATCH/DELETE /api/v1/trips/{tid}/`를 구현했다. 세션 및 CSRF를 적용하고 타인 여행은 404를 반환한다. 수정·삭제는 버전이 일치할 때만 트랜잭션 안에서 실행한다.
- `city_ids`는 생성 입력 및 조회 응답에 사용한다. 생성 후 방문 도시 수정은 중첩 도시 API를 사용한다. 경로에 영향을 주는 여행 정보는 `routes_need_recalculation`을 표시한다.
- Django `check`, `makemigrations --check --dry-run`, 여행 CRUD 테스트 6건을 통과했다.

## 2026-12-13 · 복수 도시 여행 관리 (FR-TRP-010)

- 여행의 `cities` 하위 API에서 방문 도시 조회·추가·수정·삭제를 구현했다. 같은 도시를 재방문할 수 있으며 한 여행 안의 방문 순서는 중복할 수 없다. 여행에는 항상 방문 도시가 한 곳 이상 있어야 한다.
- 타인 여행 및 다른 여행의 도시 행 접근, 마지막 도시 삭제, 순서 중복 및 오래된 버전의 변경을 검증했다. 여행·도시 API 테스트 9건을 통과했다.

## 2026-12-13 · 여행 일정 CRUD 및 검증 (FR-TRP-005~009)

- 일정 목록은 일차로 필터링한다. 일정 작성·수정은 여행 기간, 일차별 표시 순서, 도시 관계 및 현지 시각을 확인한다. UTC 변환은 서머타임으로 사라진 시각을 거부하고, 중복 시각에는 UTC 오프셋 선택을 요구한다. 여행 기간을 수정하면 기존 일정을 검증하고 UTC를 재계산한다. 문제가 있으면 변경 전체를 롤백한다.
- 방문 완료·고정 일정의 내용 수정과 삭제에는 확인이 필요하다. 연결된 일정이 남아 있으면 방문 도시를 삭제하거나 교체할 수 없다. 여행 전체 삭제 시 하위 일정과 방문 도시는 함께 삭제된다.
- 일정 검증 API는 실제 UTC 시간 겹침을 보여 준다. 시각 미정, 확인하지 않은 영업시간과 이동시간을 경고로 반환한다. 경로 데이터가 들어오기 전에는 `routes_need_recalculation`으로 갱신 필요를 표시한다.
- Django `check`, `makemigrations --check --dry-run`, 여행·도시·일정 API 테스트 15건을 통과했다.

## 2026-12-13 · 관광지 일정 추가 (FR-DST-006)

- 일정 작성·수정에서 `destination_id`를 지원한다. 기존 관광지 목록 정책을 재사용해 유효한 저장 관광지만 선택할 수 있고, 관광지와 일정의 도시가 같아야 한다. 제목을 생략하면 저장이 허용된 관광지 이름을 사용한다.
- 합성 데이터로 일정 추가, 다른 도시·만료·미허용 공급원 거부, 정책 변경 후 기존 일정 수정을 검증했다. Django `check`, `makemigrations --check --dry-run`, 여행 관련 API 테스트 18건을 통과했다. 외부 API 재호출은 없었다.

## 2026-12-13 · 수동 국제선 일정 (FR-RTE-011) 및 W1-04 통합 검증

- `flights` API로 수동 국제선 일정과 항공 정보를 함께 등록·조회·수정·삭제한다. 항공편은 기본으로 고정된다. 출발·도착 도시의 현지 일차와 시각을 각각 UTC로 변환하고 실제 이동시간을 계산한다. 예상 비용은 입력한 통화에 보존한다.
- 일반 일정 조회에서 `flight_id`로 수동 항공 상세를 찾을 수 있다. 검증은 날짜변경선, 시각 역전·동일 시각, 타인·다른 여행 접근, 승인된 수정·삭제, 구간에 사용 중인 도시 변경을 포함한다.
- 개발 SQLite에 `trips.0001`~`0004`를 적용했다. Django `check`, `makemigrations --check --dry-run`, `migrate --check`, 전체 백엔드 테스트 148건을 통과했다. A 담당 백엔드 범위를 검증했으며 브라우저 연동은 미검증으로 남긴다.

## 2026-12-13 · 내 여행 목록과 여행 CRUD 프론트엔드 (FR-TRP-001~004)

- 내 여행의 목록, 제목·목적지 검색, 상태 필터와 상세를 실제 API에 연결했다. 여행 생성 화면을 재사용해 제목, 날짜, 인원, 예산, 통화와 상태를 수정할 수 있다. 삭제는 하위 데이터 삭제를 안내하고 확인을 받는다.
- 수정과 삭제는 읽어 온 계획 버전을 전송한다. 버전 충돌 시 최신 정보로 다시 불러올 수 있고, 보호 화면에서 로그인 후 원래 화면으로 돌아온다.
- `npm.cmd run build`, `python manage.py test tests.test_trips` 9건, `git diff --check`를 통과했다.

## 2026-12-13 · 복수 도시와 방문 순서 프론트엔드 (FR-TRP-010)

- 여행을 만들 때 방문 도시를 여러 곳 담고 순서를 조정할 수 있다. 선택한 출발 도시를 생성·수정에 함께 보낸다.
- 여행 상세에서 방문 도시와 현지 시간대를 확인하고 도시 추가·변경·순서 수정·삭제를 연결했다. 이미 사용 중인 순서와 마지막 도시 삭제를 확인하고, 연결된 일정으로 인해 삭제할 수 없는 경우 서버 안내를 표시한다.
- `npm.cmd run build`, `python manage.py test tests.test_trips` 9건, `git diff --check`를 통과했다.

## 2026-12-13 · 일정 작성·조회·수정·삭제 프론트엔드 (FR-TRP-005~008)

- 일정 화면의 일차·도시 필터와 상세 패널에 실제 일정 데이터를 연결했다. 방문 도시, 현지 시작·종료 일차와 시각, UTC 오프셋, 순서, 방문 상태, 메모와 고정 여부를 편집할 수 있다.
- 고정·방문 완료 일정의 보호 조건을 확인해 추가 동의를 받고, 저장·삭제 후 일정과 계획 버전, 이동 경로 재계산 상태를 갱신한다.
- `npm.cmd run build`, `python manage.py test tests.test_itineraries` 6건, `git diff --check`를 통과했다.

## 2026-12-13 · 일정 검증 결과 표시 (FR-TRP-009)

- 여행 상세의 일정 검증에서 백엔드가 판정한 실제 시각 겹침과 해당 일정 이름을 보여 준다. 시각 미정과 영업시간·이동시간 미확인도 결과에 표시한다.
- `npm.cmd run build`, `python manage.py test tests.test_itineraries` 6건, `git diff --check`를 통과했다.

## 2026-12-13 · 관광지 일정 추가 프론트엔드 (FR-DST-006)

- 탐색·추천에서 연결된 관광지 상세로 들어가 여행을 선택하면 관광지가 선택된 일정 양식을 연다. 대상 여행에 해당 방문 도시가 필요함을 안내한다.
- 일정 양식에서도 같은 도시의 기존 관광지 API를 검색해 연결할 수 있다. 같은 관광지를 다시 추가할 때 재방문 여부를 확인한다.
- `npm.cmd run build`, `python manage.py test tests.test_destination_itinerary` 3건, `git diff --check`를 통과했다.

## 2026-12-13 · 수동 국제선 프론트엔드와 W1-04 통합 검증 (FR-RTE-011)

- 일정 입력 양식에 수동 국제선 모드를 연결했다. 출발·도착 공항과 현지 일차·시각, 항공편명, 예상 비용·통화를 입력할 수 있다. 일정 상세에 서버가 반환한 실제 이동시간을 표시한다.
- 일반 일정 ID와 항공 정보 ID를 구분해 수정·삭제 요청을 보낸다. 새 국제선은 고정이 기본이며 기존 고정 일정의 수정·삭제 시 동의를 받는다.
- `npm.cmd run build`, Django 시스템·마이그레이션 검사, 전체 Django 테스트 148건, 프론트엔드 Axios 요청 검사와 컴파일한 Vue 양식·일정 저장 상태 검사를 통과했다. 현 개발 DB의 활성 도시와 공급 정책을 충족하는 관광지는 각각 0건이다. 브라우저에서 실제 DB를 이용한 저장 흐름은 미검증으로 기록한다.

## 2026-12-13 · 새 여행에 마이페이지 기본 통화 적용 (FR-ACC-005, FR-TRP-001)

- 새 여행 양식에 로그인한 회원의 여행 프로필 통화를 처음 선택값으로 채운다. 사용자가 바꾼 통화는 해당 여행에 저장되고, 기존 여행 편집은 여행에 저장된 통화로 시작한다.
- 프로필 통화가 현재 선택 목록에 없으면 선택 가능한 `KRW`를 사용한다. `KRW`도 없으면 통화를 직접 선택하도록 안내한다.
- `npm.cmd run build`, Django 여행 프로필·여행 API 테스트 21건, `git diff --check`를 통과했다. 합성 API 응답과 컴파일한 Vue 양식으로 기본값 선택, 수동 변경 후 여행 생성 요청, 비활성 통화 대체, 기존 여행 편집 및 세션 만료 처리를 확인했다.

## 2026-12-13 · 현재 구현 통합 테스트

- `feature/trips`의 작업 트리를 기준으로 Django `check`, `makemigrations --check --dry-run`, `migrate --check`, 전체 테스트 148건을 통과했다. `npm.cmd ci --offline --cache .npm-cache --no-audit --no-fund`와 `npm.cmd run build`도 통과했다.
- 빈 임시 SQLite에 전체 마이그레이션과 지역 fixture 18개 행을 적용하고 합성 도시 3곳과 관광지 3곳을 넣었다. Vite를 경유한 HTTP 응답 69건에서 회원가입·로그인·로그아웃·탈퇴, CSRF, 계정과 여행 취향 저장, 관광지 검색·찜·추천, 여행과 방문 도시 관리, 일정 CRUD·겹침 검증·관광지 연결, 수동 국제선 CRUD를 확인했다. 타인 여행 접근, 이전 계획 버전, 보호 일정 변경에 대한 거부도 확인했다.
- 컴파일한 Vue 여행 양식에서는 프로필 통화 기본값, 사용자가 선택한 통화의 저장 요청, 기존 여행 통화 유지, 비활성 통화 대체, 세션 만료 처리를 검증했다. 브라우저 도구는 로컬 서버 연결에서 시간 초과되어 화면 렌더링과 클릭 흐름을 확인하지 못했다.
- 개발 DB에는 활성 도시와 노출 가능한 관광지가 각각 0개다. `check_destination_data --minimum 500`은 유효 관광지 0개로 기준을 충족하지 못했다. 외부 공급원 실호출과 지출·지도·공유·커뮤니티·교통 자동검색 등 연동 대기 기능은 미검증이다.
