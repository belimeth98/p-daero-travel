# P대로 작업 안내

- Python 3.11, Django 5.2, DRF, SQLite와 Vue 3, Vite를 사용한다. Django 세션 인증과 CSRF를 기본으로 적용한다.
- 모델 및 API는 [로컬 설계 문서](docs/specifications/)와 [내부 REST API 명세](https://app.notion.com/p/433d8af2d4a28167854bc2034cc84926)를 따른다. 외부 데이터에는 [DTO 계약](docs/api-contract.md)과 [API 데이터 이용 및 저장 정책](https://app.notion.com/p/432d8af2d4a2801a8578cfbe2b274ca2)을 적용한다. 설계와 최신 확정 정책의 차이는 진행 문서에 기록한다.
- 기본 통합 브랜치는 `master`다. `master`에서 `feature/*` 등 단기 브랜치를 만들고 `master`를 대상으로 MR을 연다. 공통 모델·마이그레이션·DTO·API 계약의 변경 이유와 영향을 먼저 공유한다. 팀원 담당 코드는 협의하고 수정한다. 원격 push, MR 생성, 병합은 명시적으로 요청받았을 때 진행한다.
- 기능 하나가 완료되면 관련 로컬 검증과 변경 범위를 확인한다. 커밋할 시점에 실행한 검증 결과와 추천 커밋 메시지를 사용자에게 함께 알린다. 커밋은 사용자가 직접 하거나 명시적으로 요청할 때 진행한다.
- 일반 테스트는 합성 데이터로 실행한다. 실제 외부 Adapter를 구현할 때 해당 엔드포인트만 재호출해 필드·타입·누락값과 DTO 호환성을 확인하고, 미실행 사례는 [미검증으로 기록](docs/validation.md)한다.
- 제한되거나 권한이 미확인된 외부 응답·파생 데이터와 실제 키는 DB, 로그, fixture, Notion, Git에 보관하지 않는다. 사용 목적별로 ProviderPolicy를 적용한다. 서버 키는 `VITE_*`에 넣지 않는다.
- 작업과 실행 결과를 [진행 기록](docs/progress.md)에 누적한다. 실행 명령은 [README](README.md)를 참고한다.

## 주요 확인 명령

- `cd backend` 후 `python manage.py check`, `python manage.py makemigrations --check --dry-run`, `python manage.py migrate`, `python manage.py test`
- `cd frontend` 후 `npm ci`, `npm run build`
