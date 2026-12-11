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
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

터미널 2에서 프로젝트 루트를 기준으로 프론트엔드를 시작합니다.

```powershell
cd frontend
npm.cmd ci
npm.cmd run dev
```

브라우저에서 `http://127.0.0.1:5173/`을 열면 Vite가 `/api` 요청을 Django로 전달합니다. 백엔드 설정이 필요하면 `backend/.env.example`을 `backend/.env`로 복사해 사용합니다. 키 없는 초기 실행이 가능합니다. `DJANGO_DEBUG=0`인 환경에서는 `DJANGO_SECRET_KEY`와 서비스 호스트를 설정합니다.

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

test
