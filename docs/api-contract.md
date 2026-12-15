# API 계약

## 내부 REST API

기본 경로는 `/api/v1/`이며 끝에 슬래시를 사용한다. UI는 같은 origin의 Axios 클라이언트로 요청하고 Vite 개발 서버는 `/api`를 Django로 전달한다.

- `GET /api/v1/auth/csrf/`는 200과 `csrftoken` 쿠키를 반환한다. Axios가 이후 같은 origin 요청에 쿠키를 읽어 `X-CSRFToken` 헤더를 설정한다.
- 보호 API의 미인증·비활성 계정은 401을 반환한다. 인증된 요청의 CSRF 누락과 권한 거부는 403에서 `CSRF_FAILED`, `PERMISSION_DENIED`로 구분한다. 회원가입과 로그인 POST는 비회원에게도 Django CSRF 검사를 적용한다.
- `POST /api/v1/auth/signup/` (FR-ACC-001)은 `username`, `password`, `nickname`과 선택 항목 `email`을 받는다. 성공 시 201과 `id`, `username`, `nickname`을 반환한다. 가입 후 세션은 비회원 상태로 유지된다. 중복 아이디와 잘못된 입력은 400, CSRF 누락은 403, 활성 세션에서 가입을 요청하면 409를 반환한다.
- `POST /api/v1/auth/login/` (FR-ACC-002)은 `username`, `password`를 받는다. 성공 시 200과 `id`, `username`, `nickname`을 반환하고 Django 세션 쿠키와 갱신된 CSRF 쿠키를 발급한다. 프론트엔드는 로그인 전 CSRF 쿠키를 받고, 로그인 후 쓰기 요청에는 최신 쿠키의 토큰을 사용한다. 필수 입력 누락은 400, 잘못된 인증 정보·비활성 계정은 동일한 401, CSRF 실패는 403, 이미 로그인한 요청은 409를 반환한다.
- `POST /api/v1/auth/logout/` (FR-ACC-003)은 활성 세션과 최신 `X-CSRFToken` 헤더를 사용한다. 본문 없이 호출하며, 성공 시 현재 서버 세션과 세션 쿠키를 폐기하고 본문 없는 204를 반환한다. 미인증·만료·종료된 세션은 401, 인증된 요청의 CSRF 실패는 403을 반환한다.
- `GET /api/v1/accounts/me/` (FR-ACC-004)은 현재 세션 사용자의 `id`, `username`, `nickname`, `email`, `avatar_url`을 반환한다. 사진이 없으면 `avatar_url`은 `null`이다. `PATCH`는 `nickname`과 `email` 중 전달된 필드만 수정하고 같은 형식의 200 응답을 반환한다. 이메일을 지우려면 빈 문자열을 보낸다. 허용되지 않은 필드나 잘못된 값은 400, 미인증·비활성 계정은 401, PATCH의 CSRF 실패는 403을 반환한다.
- `GET/PATCH /api/v1/accounts/me/travel-profile/` (FR-ACC-005)은 현재 세션 사용자의 여행 취향을 조회·부분 수정한다. 수정 필드는 `preferred_categories`, `preferred_modes`, `priority`, `departure_country_code`, `base_currency_code`, `default_budget`, `fuel_efficiency_km_per_l`, `fuel_type`이다. 관광 유형은 `ATTRACTION`, `CULTURE`, `LEISURE`이고, 교통수단과 유종은 공통 `Mode`, `FuelType` 코드를 사용한다. 선호 목록의 중복은 처음 나온 순서대로 제거한다. 우선순위는 `BALANCED`, `TIME`, `COST`, `COMFORT`다. 출발 국가는 선택 가능한 코드 또는 `null`이고 기준 통화는 선택 가능한 코드다. 기본값은 선호 목록 `[]`, `BALANCED`, 출발 국가·예산 `null`, 기준 통화 `KRW`, 연비 `"12.000"`, 유종 `GASOLINE`이다. 예산과 연비는 Decimal 문자열로 반환한다. 저장된 행이 없으면 GET은 기본값을 반환하고, 변경 필드가 있는 최초 유효한 PATCH에서 프로필을 저장한다. 기본 통화가 미등록 또는 비활성이고 다른 유효한 통화도 지정하지 않은 최초 저장은 503을 반환한다.
- `POST /api/v1/accounts/me/deactivation/` (FR-ACC-006)은 본인 세션과 최신 CSRF 토큰으로 현재 `password`와 JSON의 `confirm: true`를 받는다. 성공 시 계정을 비활성화하고 현재 세션을 종료하며 본문 없이 204를 반환한다. 비활성 계정의 기존 세션과 이후 로그인은 401로 거부된다. 잘못된 입력·비밀번호는 400, CSRF 실패는 403, 검증 도중 계정 상태나 비밀번호가 변경되면 409를 반환한다. 계정 비활성화가 현재 적용된 탈퇴 정책이며, 연관 데이터 보존·삭제 세부 기준은 별도 확정 사항이다.
- `PUT /api/v1/accounts/me/avatar/`는 본인 세션과 최신 CSRF 토큰으로 `multipart/form-data`의 `avatar` 파일을 받는다. 5 MiB 및 1,600만 픽셀 이하의 정지 JPEG·PNG·WebP를 받으며, 최대 512×512의 PNG로 저장한다. 성공 시 새 `avatar_url`이 포함된 내 정보와 200을 반환한다. 잘못된 파일·필드는 400, 미인증은 401, CSRF 실패는 403, 동시 교체 충돌은 409다. `GET`은 본인의 현재 사진을 반환하고 사진이 없으면 404를 반환한다. 화면은 `avatar_url`이 `null`이면 기본 아바타를 표시한다.
- 공통 오류는 `error.code`, `error.message`, `error.fields`, `error.retryable`, `request_id`를 포함한다. 성공 응답 형태는 각 리소스 명세를 따른다.

[내부 REST API 명세](https://app.notion.com/p/433d8af2d4a28167854bc2034cc84926)

### AI 대화

- `GET/POST /api/v1/ai/sessions/`는 본인의 활성 대화 세션을 페이지로 조회하거나 만든다. 생성 입력은 선택적인 `title`과 본인 여행의 `trip_id`다. `GET/PATCH /api/v1/ai/sessions/{sid}/`에서 조회하고 제목만 수정한다. 타인 또는 만료 세션은 404를 반환하며 여행을 삭제하면 기존 대화의 여행 연결이 해제된다.
- `GET /api/v1/ai/sessions/{sid}/messages/`는 메시지를 `sequence` 순으로 페이지 조회한다. `POST`는 `content`를 받고, 응답을 생성한 뒤 사용자·AI 메시지를 한 번에 저장해 201과 `user_message`, `assistant_message`를 반환한다. 동시 요청으로 대화가 바뀌면 409, 공급원 설정 누락·한도·인증 오류는 503, 타임아웃은 504, 기타 비정상 응답은 502다.
- Chat Completions의 기본 URL과 모델은 백엔드의 `LLM_BASE_URL`, `LLM_MODEL`로 설정한다. `LLM_API_KEY`를 우선하며 `GMS_API_KEY`는 설정한 HTTPS 호스트가 `gms.ssafy.io`일 때만 사용한다. 전송에는 최근 대화와 본인이 연결한 여행의 기간·인원만 사용하고, 요청·응답의 인증정보와 예약번호는 가림 처리한다. [Chat Completions 응답 명세](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create)

## 외부 Adapter DTO v1.2

기준 코드는 `backend/common/dto.py`이며, [JSON Schema](schemas.json)는 제공된 v1.2 산출물이다. 기존 DTO의 Pydantic 검증은 그대로 적용한다.

- `ApiResultDTO[T]`는 Adapter 결과에 사용한다. 성공은 `data`, 실패는 `error`를 담으며 정상적인 빈 목록도 성공이다. `ErrorDTO`와 내부 REST 오류 형식은 각각 해당 경계에서 사용한다.
- 요청 결과는 `VerificationStatus`, 도시·수단 지원은 `SupportStatus`, 저장 이동 구간은 `SegmentStatus`를 사용한다. 대중교통 요청에 도보만 반환되면 `WALK_ONLY`다.
- 거리 m, 시간 초, 시각은 시간대 포함, 금액은 Decimal의 JSON 문자열을 사용한다. 미확인 운임은 `null`이며 확인된 0원은 `"0"`이다. 시외버스 `route_ref`와 개별편 `service_ref`는 별도 필드다.
- Adapter가 응답을 DTO로 정규화한 뒤 서비스가 목적별 권한을 확인한다. 공급원 등록 시 허용 필드를 지정하지 않으면 영구 저장, 임시 캐시, 표시, 계산·추천, AI 전달 모두 거부된다. 캐시에는 해당 필드와 양수 TTL이 모두 허용되어야 한다.
- 공급원 원본 및 제한된 파생값은 영구 보관하지 않는다. 브라우저로는 정책이 허용한 필드만 전달한다.

[외부 API 명세](https://app.notion.com/p/423d8af2d4a28061870fea8ae71733b1) · [Notion DTO 계약 §13](https://app.notion.com/p/42bd8af2d4a28020856edd5ed4063e7a) · [API 데이터 이용 및 저장 정책](https://app.notion.com/p/432d8af2d4a2801a8578cfbe2b274ca2)

### 국내 교통 공급원 서비스

- `transport.domestic.DomesticTransport.search(provider, RouteQueryDTO)`는 공급원별 `ApiResultDTO[list[TransportOptionDTO]]`를 반환한다. 공급원 코드는 `KAKAO_MOBILITY`, `TMAP`, `ODSAY`, `TAGO_TRAIN`, `TAGO_EXPRESS_BUS`, `TAGO_INTERCITY_BUS`, `TAGO_DOMESTIC_FLIGHT`다. TAGO 정류장·공항의 `LocationDTO`는 `lookup(provider, StopQuery)`로 얻는다.
- `search_locations(LocalSearchQuery)`는 Kakao Local 키워드 또는 주소 검색을 교통 경로 입력의 `LocationDTO` 목록으로 반환한다. 공급원 ID와 좌표는 요청 중 사용하며, 영구 보관이나 캐시에 사용하지 않는다.
- 자동차 조회는 `manual_fuel_price`를 우선하고, 값이 없으면 오피넷의 유종별 전국 평균 단가를 조회한다. 확인된 통행료와 연료비의 통화가 같을 때 차량 1대 기준 `total_cost`를 반환한다. 전체 비용이 미확인이어도 확인된 항목은 유지한다.
- 이 서비스는 공급원별 조회와 비용 계산을 제공한다. 여행의 교통 후보 통합 비교 및 선택 REST API는 W2-04의 후속 범위다.

## B 지역·관광지 REST 연결

- 공개 GET: `countries/`, `countries/{code}/cities/`, `currencies/`, `cities/{id}/service-support/`, `destinations/`, `destinations/{id}/`.
- 관광지 목록 필터: `country_code`, `city_id`, `category`(ATTRACTION/CULTURE/LEISURE), `search`, `page`, `page_size`(최대 100). 결과는 count/next/previous/results 형태다. 국가·도시 범위 불일치와 미지원 필터는 거부한다.
- 로그인 필요: `PUT/DELETE destinations/{id}/favorite/`는 본문 없이 본인 세션으로 찜을 추가/삭제한다. PUT은 `{destination_id,is_favorite:true}`, DELETE는 204다. 동일 요청을 반복해도 중복 찜이 생기지 않는다. 세션 쓰기에는 CSRF가 필요하다.
- `GET accounts/me/favorites/`는 본인의 찜을 페이지로 반환한다. 공급원 정책/활성 조건을 만족하지 않는 관광지는 available=false, destination=null로 가린다.
- `GET destinations/recommendations/`는 목록 필터와 limit(최대 50)을 받으며 `{count,results}`를 반환한다. 본인의 TravelProfile 선호 유형 +3점과 같은 유형 찜 수를 합산하고 이미 찜한 장소를 제외한다. 각 결과는 score/reasons/personalized를 포함한다. 취향·찜이 없으면 검색 범위 내 기본 정렬을 사용하며 프로필을 새로 저장하지 않는다. 방문 이력은 아직 반영하지 않는다.
- 관광지 표시 필드는 승인된 카탈로그에서만 투영하며 attribution/source_url을 제공한다. 지역 서비스 지원은 실제 검증/정책이 연결되기 전 자동 조회 허용으로 간주하지 않는다. DTO v1.2 자체는 변경하지 않았다.
- 2026-12-14부터 TOURAPI 외에 KR_TOURIST_SITE(전국관광지정보표준데이터), KR_MUSEUM(전국박물관미술관정보표준데이터)도 허용한다. 표준데이터 external_id는 정규화한 이름과 주소의 SHA-256 앞 24자리로 만든 로컬 식별자다. 외부 API 요청에 사용하지 않는다. 찜·일정·후기 연결에는 기존과 같이 정수 id를 사용한다.

## 커뮤니티와 해외 어댑터 (2026-12-14)

| 경로 | 메서드 | 동작 |
| --- | --- | --- |
| `/api/v1/posts/` | GET, POST | 목록 조회, 글 작성 |
| `/api/v1/posts/{id}/` | GET, PATCH, DELETE | 글 상세, 수정, 삭제 |
| `/api/v1/posts/{id}/comments/` | GET, POST | 공개 글의 댓글 목록, 댓글 작성 |
| `/api/v1/posts/{id}/comments/{cid}/` | PATCH, DELETE | 해당 글에 속한 댓글 수정, 삭제 |

- 글은 `board_type`(REVIEW, KNOWHOW, FREE), `title`, `body`를 받는다. 선택 필드는 `visibility`(기본 PUBLIC, PRIVATE)와 후기용 `destination_id`다. 댓글은 `body`를 받는다. 작성자는 세션에서 결정한다. 쓰기에는 CSRF 토큰이 필요하고 수정·삭제는 작성자만 가능하다.
- 목록은 공개 글을 반환한다. 로그인 후 `mine=true`로 비공개 글을 포함한 자신의 글을 조회한다. REMOVED는 노출하지 않는다. `board_type`, `search`(제목·본문), `ordering`(recent, oldest), `page`, `page_size`(최대 100)를 지원한다.
- 서버 내부에서 `integrations.adapters.overseas.registry.build_registry()`로 등록한다. `GOOGLE_PLACES`는 PlaceQuery의 국가 코드와 검색어, 중심 좌표, 장소 ID 중 한 가지 검색 조건을 받는다. 지원 국가는 US, JP, AU, IT, CH, SG, TW, VN이다. 결과의 국가가 일치해야 하며 저장 허용 필드는 external_id로 제한한다.
- `GOOGLE_ROUTES:WALK`, `GOOGLE_ROUTES:CAR`, `GOOGLE_ROUTES:TRANSIT`는 RouteQueryDTO를 받는다. 같은 지원 국가 내 경로만 처리하고 일본 대중교통은 수동 입력으로 안내한다. 운임 미확인은 null로 유지한다. 경로 좌표 요청은 기본으로 끄며 경로 데이터는 저장하지 않는다.
- Google 공식 문서의 [텍스트 검색](https://developers.google.com/maps/documentation/places/web-service/text-search), [주변 검색](https://developers.google.com/maps/documentation/places/web-service/nearby-search), [장소 상세](https://developers.google.com/maps/documentation/places/web-service/place-details), [경로 계산](https://developers.google.com/maps/documentation/routes/reference/rest/v2/TopLevel/computeRoutes), [대중교통 경로](https://developers.google.com/maps/documentation/routes/transit-route)를 참고했다.
