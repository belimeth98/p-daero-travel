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

## 2026-12-11 · 프로젝트 상태 점검 및 여행 설정 연동 (FR-ACC-005)

- 시작 시 `feature/accounts`는 `42bf728`에서 로컬에 기록된 `origin/master`와 같고 작업 트리는 깨끗했다. 로컬 `master`는 `origin/master`보다 14커밋 뒤였다. Vue 빌드, Django 시스템 검사, 마이그레이션 파일 검사, Django 테스트 124건을 통과했다.
- 로컬 개발 DB에서 대기 중이던 `destinations.0001_initial`, `accounts.0002_travel_profile`, `destinations.0002_destination_favorite`를 적용하고 `fixtures/regions.json`으로 사용 가능한 국가 9개·통화 9개(KRW 포함)를 불러왔다.
- 마이페이지의 왼쪽 여행 설정 메뉴와 시안의 기본 정보 아래 카드에 여행 취향 8개 항목을 연결했다. 국가·통화 목록은 기준 데이터 API에서 가져오고, 예산과 연비는 Decimal 문자열로 전송한다. 변경한 항목만 저장하고 취소하면 마지막 조회·저장 값으로 돌아간다.
- 인메모리 SQLite와 합성 계정으로 미설정 기본값, 8개 항목 저장·재조회, 출발 국가·예산 비우기, 연비 오류, 취소, 다른 탭에서 수정한 항목 보존, 세션 만료 후 로그인 이동을 검증했다.
- 추천 커밋 메시지 `feat(frontend): 마이페이지 여행 취향 조회와 수정 [FR-ACC-005]`

## 2026-12-11 · 프론트엔드 회원 탈퇴 연동 (FR-ACC-006)

- 마이페이지의 계정 정보 패널에 회원 탈퇴를 추가했다. 확인창에서 계정 비활성화와 이용 종료를 안내하며, 현재 비밀번호와 명시적 동의를 받는다.
- CSRF 쿠키를 발급받고 `POST /api/v1/accounts/me/deactivation/`을 호출한다. 성공하면 계정 상태를 비우고 홈에서 완료를 안내한다. 잘못된 비밀번호는 입력란에 표시하며 세션이 만료되면 로그인 화면으로 이동한다.
- `npm run build`, `git diff --check`, `python manage.py test tests.test_deactivation` 9건을 통과했다. 인메모리 SQLite와 브라우저에서 동의 확인, 취소 후 입력 초기화, 비밀번호 오류(400), 성공(204) 후 홈 이동과 비회원 상태, 재로그인 차단(401)을 확인했다.
- 추천 커밋 메시지 `feat(frontend): 마이페이지 회원 탈퇴 연동 [FR-ACC-006]`

## 2026-12-11 · 계정 프론트엔드 통합 브라우저 점검 (FR-ACC-001~006)

- 인메모리 SQLite와 지역 기준 데이터를 적용한 로컬 테스트 환경에서 합성 계정 하나로 가입부터 탈퇴까지 이어서 확인했다. 중복 가입(400), 잘못된 비밀번호로 로그인(401), 비회원 마이페이지 진입과 로그인 후 복귀를 검증했다.
- 아이디 조회, 닉네임·이메일 저장과 새로고침 후 유지, 상단 닉네임 갱신을 확인했다. 여행 취향은 기본값 조회와 8개 항목 저장·재조회, 잘못된 연비(400), 취소 후 복원을 확인했다.
- 로그아웃(204), 새로고침 후 비회원 상태, 재로그인 후 저장된 여행 취향 유지를 확인했다. 회원 탈퇴는 동의 확인, 취소, 잘못된 비밀번호(400), 성공(204)과 홈 안내를 검증했다. 탈퇴 전에 별도로 로그인한 세션의 마이페이지 접근과 탈퇴 계정의 재로그인을 서버가 401로 거부했다.

## 2026-12-11 · 프로필 사진 업로드·교체

- `accounts.0003_user_avatar`로 선택형 `User.avatar` 필드를 추가했다. 내 정보 응답은 `avatar_url`을 포함하며, 사진을 등록하지 않은 회원은 `null`을 받아 기존 기본 아이콘을 표시할 수 있다.
- 본인 세션으로 `/api/v1/accounts/me/avatar/`에서 사진을 조회하거나, CSRF 토큰과 multipart `avatar` 파일로 교체한다. Pillow로 이미지 형식·바이트 크기·픽셀 수를 검증한 뒤 메타데이터를 제거하고 최대 512×512 PNG로 저장한다.
- 로컬 사진은 Git에서 제외한 `backend/media/avatars/`에 저장한다. 교체 시 새 파일의 DB 반영을 확인한 뒤 기존 파일을 지운다. DB 저장 실패나 동시 교체 충돌은 기존 사진을 보존한다.
- Pillow 13.0.0 환경에서 `pip check`, `python manage.py check`, `makemigrations --check --dry-run`, Django 테스트 132건(사진 테스트 8건 포함)이 통과했다. 임시 SQLite에서 기존 회원 마이그레이션과 기본값을 확인하고, 로컬 HTTP로 multipart 업로드·교체·PNG 조회를 검증했다.
- 프론트엔드는 사진 선택 후 `PUT`으로 업로드하고 응답의 `avatar_url`을 표시한다. URL이 `null`이면 기본 아이콘을 표시한다.

## 2026-12-11 · 마이페이지 프로필 사진 프론트엔드 연동

- 프로필 관리 시안에 맞춰 마이페이지 아바타의 오른쪽 아래에 카메라 버튼을 배치했다. 이미지가 없거나 불러오기에 실패하면 기본 아이콘을 표시한다.
- 파일을 선택하면 CSRF 쿠키를 발급받고 multipart의 `avatar` 필드로 사진을 업로드한다. 5 MiB를 초과하면 화면에서 안내한다. 등록·교체 후 `avatar_url`을 즉시 갱신하고, 요청에 실패하면 기존 사진과 함께 오류를 표시한다.
- 개발 DB에 기존 `accounts.0003_user_avatar` 마이그레이션을 적용했다. `npm run build`, `python manage.py test tests.test_avatar tests.test_me` 18건, 프론트엔드 요청 순서·파일 필드·URL 갱신·실패 시 기존 사진 유지와 세션 만료 확인을 통과했다. 브라우저의 파일 선택과 화면 표시 검증은 미실행이다.
- 추천 커밋 메시지 `feat(frontend): 마이페이지 프로필 사진 업로드와 교체 연동`
