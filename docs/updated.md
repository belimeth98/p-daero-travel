# 팀 공유 사항 (A 작업, 2026-12-21~22)

12/21 이후 A가 `feature/frontend-navigation`에서 바꾼 내용 중 팀원이 알아야 하는 것만 모았다. 작업 경과는 `docs/progress.md`, 검증 기록은 `docs/validation.md`를 본다. master에 병합하기 전에 아래 "공통 영역 변경"을 담당자와 확인한다.

## 1. 공통 영역 변경 (병합 전 확인)

### 모델·마이그레이션

| 앱 | 마이그레이션 | 내용 | 영향 |
| --- | --- | --- | --- |
| `assistant` | `0005_chat_session_consult_conditions` | `ChatSession`에 상담 조건·버전 필드 추가 | 기존 대화 기록은 그대로 유지된다. 새 필드는 기본값이 있다. |
| `records` | `0003_visit_time_optional` | `VisitRecord.visited_at`을 비워둘 수 있게 변경 | 방문 시각이 없는 기록이 생긴다. 시각·날짜를 쓰는 분석(`records/analysis.py`)은 날짜 필터가 없을 때만 시각 없는 방문을 포함한다. `docs/specifications/`의 모델 문서도 갱신했다. |

- 병합 후 `python manage.py migrate`를 실행한다. 개발 DB는 마이그레이션 전에 백업했고 무결성을 확인했다.

### API 계약 (`docs/api-contract.md` 반영분)

- `POST /api/v1/accounts/me/password/` 신설: 본인 세션 + CSRF, `current_password`·`new_password`. 성공 204, 현재 세션 유지·다른 기기 세션 종료. 잘못된 입력 400, 미인증 401, CSRF 403, 동시 변경 409.
- `GET /api/v1/users/{id}/`에 `avatar_url` 추가(없으면 `null`). 응답 키가 늘었으므로 이 응답의 키 집합을 고정해 검사하는 테스트를 쓰는 곳은 확인한다.
- `GET /api/v1/users/{id}/avatar/` 신설: **로그인 없이** 활성 계정의 프로필 사진(PNG)을 제공한다. 없으면 404. 본인용 `accounts/me/avatar/`는 그대로 본인에게만 제공한다.
- AI 일정 상담: 상담·조건·초안 API 추가, 메시지·초안 요청에 `purpose`(`GENERATE` 기본, `REPLAN`) 필드가 생겼다. `REPLAN`은 현재 시각 이후의 일정만 대상으로 한다.

### 결정이 필요한 것

- **프로필 사진 공개 안내**: 공개 범위는 2026-12-23에 비로그인 공개(현재 구현 유지)로 확정했다. 서비스·개인정보 안내나 업로드 화면에 공개 사실을 적을지는 정해야 한다.
- **이메일 비밀번호 재설정(분실 시)**: 메일 발송 설정이 없고 이메일이 선택 입력이라 적용하지 않았다. 필요하면 SMTP 설정과 이메일 필수화를 먼저 정한다.
- **삭제 대기 파일**: `frontend/src/components/TripGuide.vue`, `ProposalPlaces.vue`는 더 이상 쓰지 않는다. 팀 확인 후 삭제한다.

## 2. 프런트엔드 구조 변경

- 마이페이지: `/mypage`(프로필 관리), `/mypage/security`(계정 및 보안), `/mypage/travel-settings`(여행 설정), `/travel-analysis`(여행 취향 분석). 사이드바와 공통 스타일은 `components/MyPageLayout.vue`이다. 새 마이페이지 화면은 이것으로 감싼다.
- 커뮤니티 사이드바는 `components/CommunitySidebar.vue`로 통일했다. `AppSidebar`의 `community` 메뉴는 삭제했다.
- 여행 화면의 경로 표시는 `components/TripBreadcrumb.vue`를 쓴다.
- `AppIcon`에 `external` 아이콘을 추가했다.
- 공개 프로필 주소는 `/users/:id`로 유지했다(게시글·코스 작성자 링크가 쓴다).
- 여행 취향 분석은 여행 탐색 사이드바에서 빠졌다. `AnalysisView`는 여행별 분석(`/trips/:id/analysis`)과 같은 컴포넌트를 쓰므로 둘 다 확인한다.

## 3. 작업 규칙 (유지)

- 일반 테스트는 합성 데이터로 한다. 실제 키는 `backend/.env`에만 두고 `VITE_*`에 넣지 않는다.
- 카카오 로컬 검색 결과는 화면 표시용이다. DB·로그·GMS 전송에 저장하지 않는다.
- 로컬 확인 순서: `cd backend` → `python manage.py check`, `makemigrations --check --dry-run`, `migrate`, `test` / `cd frontend` → `npm ci`, `npm run build`, `node --test tests/*.test.js`.
- 공통 모델·마이그레이션·DTO·API 계약을 바꿀 때는 변경 이유와 영향을 먼저 공유한다.
- push, MR 생성, 병합은 요청이 있을 때만 한다.

## 4. 검증 현황 (2026-12-22)

- Django 430건(2건 건너뜀), Node 51건, 프런트 빌드 통과. `check`, `makemigrations --check` 이상 없음.
- 합성 데이터로 브라우저 점검(데스크톱). 실제 GMS는 합성 조건으로 일부만 호출했다.
- 미확인: 모바일 레이아웃, 이메일 변경·회원 탈퇴 대화상자, 교통편 모달의 구간 저장, 여행 중 일정 조정(`REPLAN`)의 실제 GMS 대화. `docs/validation.md`에 같은 항목을 둔다.
