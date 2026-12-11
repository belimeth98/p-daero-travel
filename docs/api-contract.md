# API 계약

## 내부 REST API

기본 경로는 `/api/v1/`이며 끝에 슬래시를 사용한다. UI는 같은 origin의 Axios 클라이언트로 요청하고 Vite 개발 서버는 `/api`를 Django로 전달한다.

- `GET /api/v1/auth/csrf/`는 200과 `csrftoken` 쿠키를 반환한다. Axios가 이후 같은 origin 요청에 쿠키를 읽어 `X-CSRFToken` 헤더를 설정한다.
- 보호 API의 미인증·비활성 계정은 401을 반환한다. 인증된 요청의 CSRF 누락과 권한 거부는 403에서 `CSRF_FAILED`, `PERMISSION_DENIED`로 구분한다. 향후 비회원 로그인·가입 POST에도 Django CSRF 검사를 명시적으로 적용한다.
- 공통 오류는 `error.code`, `error.message`, `error.fields`, `error.retryable`, `request_id`를 포함한다. 성공 응답 형태는 각 리소스 명세를 따른다.

[내부 REST API 명세](https://app.notion.com/p/433d8af2d4a28167854bc2034cc84926)

## 외부 Adapter DTO v1.2

기준 코드는 `backend/common/dto.py`이며, [JSON Schema](schemas.json)는 제공된 v1.2 산출물이다. 기존 DTO의 Pydantic 검증은 그대로 적용한다.

- `ApiResultDTO[T]`는 Adapter 결과에 사용한다. 성공은 `data`, 실패는 `error`를 담으며 정상적인 빈 목록도 성공이다. `ErrorDTO`와 내부 REST 오류 형식은 각각 해당 경계에서 사용한다.
- 요청 결과는 `VerificationStatus`, 도시·수단 지원은 `SupportStatus`, 저장 이동 구간은 `SegmentStatus`를 사용한다. 대중교통 요청에 도보만 반환되면 `WALK_ONLY`다.
- 거리 m, 시간 초, 시각은 시간대 포함, 금액은 Decimal의 JSON 문자열을 사용한다. 미확인 운임은 `null`이며 확인된 0원은 `"0"`이다. 시외버스 `route_ref`와 개별편 `service_ref`는 별도 필드다.
- Adapter가 응답을 DTO로 정규화한 뒤 서비스가 목적별 권한을 확인한다. 공급원 등록 시 허용 필드를 지정하지 않으면 영구 저장, 임시 캐시, 표시, 계산·추천, AI 전달 모두 거부된다. 캐시에는 해당 필드와 양수 TTL이 모두 허용되어야 한다.
- 공급원 원본 및 제한된 파생값은 영구 보관하지 않는다. 브라우저로는 정책이 허용한 필드만 전달한다.

[외부 API 명세](https://app.notion.com/p/423d8af2d4a28061870fea8ae71733b1) · [Notion DTO 계약 §13](https://app.notion.com/p/42bd8af2d4a28020856edd5ed4063e7a) · [API 데이터 이용 및 저장 정책](https://app.notion.com/p/432d8af2d4a2801a8578cfbe2b274ca2)
