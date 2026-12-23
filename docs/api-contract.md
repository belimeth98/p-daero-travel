# API 계약

## 내부 REST API

기본 경로는 `/api/v1/`이며 끝에 슬래시를 사용한다. UI는 같은 origin의 Axios 클라이언트로 요청하고 Vite 개발 서버는 `/api`를 Django로 전달한다.

- `GET /api/v1/auth/csrf/`는 200과 `csrftoken` 쿠키를 반환한다. Axios가 이후 같은 origin 요청에 쿠키를 읽어 `X-CSRFToken` 헤더를 설정한다.
- 보호 API의 미인증·비활성 계정은 401을 반환한다. 인증된 요청의 CSRF 누락과 권한 거부는 403에서 `CSRF_FAILED`, `PERMISSION_DENIED`로 구분한다. 회원가입과 로그인 POST는 비회원에게도 Django CSRF 검사를 적용한다.
- `POST /api/v1/auth/signup/` (FR-ACC-001)은 `username`, `password`, `nickname`과 선택 항목 `email`을 받는다. 성공 시 201과 `id`, `username`, `nickname`을 반환한다. 가입 성공 시 Django 로그인 세션을 생성하고 세션 키와 CSRF 토큰을 회전한다. 응답은 no-store이며 세션 쿠키는 HttpOnly다. 프런트는 응답의 회원 정보로 로그인 상태를 갱신하고 완료 모달 없이 홈으로 이동한다. 중복 아이디와 잘못된 입력은 400, CSRF 누락은 403, 활성 세션에서 가입을 요청하면 409를 반환한다.
- `POST /api/v1/auth/login/` (FR-ACC-002)은 `username`, `password`를 받는다. 성공 시 200과 `id`, `username`, `nickname`을 반환하고 Django 세션 쿠키와 갱신된 CSRF 쿠키를 발급한다. 프론트엔드는 로그인 전 CSRF 쿠키를 받고, 로그인 후 쓰기 요청에는 최신 쿠키의 토큰을 사용한다. 필수 입력 누락은 400, 잘못된 인증 정보·비활성 계정은 동일한 401, CSRF 실패는 403, 이미 로그인한 요청은 409를 반환한다.
- `POST /api/v1/auth/logout/` (FR-ACC-003)은 활성 세션과 최신 `X-CSRFToken` 헤더를 사용한다. 본문 없이 호출하며, 성공 시 현재 서버 세션과 세션 쿠키를 폐기하고 본문 없는 204를 반환한다. 미인증·만료·종료된 세션은 401, 인증된 요청의 CSRF 실패는 403을 반환한다.
- `GET /api/v1/accounts/me/` (FR-ACC-004)은 현재 세션 사용자의 `id`, `username`, `nickname`, `email`, `avatar_url`을 반환한다. 사진이 없으면 `avatar_url`은 `null`이다. `PATCH`는 `nickname`과 `email` 중 전달된 필드만 수정하고 같은 형식의 200 응답을 반환한다. 이메일을 지우려면 빈 문자열을 보낸다. 허용되지 않은 필드나 잘못된 값은 400, 미인증·비활성 계정은 401, PATCH의 CSRF 실패는 403을 반환한다.
- `GET/PATCH /api/v1/accounts/me/travel-profile/` (FR-ACC-005)은 현재 세션 사용자의 여행 취향을 조회·부분 수정한다. 수정 필드는 `preferred_categories`, `preferred_modes`, `priority`, `departure_country_code`, `base_currency_code`, `default_budget`, `fuel_efficiency_km_per_l`, `fuel_type`이다. 관광 유형은 `ATTRACTION`, `CULTURE`, `LEISURE`이고, 교통수단과 유종은 공통 `Mode`, `FuelType` 코드를 사용한다. 선호 목록의 중복은 처음 나온 순서대로 제거한다. 우선순위는 `BALANCED`, `TIME`, `COST`, `COMFORT`다. 출발 국가는 선택 가능한 코드 또는 `null`이고 기준 통화는 선택 가능한 코드다. 기본값은 선호 목록 `[]`, `BALANCED`, 출발 국가·예산 `null`, 기준 통화 `KRW`, 연비 `"12.000"`, 유종 `GASOLINE`이다. 예산과 연비는 Decimal 문자열로 반환한다. 저장된 행이 없으면 GET은 기본값을 반환하고, 변경 필드가 있는 최초 유효한 PATCH에서 프로필을 저장한다. 기본 통화가 미등록 또는 비활성이고 다른 유효한 통화도 지정하지 않은 최초 저장은 503을 반환한다.
- `POST /api/v1/accounts/me/deactivation/` (FR-ACC-006)은 본인 세션과 최신 CSRF 토큰으로 현재 `password`와 JSON의 `confirm: true`를 받는다. 성공 시 계정을 비활성화하고 현재 세션을 종료하며 본문 없이 204를 반환한다. 비활성 계정의 기존 세션과 이후 로그인은 401로 거부된다. 잘못된 입력·비밀번호는 400, CSRF 실패는 403, 검증 도중 계정 상태나 비밀번호가 변경되면 409를 반환한다. 계정 비활성화가 현재 적용된 탈퇴 정책이며, 연관 데이터 보존·삭제 세부 기준은 별도 확정 사항이다.
- `POST /api/v1/accounts/me/password/`는 본인 세션과 최신 CSRF 토큰으로 JSON의 `current_password`, `new_password`를 받아 비밀번호를 변경하고 본문 없이 204를 반환한다. 새 비밀번호는 Django 비밀번호 검증 규칙(`AUTH_PASSWORD_VALIDATORS`)과 현재 비밀번호와 다름을 만족해야 한다. 성공하면 현재 세션은 유지되고 다른 기기의 세션은 종료된다. 잘못된 입력·현재 비밀번호는 400, 미인증은 401, CSRF 실패는 403, 검증 도중 비밀번호가 바뀌었으면 409다. 이메일로 보내는 비밀번호 재설정(분실 시)은 메일 발송 설정이 없어 제공하지 않는다.
- `PUT /api/v1/accounts/me/avatar/`는 본인 세션과 최신 CSRF 토큰으로 `multipart/form-data`의 `avatar` 파일을 받는다. 5 MiB 및 1,600만 픽셀 이하의 정지 JPEG·PNG·WebP를 받으며, 최대 512×512의 PNG로 저장한다. 성공 시 새 `avatar_url`이 포함된 내 정보와 200을 반환한다. 잘못된 파일·필드는 400, 미인증은 401, CSRF 실패는 403, 동시 교체 충돌은 409다. `GET`은 본인의 현재 사진을 반환하고 사진이 없으면 404를 반환한다. 화면은 `avatar_url`이 `null`이면 기본 아바타를 표시한다.
- 공통 오류는 `error.code`, `error.message`, `error.fields`, `error.retryable`, `request_id`를 포함한다. 성공 응답 형태는 각 리소스 명세를 따른다.

[내부 REST API 명세](https://app.notion.com/p/433d8af2d4a28167854bc2034cc84926)

### AI 대화

- `GET/POST /api/v1/ai/sessions/`는 본인의 활성 대화 세션을 페이지로 조회하거나 만든다. 생성 입력은 선택적인 `title`과 본인 여행의 `trip_id`다. `GET/PATCH /api/v1/ai/sessions/{sid}/`에서 조회하고 제목만 수정한다. 타인 또는 만료 세션은 404를 반환하며 여행을 삭제하면 기존 대화의 여행 연결이 해제된다.
- `GET /api/v1/ai/sessions/{sid}/messages/`는 메시지를 `sequence` 순으로 페이지 조회한다. `POST`는 `content`를 받고, 응답을 생성한 뒤 사용자·AI 메시지를 한 번에 저장해 201과 `user_message`, `assistant_message`를 반환한다. 동시 요청으로 대화가 바뀌면 409, 공급원 설정 누락·한도·인증 오류는 503, 타임아웃은 504, 기타 비정상 응답은 502다.
- 백엔드의 `GMS_BASE_URL`, `GMS_MODEL`, `GMS_API_KEY`로 GMS Responses API를 설정한다. `GMS_BASE_URL`에는 `https://gms.ssafy.io/gmsapi/api.openai.com/v1/responses` 전체 주소를 사용할 수 있다. 대화 전송에는 최근 대화와 본인이 연결한 여행의 기간·인원만 사용하고, 요청·응답의 인증정보와 예약번호는 가림 처리한다. [Responses API 명세](https://developers.openai.com/api/reference/resources/responses/methods/create)
- `GET/POST /api/v1/trips/{tid}/ai-proposals/`와 `GET /api/v1/trips/{tid}/ai-proposals/{pid}/`는 본인 여행의 제안을 생성하고 조회한다. 요청은 `request_type`(GENERATE, REPLAN, PERSONALIZE), `expected_plan_version`, 선택적 `request_reason`·`constraints`를 받는다. 조건은 `from_day_index`, 기준 통화의 필수 `budget`, `required_destination_ids`를 지원한다. 최대 3개 후보에 변경 내용·검증 사유·선택 가능 여부를 담고, 생성 후 30분에 만료된다.
- `POST .../ai-proposals/{pid}/approval/`은 `selected_key`와 `expected_plan_version`을 받는다. 반영 후 `plan_version`과 변경 전후 스냅샷을 반환하며, 같은 후보를 다시 승인하면 기존 반영 결과를 반환한다. `POST .../ai-proposals/{pid}/cancellation/`은 대기 중인 제안을 취소한다. 만료, 여행 버전 불일치, 승인된 다른 후보, 취소 상태 또는 조건 재검증 실패는 409로 응답한다.
- `GET /api/v1/trips/{tid}/replan-history/`는 본인 여행에서 승인된 제안의 일시·사유·계획 버전·변경 전후 일정을 최신순으로 페이지 조회한다. 재계획 비용은 확인한 구간의 부분합을 표시하며, 필수 예산 충족을 확인할 수 없으면 제안에 사유를 표시하고 승인을 막는다.

## 외부 Adapter DTO v1.2

기준 코드는 `backend/common/dto.py`이며, [JSON Schema](schemas.json)는 제공된 v1.2 산출물이다. 기존 DTO의 Pydantic 검증은 그대로 적용한다.

- `ApiResultDTO[T]`는 Adapter 결과에 사용한다. 성공은 `data`, 실패는 `error`를 담으며 정상적인 빈 목록도 성공이다. `ErrorDTO`와 내부 REST 오류 형식은 각각 해당 경계에서 사용한다.
- 요청 결과는 `VerificationStatus`, 도시·수단 지원은 `SupportStatus`, 저장 이동 구간은 `SegmentStatus`를 사용한다. 대중교통 요청에 도보만 반환되면 `WALK_ONLY`다.
- 거리 m, 시간 초, 시각은 시간대 포함, 금액은 Decimal의 JSON 문자열을 사용한다. 미확인 운임은 `null`이며 확인된 0원은 `"0"`이다. 시외버스 `route_ref`와 개별편 `service_ref`는 별도 필드다.
- Adapter가 응답을 DTO로 정규화한 뒤 서비스가 목적별 권한을 확인한다. 공급원 등록 시 허용 필드를 지정하지 않으면 영구 저장, 임시 캐시, 표시, 계산·추천, AI 전달 모두 거부된다. 캐시에는 해당 필드와 양수 TTL이 모두 허용되어야 한다.
- 공급원 원본 및 제한된 파생값은 영구 보관하지 않는다. 브라우저로는 정책이 허용한 필드만 전달한다.

[외부 API 명세](https://app.notion.com/p/423d8af2d4a28061870fea8ae71733b1) · [Notion DTO 계약 §13](https://app.notion.com/p/42bd8af2d4a28020856edd5ed4063e7a) · [API 데이터 이용 및 저장 정책](https://app.notion.com/p/432d8af2d4a2801a8578cfbe2b274ca2)

### 국내 교통 공급원 서비스

- `transport.domestic.DomesticTransport.search(provider, RouteQueryDTO)`는 공급원별 `ApiResultDTO[list[TransportOptionDTO]]`를 반환한다. 공급원 코드는 `KAKAO_MOBILITY`, `KAKAO_TRANSIT`, `TMAP`, `ODSAY`, `TAGO_TRAIN`, `TAGO_EXPRESS_BUS`, `TAGO_INTERCITY_BUS`, `TAGO_DOMESTIC_FLIGHT`다. TAGO 정류장·공항의 `LocationDTO`는 `lookup(provider, StopQuery)`로 얻는다.
- `search_locations(LocalSearchQuery)`는 Kakao Local 키워드 또는 주소 검색을 교통 경로 입력의 `LocationDTO` 목록으로 반환한다. 공급원 ID와 좌표는 요청 중 사용하며, 영구 보관이나 캐시에 사용하지 않는다.
- 자동차 조회는 `manual_fuel_price`를 우선하고, 값이 없으면 오피넷의 유종별 전국 평균 단가를 조회한다. 확인된 통행료와 연료비의 통화가 같을 때 차량 1대 기준 `total_cost`를 반환한다. 전체 비용이 미확인이어도 확인된 항목은 유지한다.
- `POST /api/v1/transport/search/`는 세션·CSRF 및 `RouteQueryDTO`로 공급원 후보를 조회한다. 응답에 `recommended`, `alternatives`, `options`, `unranked`, `warnings`, `provider_errors`가 있다. 비용은 동일 통화의 일행 전체 비용으로 비교하고, 대기 포함 기준이 같고 계산이 허용된 경우에만 시간 50%, 비용 35%, 환승 15%를 적용한다. 요건 위반 후보는 제외하고 미확인 후보에는 사유와 선택 가능 여부를 표시한다.
- `GET trips/{id}/segment-distance/?from_itinerary_id=&to_itinerary_id=`는 소유자에게 두 국내 일정의 직선거리 `distance_km`와 숨길 시간표 `hidden_modes`를 반환한다(30km 미만 RAIL·BUS·FLIGHT, 200km 미만 FLIGHT). 좌표는 카탈로그를 우선하고 없으면 Kakao Local 키워드 검색 중 이름(앞의 도시명 제외 비교)과 도시가 모두 같은 결과를 요청 중에만 사용한다. `route-search/`와 `selection/`도 `query`에 출발지·도착지가 없고 좌표가 없는 일정이면 같은 조회를 사용하며, 찾지 못하면 기존처럼 주소 선택을 요청하는 400을 반환한다. 확인하지 못하면 `null`과 빈 목록이며 저장·캐시하지 않는다. 사용자당 30회/분.
- 여행 구간의 `route-search/`와 `route-segments/selection/`은 `from_itinerary_id`, `to_itinerary_id`, `expected_plan_version`과 선택적인 `query` 변경값을 받는다. 선택할 때 같은 조회 조건과 `route-search/`가 발급한 `option_id`를 전송한다. ID의 유효 기간은 5분이며 공급원 재조회에서 조건이나 후보가 바뀌면 409 `OPTION_CHANGED`를 반환한다. 성공 응답에는 저장한 구간과 새 `plan_version`이 포함된다.
- `GET /api/v1/trips/{tid}/route-segments/`는 저장한 구간을 페이지로 반환한다. `route-summary/`는 활성 인접 구간의 선택·미선택·갱신 필요 개수와 거리·시간·일행 전체 비용 각각의 부분합 및 확인·미확인 개수를 반환한다. 두 경로의 `day_index`는 출발 일정이 끝난 현지 일차를 기준으로 한다. 갱신이 필요한 구간은 합계에서 제외하며, 전부 미확인인 항목의 부분합은 `null`이다.

## B 지역·관광지 REST 연결

- 공개 GET: `countries/`, `countries/{code}/cities/`, `currencies/`, `cities/{id}/service-support/`, `destinations/`, `destinations/{id}/`.
- 관광지 목록 필터: `country_code`, `city_id`, `category`(ATTRACTION/CULTURE/LEISURE), `search`, `page`, `page_size`(최대 100). 결과는 count/next/previous/results 형태다. 국가·도시 범위 불일치와 미지원 필터는 거부한다.
- 로그인 필요: `PUT/DELETE destinations/{id}/favorite/`는 본문 없이 본인 세션으로 찜을 추가/삭제한다. PUT은 `{destination_id,is_favorite:true}`, DELETE는 204다. 동일 요청을 반복해도 중복 찜이 생기지 않는다. 세션 쓰기에는 CSRF가 필요하다.
- `GET accounts/me/favorites/`는 본인의 찜을 페이지로 반환한다. 공급원 정책/활성 조건을 만족하지 않는 관광지는 available=false, destination=null로 가린다.
- `GET destinations/recommendations/`는 목록 필터와 limit(최대 50)을 받으며 `{count,results}`를 반환한다. 본인의 선호 유형 3점, 같은 유형 찜 수, 서로 다른 방문 관광지 수(유형별 최대 3점)를 합산한다. 찜하거나 방문한 장소는 제외하고 score/reasons/personalized를 제공한다. 직접 입력한 장소명과 비공개 메모는 분석하지 않는다.
- WIKIDATA는 해외 관광지의 공개 이름과 좌표, 분류를 제공한다. external_id는 항목 QID이며 source_url로 원본을 연결한다. Google Places 응답과 별도로 관리한다.
- 관광지 표시 필드는 승인된 카탈로그에서만 투영하며 attribution/source_url을 제공한다. 지역 서비스 지원은 실제 검증/정책이 연결되기 전 자동 조회 허용으로 간주하지 않는다. DTO v1.2 자체는 변경하지 않았다.
- 2026-12-14부터 TOURAPI 외에 KR_TOURIST_SITE(전국관광지정보표준데이터), KR_MUSEUM(전국박물관미술관정보표준데이터)도 허용한다. 표준데이터 external_id는 정규화한 이름과 주소의 SHA-256 앞 24자리로 만든 로컬 식별자다. 외부 API 요청에 사용하지 않는다. 찜·일정·후기 연결에는 기존과 같이 정수 id를 사용한다.

## 커뮤니티와 해외 어댑터 (2026-12-14)

| 경로 | 메서드 | 동작 |
| --- | --- | --- |
| `/api/v1/posts/` | GET, POST | 목록 조회, 글 작성 |
| `/api/v1/posts/{id}/` | GET, PATCH, DELETE | 글 상세, 수정, 삭제 |
| `/api/v1/posts/{id}/comments/` | GET, POST | 공개 글의 댓글 목록, 댓글 작성 |
| `/api/v1/posts/{id}/comments/{cid}/` | PATCH, DELETE | 해당 글에 속한 댓글 수정, 삭제 |

- 글은 `board_type`(REVIEW, FREE), `title`, `body`를 받는다. 선택 필드는 `visibility`(기본 PUBLIC, PRIVATE)와 후기용 `destination_id`다. 댓글은 `body`를 받는다. 작성자는 세션에서 결정한다. 쓰기에는 CSRF 토큰이 필요하고 수정·삭제는 작성자만 가능하다.
- 연결한 관광지가 만료되거나 비활성화되면 글 목록과 상세에서 `destination_id`를 null로 표시한다. 수정할 때 이 필드를 생략하면 기존 연결을 유지하고, 명시적으로 null을 보내면 해제한다. 이전과 같은 ID로 본문이나 공개 범위만 수정할 수 있다. 이용 불가 장소를 새로 연결하면 400이다.
- 목록은 공개 글을 반환한다. 로그인 후 `mine=true`로 비공개 글을 포함한 자신의 글을 조회한다. REMOVED는 노출하지 않는다. `board_type`, `search`(제목·본문), `ordering`(recent, oldest), `page`, `page_size`(최대 100)를 지원한다.
- 서버 내부에서 `integrations.adapters.overseas.registry.build_registry()`로 등록한다. `GOOGLE_PLACES`는 PlaceQuery의 국가 코드와 검색어, 중심 좌표, 장소 ID 중 한 가지 검색 조건을 받는다. 지원 국가는 US, JP, AU, IT, CH, SG, TW, VN이다. 결과의 국가가 일치해야 하며 저장 허용 필드는 external_id로 제한한다.
- `GOOGLE_ROUTES:WALK`, `GOOGLE_ROUTES:CAR`, `GOOGLE_ROUTES:TRANSIT`는 RouteQueryDTO를 받는다. 같은 지원 국가 내 경로만 처리하고 일본 대중교통은 수동 입력으로 안내한다. 운임 미확인은 null로 유지한다. 경로 좌표 요청은 기본으로 끄며 경로 데이터는 저장하지 않는다.
- Google 공식 문서의 [텍스트 검색](https://developers.google.com/maps/documentation/places/web-service/text-search), [주변 검색](https://developers.google.com/maps/documentation/places/web-service/nearby-search), [장소 상세](https://developers.google.com/maps/documentation/places/web-service/place-details), [경로 계산](https://developers.google.com/maps/documentation/routes/reference/rest/v2/TopLevel/computeRoutes), [대중교통 경로](https://developers.google.com/maps/documentation/routes/transit-route)를 참고했다.

## 여행 기록과 경비 (2026-12-14)

- `/api/v1/trips/{tid}/visits/`, `expenses/`는 GET 목록과 POST, 각 경로의 `{id}/`는 GET·PATCH·DELETE를 지원한다. 여행 소유자만 접근한다. 연결 일정은 같은 여행 소속이어야 한다. 방문 시각은 명시된 오프셋 또는 IANA 시간대로 해석해 UTC로 반환한다.
- 지출의 `expected_plan_version`과 삭제의 If-Match를 보내면 버전 충돌 시 409로 응답한다. 화면은 항상 버전을 보낸다. 버전 생략 시 요청 시작 시점의 버전으로 비교한다. 통화를 바꾸면 이전 환율을 승계하지 않는다. 같은 통화는 1, 외화 수동 환율은 원본 1단위당 기준 통화 금액이다. 소수점은 통화별 minor_units에 맞춰 ROUND_HALF_UP으로 반올림한다. SQLite에서는 정밀도 손실 방지를 위해 유효숫자를 최대 15자리로 제한한다.
- `expenses/` 목록과 `expense-summary/`는 현지 지출일 기준 start_date와 end_date 양끝을 포함한다. actual_total은 환산 완료분이며 unconverted_items는 미환산 지출 ID다. 기간 지정 또는 미환산 시 remaining은 null이다.
- estimated_total은 전체 여행에서 확인된 이동 구간 비용(segment_estimated_total)과 취소되지 않은 같은 통화의 항공비(flight_estimated_total) 합계다. 입력 항공비는 전체 인원 금액으로 한 번 더한다. estimated_unknown_count에는 누락된 이동 구간과 항공비가 포함된다. flight_unknown_count는 외화 또는 금액 미입력 항공편 수다. 실제 지출에 자동 반영하지 않는다.
- `/api/v1/exchange-rates/`는 from_currency, to_currency, requested_date(선택)를 받는다. 다른 통화는 참고용이며 can_persist=false다. 조회 실패 시 available=false, rate=null로 반환한다.
- `GET /api/v1/trips/{tid}/map/`은 도시 중심 markers, 해외 관광지 stops와 조회할 수 있는 인접 일정 쌍 connections를 제공한다. day_index로 일차를 선택할 수 있다. 자동 외부 호출은 하지 않는다.
- `POST /api/v1/trips/{tid}/map/route/`에 일정 ID from_id, to_id와 mode(WALK, CAR, TRANSIT)를 보낸다. 소유권, 일정 순서, 날짜와 국가, 이동 수단을 검증한다. 좌표는 서버 카탈로그에서만 가져온다. 사용자가 선택한 한 구간의 Google 지도 표시용 path와 warnings를 일시 반환하며 DB·캐시에 저장하지 않는다. 이 조회는 기존 교통편 선택을 수정하지 않는다.

## 2026-12-15 공유와 준비물

경로는 /api/v1/ 기준이다. 쓰기 요청은 세션과 CSRF를 사용한다.

- GET trips/{tid}/course-preview/는 소유자에게 공유 가능한 일정과 plan_version을 반환한다. POST courses/는 trip_id, title, body, visibility와 선택한 itinerary_ids, expected_plan_version을 받아 후기와 코스, 공개용 항목을 한 거래로 생성한다. 목록 생략 시 허용된 전체 일정이 대상이다. 항공·이동·취소·개인 일정명·예약·메모·지출·방문 상태는 제외한다.
- GET courses/는 search, city_id, country_code와 sort(recent, oldest, popular)를 받는다. 인기순은 현재 복제본 보유 회원 수 기준이다. GET courses/{id}/는 공개된 코스와 접근 가능한 출처만 반환한다. 글 수정·삭제는 기존 posts API를 따른다.
- POST courses/ 및 GET courses/{id}/의 상세 응답에는 현재 일정 기준으로 새 복제가 가능한지 나타내는 `can_copy`가 있다. 일정이 비었거나 도시·국가가 비활성인 경우, 관광지가 만료·비활성·미허용 상태이거나 도시가 달라진 경우 false다. 제공 불가 관광지는 응답의 해당 항목만 `destination_id: null`, `title: "현재 제공되지 않는 관광지"`로 표시한다. 사용자가 직접 작성한 게시글은 유지한다. 새 복제는 서버가 다시 확인해 불가능하면 400을 반환한다. 이미 성공한 동일 요청의 재시도는 코스 공개 상태에서 기존 복제본을 반환한다.
- POST courses/{id}/copies/는 copy_request_key(UUID), 선택 입력 title, start_date, party_size, base_currency_code로 새 여행을 만든다. 신규 201, 동일 사용자·키·조건 재시도 200, 조건 충돌 409, 비공개 또는 삭제 404다. CourseCopy는 여행과 1:1로 연결되며 출처 삭제 시 원본 연결만 해제된다.
- GET/POST trips/{tid}/checklist/와 GET/PATCH/DELETE checklist/{id}/는 소유자 전용이다. checklist-summary/는 total, done, progress(0~100), pending_items, departure_date, days_left, reminder와 조회 가능한 source_course_id를 반환한다.
- POST trips/{tid}/checklist-recommendations/는 activities(WALK, WATER, OUTDOOR, WORK)와 use_ai(기본 false)를 받는다. AI에는 국가 코드·일수·선택 활동만 보낸다. 응답은 자동 저장하지 않는다. POST trips/{tid}/checklist/bulk-add/는 items의 label, 선택 source와 sort_order를 받아 대소문자·공백을 정규화해 중복을 제외한다.

## 12/16 B 소셜·챌린지 API

경로는 `/api/v1/` 기준이다. 목록은 page 및 page_size를 지원한다. 쓰기는 Django 세션과 CSRF가 필요하다.

- GET users/{id}/는 활성 계정의 공개 ID, 닉네임, 프로필 사진 주소(`avatar_url`, 없으면 `null`), 팔로워·팔로잉 수, 공개 게시글·코스 수, 본인 및 팔로우 여부만 제공한다. GET posts/와 courses/의 author_id로 공개 목록을 조회한다.
- GET users/{id}/avatar/는 활성 계정의 프로필 사진(PNG)을 로그인 없이 제공한다. 사진이 없거나 비활성·없는 계정은 404다. 팔로워·팔로잉 목록에는 사진을 싣지 않는다. 본인용 accounts/me/avatar/는 기존대로 본인에게만 제공한다.
- PUT/DELETE users/{id}/follow/는 회원 간 팔로우 관계를 생성·해제한다. 자기 팔로우는 400이다. GET users/{id}/followers/ 및 following/은 로그인한 회원에게만 관계 목록을 제공한다. GET posts/?following=true는 팔로잉 소식이다.
- PUT/DELETE posts/{id}/like/는 공개 글의 좋아요를 처리한다. 게시글은 author_id, like_count, liked를 포함한다. 댓글·코스에도 author_id를 추가했다. 비활성 계정은 공개 조회와 집계에서 제외한다.
- GET/POST challenges/, GET/PATCH/DELETE challenges/{id}/는 회원 전용이다. 수정·삭제는 작성자만 가능하다. title, description, start_date, end_date, timezone(기본 Asia/Seoul), country_code(선택), target_count와 안내용 goal_type(DISTINCT_VISITS)을 받는다. status에는 UPCOMING, ACTIVE, CLOSED, JOINED, MINE 필터를 지원한다.
- PUT/DELETE challenges/{id}/participation/은 본인의 참여·취소를 처리한다. 진행 기간은 챌린지 시간대 기준 양 끝 날짜를 포함한다. PUT 중복 호출은 같은 관계를 반환하고 DELETE는 204다. 취소 후 기간 내 재참여가 가능하다. 활성 참여자가 있을 때는 제목·소개 외 조건 수정과 삭제에 409 CHALLENGE_LOCKED를 반환한다.
- /progress/와 자동 달성 판정은 보류한다. 방문 기록과 챌린지 참여를 연결하지 않는다.

### 여행 분석 (ANA-004, ANA-005)

두 GET 모두 `/api/v1/` 기준이며 로그인한 본인만 조회한다. `start_date`, `end_date`는 각각 선택 사항이며 양 끝 날짜를 포함한다. 날짜 형식은 YYYY-MM-DD다. 중복·미지원 조건 또는 역순 기간은 400, 비로그인은 401, 타인의 여행은 404다. 응답은 저장하지 않는다.

- `trips/{tid}/analysis/`는 여행 제목과 `planned`, `actual`을 반환한다. 취소되지 않은 방문·활동은 시작 일차, 현재 이웃한 일정의 경로는 출발 일차에 집계한다. 기간 지정 시 출발일 미정 계획은 제외하고 `undated_excluded`를 표시한다.
- 계획상 거리(m)·이동 시간(초)·방문 및 활동 시간(초)은 `subtotal`, `known_count`, `unknown_count`를 제공한다. 만료·재확인 경로와 미선택 구간을 합산하지 않는다. 값이 전부 미확인이면 합계는 null이다. 이동 비중은 양쪽 시간이 모두 확인되고 합이 양수일 때 이동 시간 ÷ (이동 + 방문·활동 시간)의 백분율이다.
- `actual`은 현지 방문일 기준의 방문 횟수와 장소 수다. 연결한 장소는 관광지 ID, 직접 입력한 장소는 도시와 이름으로 구분한다. 실제 이동 거리·시간·비중은 측정 자료가 없어 null이다.
- `accounts/me/travel-analysis/`는 현지 방문일과 한국 시간 기준 찜 저장일을 적용한다. 현재 유효한 카탈로그의 지원 유형만 집계한다. 같은 관광지는 방문·찜에 각각 최대 1회 반영한다. `categories`에는 유형별 방문·찜 수와 합계가, `top_categories`에는 공동 최다 유형이 모두 들어간다. 기록이 없으면 두 배열 모두 비어 있다. 추천 가중치는 적용하지 않는다.
- 관광지 목록·추천의 기존 `search`에 연결된 도시의 한국어 이름도 포함한다. 국가·도시·유형 조건은 계속 함께 적용한다.

## 2026-12-21 · 음식점 및 요금·메뉴 사실 정보

- 관광지 조회의 `category`와 여행 프로필 `preferred_categories`에 `FOOD`(음식점·먹거리)를 추가했다. 기존 세 유형과 URL 필터 호환성을 유지한다.
- 관광지 목록·상세·찜·추천 응답에 `menu_info`, `price_info`, `price_source_url`, `price_checked_at`, `website_url`, `price_status`를 추가했다. `price_status`는 `PUBLISHED` 또는 `UNKNOWN`이다. 허용되지 않은 출처의 필드는 null이며, 가격 미확인은 0원이 아니다.
- 가격은 출처가 공표한 조건별 문구다. 단일 1인당 금액, 확정 총액 또는 예산 계산용 값으로 해석하지 않는다. 조회일은 출처 자료를 읽은 시점이며 해당 업체가 가격을 갱신한 시각을 의미하지 않는다.
- Destination에 위 사실 정보 및 `details_provider`를 추가하는 destinations.0003 마이그레이션을 적용한다. 기존 ID, Favorite·Itinerary 외래 키 및 수동 편집한 핵심 정보는 유지한다. TourAPI의 메뉴·요금 사실, Wikidata의 공식 사이트 및 명시적으로 검토한 공식 출처만 별도 DETAIL_POLICIES로 표시한다. 사진·소개문·AI 전송 권한은 확대하지 않는다.
- 국내 도시 수가 100곳을 넘어 관광지 화면도 기존 allRows 도우미로 도시 목록 전체를 읽는다. AI 제안 후보만 필수 장소 → 선호를 고려한 도시·유형 순환으로 바꿔 낮은 ID의 문화시설 편중을 줄인다. AI 전송 DTO는 바꾸지 않는다.

## 2026-12-21 · 사진·소개문 계약

- 기존 Destination 식별자를 유지하며 별도 DestinationContent(OneToOne)와 destinations.0004 마이그레이션을 추가했다. 원본 TourAPI content ID는 별도로 보존한다. 기존 출처와 다른 원본 ID를 연결할 때는 정규화한 도시·이름 및 400m 이내 좌표 일치가 유일할 때만 허용한다.
- 관광지 목록·상세·찜·추천 응답에 description, description_source_url, description_checked_at, image_url, image_title, image_credit, image_license_code, image_license, image_license_url, image_source_url, image_checked_at을 추가했다. 콘텐츠가 없거나 허용되지 않은 필드는 null이다.
- TourAPI 공통정보의 허용된 개요만 일반 텍스트로 정리해 표시한다. script/style/iframe/object/template 내용은 제거하고 v-html을 사용하지 않는다. 사진은 명시된 Type1·Type3만 허용하며, 승인된 공개 CDN URL에서 쿼리·자격정보·비표준 포트를 거부한다. Type3는 전체 사진을 contain으로 표시한다. 카드의 Type1에만 cover 표시를 허용한다.
- 별도 CONTENT_POLICY의 저장·표시 권한만 확장했다. 사진·소개문은 추천 계산이나 AI 전송에 사용하지 않는다. 공통 AI 전송 구조와 일정 승인·예산 로직은 변경하지 않았다.
- 공개 조회 API는 저장된 콘텐츠만 읽으며 외부 API를 자동 호출하지 않는다. 수집은 명시적인 관리 명령으로 수행하고, 호출 한도 오류 시 즉시 중단·저장한다. --refresh 없는 재개는 이미 확인한 소개문을 건너뛴다.


## 2026-12-21 · 국내 교통 주소 검색

- `POST /api/v1/transport/locations/search/`를 추가했다. 세션 로그인과 CSRF가 필요하며 본문은 `{"query":"주소 또는 장소명"}`이다. 공백 제거 후 2~200자로 제한하고 사용자당 분당 30회로 제한한다. 검색어가 URL이나 접근 로그에 남지 않도록 POST를 사용한다.
- 카카오 Local 주소 조회를 우선하고 성공한 빈 결과에만 키워드 조회를 연결한다. 결과를 자동 확정하지 않고 사용자가 정확한 항목을 선택한다. 응답은 `results`, `count`, `provider`, `has_more`이며 결과 항목은 정책이 허용한 `name`, `address`, `coordinate`, `provider`만 포함한다. 공급원 장소 ID와 원문을 반환하지 않는다.
- 모든 응답은 no-store다. 새 DB 저장·서버 캐시·AI 전송은 추가하지 않았다. 제한 캐시는 요청 시각만 보유한다. 인증 실패는 401, 입력 오류 400, 검색 요청 한도 429, 공급원 권한 문제 503, 지연 504, 잘못된 응답 502로 처리한다.
- 기존 `POST /transport/search/`와 공통 DTO, DB 모델은 유지한다. 선택한 주소의 이름·주소·좌표를 기존 좌표 기반 조회에 전달한다. 공유 입력 컴포넌트를 사용하는 여행 구간의 수동 위치 선택도 주소 검색으로 바뀐다. TAGO 시간표의 역·터미널·공항 코드 방식은 기존 계약을 유지한다.
- 주소 입력을 수정하면 선택 상태와 이전 좌표를 즉시 해제한다. 요청을 취소하거나 입력·화면이 바뀐 뒤 도착한 이전 응답은 무시한다. 출발지와 도착지가 같은 위치인 요청을 거부한다.


## 2026-12-21 · 간편 교통 검색의 택시비 표시

- 국내 교통 검색 화면의 교통수단을 TAXI·WALK·TRANSIT으로 바꾸고 도착 마감과 유종·연비·직접 유가 입력을 제거했다. 이 화면의 요청은 arrival_deadline, fuel_type, efficiency_km_per_l, manual_fuel_price를 보내지 않는다.
- 기존 Mode.TAXI와 CostDTO를 활용해 내부 공급원 키 KAKAO_TAXI를 등록했다. 공개 응답의 provider는 실제 공급원 KAKAO_MOBILITY, mode 및 requested_mode는 TAXI다. 새 DB 모델·마이그레이션·DTO 필드는 없다.
- Kakao 자동차 길찾기 summary.fare.taxi를 FARE/GROUP/KRW/ESTIMATE로 표시한다. 한 대 기준이며 인원 수로 곱하지 않는다. 통행료를 덧붙이거나 연료비로 변환하지 않고, 유가 공급원은 호출하지 않는다. 누락은 UNKNOWN, 실제 0은 0으로 보존한다. 확정 호출·예약 요금으로 표현하지 않는다.
- KAKAO_TAXI는 조회 중 기존 허용 범위의 거리·비용 사용과 출처를 포함한 표시만 적용한다. 원문, 비용, 거리·시간의 저장·캐시·AI 전송 권한은 확대하지 않는다. 기존 CAR 조회는 다른 일정·프로필 계약의 호환성을 위해 별도 흐름으로 유지한다.
- 공식 필드 참고: https://developers.kakaomobility.com/guide/navi-api/directions


## 2026-12-21 · 교통 검색 제외 사유 및 인증 실패 안내

- 교통 검색 응답에 `excluded` 배열을 추가했다. 현재는 예산 상한으로 제외한 후보의 `mode`와 `reason=BUDGET_EXCEEDED`만 제공한다. 실제 공급원 비용이나 원문은 추가 저장하지 않는다. 조회 옵션·추천·선택 계약과 예산 필터는 유지한다.
- 예산으로 제외한 후보가 있으면 `BUDGET_LIMIT_EXCLUDED` 안내를 제공한다. 화면에서 수단과 제외 건수, 예산 상한 해제 방법을 설명한다. 기존 응답처럼 excluded가 없어도 화면을 표시한다.
- ODsay의 500 응답 중 표준 ApiKeyAuthFailed 표시가 있는 경우 AUTH_ERROR·재시도 불가로 분류한다. 다른 500 오류는 기존 일반 공급원 오류로 유지하며 공급원 원문은 노출하지 않는다.
- 모든 공급원이 인증 실패한 요청은 HTTP 503과 TRANSPORT_AUTH_ERROR를 반환한다. 일부만 실패하면 기존 200 및 provider_errors를 유지하고 해당 교통수단의 인증·한도·지연·연결 실패를 구분해 표시한다.
- 비교 자료 부족은 조회 불가와 구분한다. 조회된 경로를 보여주고 자동 추천 순위를 정하지 못했다는 안내만 표시한다. 원본·캐시·AI 저장 정책은 바꾸지 않는다.


## 2026-12-21 · 주소 기반 TAGO 정류장 자동 연결

- `POST /api/v1/transport/stops/search/`: 세션 인증·CSRF, 사용자별 분당 30회 제한. 요청은 `{ "mode": "RAIL|BUS|FLIGHT", "coordinate": { "latitude": 0, "longitude": 0 } }` 형태이며 좌표는 유한값과 범위를 검증한다.
- 응답은 `results`, `count`, `warnings`다. 후보 필드는 `name`, `external_id`, `provider`(TAGO), `service_provider`, `location_type`, `address`, `distance_m`이다. `service_provider`는 `TAGO_TRAIN`, `TAGO_EXPRESS_BUS`, `TAGO_INTERCITY_BUS`, `TAGO_DOMESTIC_FLIGHT` 중 하나다. 주소 좌표는 응답에 되돌려주지 않으며 `Cache-Control: no-store`를 적용한다.
- Kakao 주변 장소를 최대 2페이지(30건) 검색하고 공식 TAGO 목록과 이름을 대조한다. 모호하거나 대조되지 않은 코드는 생성하지 않는다. 열차·버스 80km, 공항 150km 이내의 확인된 후보를 직선거리순으로 최대 6건 제공한다. 전체 지역의 최단 접근 경로를 보장하지 않는다.
- 공개 TAGO 도시·정류장 목록만 정책에 따라 6시간 메모리 캐시한다. Kakao 주소·좌표·검색 결과와 사용자 위치는 DB·캐시에 저장하지 않는다. 일부 TAGO 목록 실패는 `TAGO_PARTIAL_LOOKUP`, 주변 검색 범위 초과는 `NEARBY_SEARCH_LIMITED`로 알린다. 공급원 원문 오류는 반환하지 않는다.
- 기존 위치 DTO 및 DB 모델을 유지한다. 시간표 위치의 `provider`는 기존 `TAGO` 외에 해당 TAGO 서비스 식별자도 허용한다. 출발·도착 버스 터미널의 고속/시외 식별자를 섞지 않는다. 기존 수동 TAGO 요청은 호환된다.
- 화면은 주소 결과 선택 후 첫 후보를 연결하고 다른 후보 선택을 허용한다. 코드는 읽기 전용이다. 주소 수정·교통수단 변경 시 이전 코드를 해제하며 지연 응답은 무시한다. 시간표에는 주소와 역·터미널·공항 사이의 접근 이동이 포함되지 않는다.


### 2026-12-21 · 중복 공식 버스 코드와 전체 터미널 목록

- 위치 검색·시간표 DTO와 REST 응답 필드는 유지한다. 버스에 한해 공식 명칭이 완전히 같은 복수의 코드가 있으면 각각 선택 가능한 후보로 보존한다. 같은 서비스·명칭 후보가 여러 개면 버튼에 공식 코드를 표시한다. 정규화 과정에서 다른 명칭이 같아진 경우와 열차·공항의 모호한 동명 후보는 계속 제외한다.
- 시외버스 공식 도시명이 있으면 Kakao 장소의 시·도와 대조한다. 공개 TAGO 메타데이터 캐시 키를 v2로 바꾸어 기존 투영값을 재사용하지 않는다. 주소·좌표·Kakao 응답의 저장 정책은 유지한다.
- TAGO 정류장 목록 조회는 페이지당 1,000건, 최대 5페이지로 제한한다. 운행 시간표는 기존 페이지당 100건·최대 5페이지를 유지한다. 총 건수 이후 누락된 페이지가 있거나 상한에서 잘린 목록을 완전한 목록으로 취급하지 않는다.


## 2026-12-21 · 국내 도시의 전체 행정구역 표기

- 사용자 선택에 따라 국내 도시의 `name_ko`를 전체 행정구역으로 통일했다. 예: 수원 → 경기도 수원시, 대전 → 대전광역시. 관광지 `city_name`과 여행 등 기존 도시 이름 투영은 같은 City 값을 사용한다.
- REST 응답 필드·공통 DTO·스키마·도시 PK·city_key는 유지한다. 기존 짧은 이름 검색은 전체 명칭의 부분 일치로 계속 지원한다. 구·동 단위로 분할하거나 다른 시·군을 합치지 않는다.
- 명시적 관리 명령 `normalize_city_names`는 기본 미리보기이며 `--apply`에서 이름만 갱신한다. 해외 이름은 유지하고 확인되지 않은 상위 행정구역은 생성하지 않는다. 새 표준 fixture와 TourAPI 수집·후보 가져오기 경로에도 동일 표기 기준을 적용한다.
## 여행 단계별 AI 안내 (2026-12-21, A)

모든 경로는 본인 여행의 세션 인증을 요구하고, 쓰기는 CSRF를 검증한다. 응답은 캐시하지 않는다. 상세 화면은 기존 여행 상태와 현지 날짜로 기본 탭만 제안하며 실제 상태를 자동 변경하지 않는다.

- `GET/PATCH trips/{tid}/guide/`: 안내 조회/저장. 최초 GET은 기본값만 반환하고 행을 생성하지 않는다. PATCH는 `expected_revision`, `purpose`(GENERATE/REPLAN), `step`(0~3), `answers`, `skipped_steps`(0~2 배열), `paused`, `finished`를 받는다. `answers`는 `pace`(RELAXED/BALANCED/ACTIVE 또는 null), `category`(ATTRACTION/CULTURE/LEISURE/FOOD 또는 null), `required_destination_ids`(최대12), `note`(최대500자), `delay_minutes`(0~1440), `manual_places`(이름·여행 도시 ID·LLM_UNVERIFIED 출처), `checklist_done`(기본false)를 허용한다. DB 필수 장소와 AI 후보의 합계는 최대12곳이다. 본인·유효한 새 장소·형식 검증은 서버에서 수행한다. 기존 선택이 만료되더라도 안내를 되돌아가 수정할 수 있으며, 실제 제안에서는 다시 검증한다.
- 안내 `revision`은 최초0이며 저장 시 증가한다. `plan_version`과 별개로 관리한다. 같은 안내 버전 동시 저장은 하나만 성공하고 나머지는409다. 응답에는 `trip_id`, `revision`, 위 상태값, 읽기 전용 `last_proposal_id`, 현재 `plan_version`이 있다.
- `GET trips/{tid}/guide/places/?category=...&q=...`: 현재 여행 도시의 활성 카탈로그 장소 최대12개. 본인의 찜을 먼저 표시하고 이름/ID로 안정 정렬한다. 표시 허용 이름·분류·도시·출처만 반환한다. q(최대120자)가 있으면 이름·주소를 검색하고 category 제한보다 검색어를 우선한다.
- `POST trips/{tid}/guide/recommendations/`: `expected_revision`, 선택적 `note`를 받고 step0에서 `{kind:"style",options}`(최대3개 pace·category·reason), step1에서 `{kind:"places",places}`(최대6개 실제 DB 장소·reason)를 반환한다. 다른 단계는400이다. 장소 추천은 LLM의 유형 제안을 서버 카탈로그에서 해석하며 정한 여행 속도를 수정하지 않는다. GMS에는 사용자 조건만 보내고 카탈로그 이름·좌표·원본·외부 식별자는 보내지 않는다. JSON 스키마 오류502, 공급원 설정·한도503, 시간 초과504, 답변 버전 변경409다. 추천만으로 답변이나 여행을 자동 수정하지 않는다.
- `POST trips/{tid}/guide/proposals/`: 마지막 단계에서 `expected_revision`, `expected_plan_version`, 선택적 `delay_minutes`로 요청한다. 답변과 기존 여행 제약으로 초안을 생성하며201 `{guide,proposal}`를 반환한다. 초안·안내 연결을 원자적으로 저장하고 안내 revision을 증가시킨다. 실제 반영은 기존 `ai-proposals/{pid}/approval/`에서 명시적으로 승인해야 한다.
- 기존 제안 `constraints`에 `pace`(기본BALANCED), `preferred_categories`(기본[]), offset 포함 `not_before`(기본null)를 추가했다. 여유/균형/활동 속도에 따른 새 장소 추가 상한은 일차당3/5/8개다. `not_before`가 있으면 현재 시각 이전·시각 미정·고정·완료 일정을 바꾸지 못하며 새 시각도 검증한다. 추가 위반 코드는 `BEFORE_ALLOWED_TIME`, `PACE_LIMIT_EXCEEDED`다.

기존 API 필수 필드와 승인·만료·예산 미확인 제한을 유지했다. 기존 호출자는 새 조건 없이 사용할 수 있다. [상세 구현 기록](trip-guide-implementation.md)

### 여행 전 안내 1차 수정 (2026-12-21, A)

- 여행 전 step은 0방식 → 1장소 → 2약속 → 3초안이다. `assistant.0004_reorder_guide_steps`가 기존 1↔2 및 건너뛴 단계 번호를 변환하고 안내 revision을 증가시킨다. 답변과 여행 계획 버전은 보존한다.
- `POST trips/{tid}/guide/place-search/`: 장소 선택 단계에서 `{expected_revision,query,city_id?}`를 받는다. 검색어는2~120자이며 city_id는 본인 여행의 활성 방문 도시다(생략 시 첫 활성 도시). 선택 도시의 DB를 우선 검색해 있으면 `{source:"DB",results,search_city_id}`를 반환하고 외부 호출을 하지 않는다. 없으면 국내는 기존 Kakao Local, 해외는 Google Places New Text Search를 호출한다. `{source:"KAKAO_LOCAL"|"GOOGLE_PLACES",results,fetched_at,search_city_id,search_city_name,attribution,notice}`를 반환한다. 외부 결과는 최대10개이며 Google은 selectable:true 및 google_place_id, Kakao는 selectable:false 및 등록 제한 이유를 가진다. Google 일정 등록은 별도 전용 API를 사용한다. 검색 응답은 표시 허용 이름·주소·지도 링크·Google 제3자 출처만 포함한다. 좌표·원본·전화번호·사진 등은 제외한다. 검색만으로 결과나 ID를 저장하지 않으며 상세를 DB·캐시·안내 답변·AI 제안으로 복제하거나 GMS로 보내지 않는다. Google ID의 명시적 일정 등록은 아래 별도 계약을 따른다. 도중 안내 revision/여행 plan_version 변경409, 잘못된 입력/미지원400, 공급원 한도429, 형식/연결502, 키/권한503, 시간 초과504를 구분한다. 오류는 공통 error/ request_id 형식이며 인증 오류에 설정 이름만 추가한다. 이전 LLM 지식 후보 자동 검색은 이 실시간 조회로 대체했다.
- `constraints.manual_places`는 선택한 미확인 후보 배열이며 기본값[]이다. 내부 ADD는 D/M 참조를 받는다. M 변경은 `manual_place:{name,city_id,source:"LLM_UNVERIFIED"}`로 반환하고, 승인 시 선택한 후보·도시를 재검사한다. Destination을 새로 만들지 않고 이름·미확인 메모를 가진 일정만 생성한다. 추가 검증 코드는 `REQUIRED_MANUAL_PLACE_MISSING`, 경고는 `UNVERIFIED_PLACE`다. 기존 시간·보호·계획 버전·예산 검증은 유지한다.
- 일정 승인/미반영 종료 뒤에는 기존 checklist 추천·요약·bulk-add API를 사용한다. 실제 준비물 저장은 선택 항목의 명시적 확인으로만 수행한다. 안내의 `finished`는 일정 안내 종료, `answers.checklist_done`은 준비물 안내 확인 완료다. 체크리스트 실제 완료 상태와 구분한다.
- 직접 작성은 `/trips/:id/manage`에서 표시하고 `AI 추천으로 돌아가기`를 제공한다. 약속 등록은 상세 화면 URL을 바꾸지 않는 모달에서만 처리한다.

[요청별 동작·한계·검증·적용 기록](trip-guide-first-revision.md)

### 실시간 장소 조회 경계 (2026-12-21, A)

- `PlaceDTO.attributions`는 기본[]인 선택적 조회 필드다. 항목은 `{provider,provider_uri}`이며 Google의 attributions/providerUri를 정규화한다. 안전하지 않은 링크는 제거하고 출처명은 표시한다. DB 필드·기존 필수 DTO 필드·스키마 마이그레이션은 변경하지 않는다.
- `PLACE_POLICY`는 이름·주소·공급원·지도 링크·출처의 DISPLAY만 허용하고 기존 Google Place ID PERSIST 예외 및 상세/CACHE/AI_EXPORT 차단을 유지한다. Kakao도 지도 링크 DISPLAY만 추가하며 기존 저장·AI 차단을 유지한다. DTO 필드 추가를 저장 허용으로 해석하지 않는다.
- 외부 검색은 요청당 조회하며 private/no-store를 유지한다. UI에는 공급원·조회 시각과 지도 확인 링크를 표시하고 DB 장소의 기존 선택과 분리한다. 해외 지원은 기존 Google 어댑터의8개 국가 범위다.
- 서버 설정은 기존 `KAKAO_REST_API_KEY`, `GOOGLE_MAPS_SERVER_KEY`를 재사용한다. 현재 환경에서 두 실제 엔드포인트 호출·DTO 호환이 모두 성공했다. 키 값과 결과 원문은 기록하지 않았다.

[검색 동작·정책 경계·설정·실행 검증](trip-live-place-search.md)

### 외부 검색 장소 일정 등록 (2026-12-21, A)

- `POST trips/{tid}/external-place-itineraries/`: expected_plan_version, google_place_id, city_id, day_index, confirm_location:true 및 선택적 local_start_time/local_end_time·UTC 오프셋을 받는다. 외부 이름·주소·좌표·메모·범용 provider는 거부한다. Google Place Details로 ID/국가를 검증한 뒤 Place ID와 자체 일정만 저장한다. 응답201은 기존 일정+plan_version+휘발성 place_preview다. 기본 title은 자체 상수 `Google 장소 방문`, is_fixed=true이며 Destination을 생성하지 않는다.
- `GET trips/{tid}/itineraries/{pk}/external-place/`: 본인 일정에 연결된 Google ID의 상세를 요청마다 재조회한다. private/no-store 표시 응답만 반환하며 일정·계획 버전을 변경하지 않는다. 실패해도 연결은 유지한다.
- `Itinerary.google_place_id`는 nullable·최대255자·읽기 전용 응답 필드다. 일반 일정 API에서 주입/교체를 거부하고 연결된 도시/DB 관광지 덮어쓰기를 막는다. 전용 등록은 계획 버전 CAS·시간/도시 검증·세션/CSRF를 적용한다. 동시 변경409와 반복 제출을 통해 중복/덮어쓰기를 막는다.
- 마이그레이션 `trips.0005_itinerary_google_place_id`는 기존 행의 값을 NULL로 유지한다. 개발 DB는 백업 후 이 한 개를 적용해 기존 일정 필드·계획 버전 보존 및 migrate --check를 확인했다.
- 카카오는 현재 정책상 ID·상세의 영구 저장 근거 미확인으로 연결 등록을 제공하지 않는다. UI에는 이유와 외부 정보를 채우지 않는 일반 일정 작성 대안을 제공한다. DB 카탈로그 선택은 유지한다. Google 이름·주소·좌표·출처도 등록으로 저장 허용되지 않는다.

[등록 흐름·공급원별 제한과 대안·검증](external-place-itinerary-registration.md)


### 저장된 일정 이름으로 지도 위치 조회 (2026-12-22, A)

- `GET trips/{tid}/itineraries/{pk}/map-place/`: 로그인한 소유자의 여행·일정만 조회한다. 임의 검색어·좌표를 요청으로 받지 않고 저장된 일정의 제목과 방문 도시를 사용한다. 활성 국내 도시의 취소되지 않은 방문·활동 일정만 검색한다. 외부 조회 전에는 해당 도시의 제공 가능한 DB 장소를 이름으로 확인한다(공백·구두점, 해변/해수욕장 표기 정규화). 지역·통화·일정이나 plan_version을 변경하지 않는다.
- DB 조회 응답은 `{source:"DB",results:[기존 public_place],auto_select:0|null}`이다. DB 연결이 없는 일정의 이름 검색은 Google Places New Text Search를 최대 5개 후보로 조회한다. `{source:"GOOGLE_PLACES",results:[{name,address,map_url,attributions,latitude,longitude,attribution,source_url,name_matches,city_matches}],auto_select:0|null,fetched_at}`를 반환한다. auto_select는 이름과 도시가 확인되는 단일 후보의 인덱스이며, 불확실하면 null이다. 화면은 null이어도 첫 번째 후보를 먼저 표시하고 장소·주소 확인 알림을 제공한다. 여러 후보는 펼침 목록에서 변경할 수 있다. 국가가 일치하지 않거나 좌표가 없는 결과는 후보에서 제외한다. 입력 일정이 조회 대상이 아니면 `{source:"NONE",results:[],auto_select:null}`을 반환한다.
- `MAP_PLACE_POLICY`는 Google 지도에 표시할 좌표·이름·주소·지도 링크·출처의 DISPLAY만 허용한다. PERSIST/CACHE/CALCULATE/AI_EXPORT는 허용하지 않는다. 이름 검색 결과를 DB·캐시·브라우저 저장소·AI 제안·GMS에 복제하지 않고 지도에서 제공 출처를 표시한다. Google ID도 이 조회로 저장하지 않으며 기존 명시적 등록 계약은 유지한다.
- Google 기본 어댑터의 지원 국가 8개와 일반 검색/등록 정책은 유지한다. 지도 전용 하위 어댑터에서만 KR 이름 검색을 허용한다. 기존 `GOOGLE_MAPS_SERVER_KEY`를 재사용한다. 조회 응답은 private/no-store이고 익명 401, 다른 소유자/다른 여행의 일정 404, 외부 조회 도중 일정/계획 변경 409, 공급원 한도 429·응답/형식/연결 502·키/권한 503·시간초과 504를 반환한다. 공통 오류 응답을 사용한다.
- 최신 Kakao 공식 FAQ(2026-12-16)는 응답의 타사 API 입력 사용을 제한하므로 이번 Google 지도 표시에는 Kakao 좌표를 전달하지 않는다. Google Places 자체 결과를 Google 지도에 표시한다. 기존 Kakao 이름 검색/등록 정책은 바꾸지 않았다. [Kakao 공식 FAQ](https://devtalk.kakao.com/t/faq-api/153591), [Google Places 표시 정책](https://developers.google.com/maps/documentation/places/web-service/policies).


### 가입 후 로그인 및 보호 화면 진입 (2026-12-22, A)

- 공통 라우터에서 /trips·/mypage와 모든 하위 화면, /profile 별칭, /favorites, /travel-analysis 진입 전에 세션을 확인한다. 비회원은 /login으로 보내고 로그인 후 원래 화면으로 복귀한다. 서버의 인증과 소유권 검사는 별도로 유지한다.
- 복귀 경로는 명시한 내부 화면만 허용한다. 여행 phase·destination, 프로필의 활동 tab·page, 찜 목록의 page 등 화면별 허용 조건만 전달한다. 외부 URL·배열·미지원 경로·임의 쿼리는 복귀 대상에 포함하지 않는다. 세션 조회 실패도 보호 화면 진입을 허용하지 않고 로그인 화면에서 상태 확인 실패를 안내한다.
- 비회원에게는 상단 여행 탐색, 공통 사이드 메뉴, 마이페이지의 찜/저장한 여행지 링크를 표시하지 않는다. URL 직접 접근은 라우터에서, API 직접 접근은 서버에서 각각 검사한다.

### 국내 대중교통 공급원 전환과 장소 링크 (2026-12-22, A)

- 기존 교통 DTO에 공급원 `KAKAO_TRANSIT`를 추가했다. 카카오 REST 키가 있으면 기본 사용하고 `DOMESTIC_TRANSIT_PROVIDER=ODSAY`로 기존 공급원을 선택할 수 있다. 카카오 키 없이 ODsay 키만 설정한 환경은 ODsay를 유지한다. DB 모델·마이그레이션·요청 필드 추가는 없다.
- `GET https://dapi.kakao.com/v2/routing/publictraffic`를 백엔드에서 REST 키로 호출한다. 입력 좌표는 WGS84의 x=경도/y=위도다. `totalTime`은 초, `totalDistance`는 m, `fare.value`는 원 단위의 1인 참고 운임이다. 0·누락·도보만 있는 경로를 구분한다. 미래 출발일의 실제 운행 보장은 하지 않으며 출발 시각 지정 시 `TRANSIT_TIME_NOT_DATE_SPECIFIC` 경고를 반환한다.
- `KAKAO_TRANSIT` 정책은 소요시간·거리·수단·환승·비용·확인상태·조회시각의 DISPLAY만 허용한다. 원문·경로 좌표·정류장 상세는 공개 DTO에 포함하지 않으며 DB·캐시·AI 전송·추천 계산·교통편 저장 허용 범위를 확대하지 않는다. 다른 공급원의 부분 성공, 인증·한도·타임아웃·유효 빈 응답 계약을 유지한다.
- 일정 경로 조회에서 확인된 관광지 좌표가 없고 사용자 위치 지정도 없으면 HTTP 400과 주소 선택 안내를 반환한다. 도시 대표 좌표는 사용하지 않는다. 프런트는 해당 일정의 주소 선택을 기본으로 열며 택시만 허용한 여행도 주소 기반 조회가 가능하다.
- 카카오맵 검색 링크는 원래 일정/AI 초안의 이름과 저장된 방문 도시로 클라이언트에서 생성한다. 국내 방문·활동 및 국내 미확인 초안 장소에 표시하고 Google 검색 결과나 지도 좌표를 입력으로 옮기지 않는다.
- 공식 근거: [카카오맵 REST API](https://developers.kakao.com/docs/ko/kakaomap/rest-api), [Kakao FAQ의 타사 API 입력 제한](https://devtalk.kakao.com/t/faq-api/153591), [ODsay 플랫폼 설정 가이드](https://lab.odsay.com/guide/guide).

### 일정 확정 시 이동시간 검증 (2026-12-22, A)

- AI 제안 승인과 `POST ai/sessions/{pk}/arrange/`는 사용자 편집을 적용한 최종 일정으로 시간 겹침·이동시간을 검사한다. 이동시간 부족은 HTTP 400 `SCHEDULE_VALIDATION_FAILED`와 `error.fields.validation`을 반환하고 일정·계획 버전·승인 상태를 변경하지 않는다. 기존 겹침·고정/방문 완료/항공 보호·계획 버전 충돌·만료·승인 재요청의 응답 계약은 유지한다.
- 외부 조회는 계획 쓰기 잠금 이전에 수행하며, 실제 반영 시 `change_plan`에서 버전과 보호 조건을 다시 검사한다. 요청당 외부 조회는 최대 4회이고 나머지는 미확인이다. 외부 수치와 파생 검증 보고서를 AIProposal·승인 스냅샷·DB·캐시에 추가 저장하지 않는다. 승인 성공 응답은 기존 형태와 재요청 동일성을 유지하고 화면은 읽기 전용 일정 검증 API로 최신 상태를 조회한다.
- `POST trips/{tid}/itinerary-validation/`의 기존 `conflicts`, `warnings`에 `travel`, `plan_version`을 추가한다. 세션·소유권·CSRF를 검사하고 응답은 no-store다. 검사 도중 계획이 바뀌면 409다. 일차/일정 ID 필터는 실제 전체 인접 구간을 만든 뒤 선택한 일정과 맞닿는 구간에 적용하므로 중간 일정을 건너뛴 가상 구간을 만들지 않는다.
- `travel` 항목은 `from_itinerary_id`, `to_itinerary_id`, 원래 일정의 `from_title`/`to_title`, `status`, `reason`을 포함한다. 시각이 있으면 `available_sec`, 계산이 허용된 경우 `required_sec`, 선택 시간표에는 `provider`, 공급원 오류에는 원문 대신 `error_codes`를 반환한다. 초 단위이며 원문·경로 좌표는 포함하지 않는다. 승인 전 새 일정의 ID는 임시 음수일 수 있다.
- 상태: `FEASIBLE`=조회 기준 이동 가능, `INFEASIBLE`=이동시간 부족/출발편 놓침/시간 순서 역전, `LOOKUP_FAILED`=허용된 공급원 조회 실패, `UNVERIFIED`=시각·위치·재선택·접근시간·계산 권한 미확인, `NOT_REQUIRED`=이미 지난 구간. 빈 경로·만료·일부 수단 미확인은 불가능으로 단정하지 않는다. 부족하면 `TRAVEL_TIME_INFEASIBLE` 충돌, 조회 실패는 `TRAVEL_TIME_LOOKUP_FAILED`, 미확인은 `TRAVEL_TIME_UNVERIFIED` 경고다. 기존 시간 겹침과 같은 구간의 충돌은 중복 추가하지 않는다. 실패·미확인은 경고로 반영을 허용한다.
- 현재 공급원 정책은 확대하지 않는다. 신선한 선택 구간도 출발/도착 장소·수단·정책이 맞아야 사용한다. TAGO 시간표에는 대기를 포함해 비교하고 출발편 놓침·늦은 도착은 차단하지만 역·터미널 접근시간은 별도 미확인으로 남긴다. 기존 도로/해외 공급원의 duration CALCULATE 기본 차단 때문에 대부분의 새 도로 구간은 현재 `UNVERIFIED`이며 실시간 자동 검증 완료를 보장하지 않는다.
- 과거 보호는 요청의 `not_before` 유무와 관계없이 현재 시각을 적용한다. 시각 미정인 오늘/지난 일정도 AI 변경 대상에서 제외하고, 미래 날짜의 시각 미정 일정은 기존 편집을 허용한다. 생성 시각·보호 기준은 서버가 판단한다.

## 2026-12-22 · 관광지 탐색 기본 정렬

- `GET /api/v1/destinations/`는 유형 미지정 시 표시 가능한 사진이 있는 곳 전체를 먼저, 사진이 없는 곳 전체를 뒤에 둔다. 각 묶음 안에서 관광지(`ATTRACTION`) → 문화시설(`CULTURE`) → 레포츠(`LEISURE`) → 음식점(`FOOD`) 순으로 한 곳씩 교차해 페이지를 나눈다. 해당 유형의 후보가 소진되면 남은 유형으로 이어진다. 유형 내 순서는 아래 사진·소개 우선 표시 기준을 따르며, 목록 데이터가 같으면 페이지 순서도 같다. 카탈로그 변경 중의 페이지 이동은 기존 번호 기반 페이지네이션의 영향을 받는다.
- `category` 지정 시 해당 유형만 아래 사진·소개 우선 표시 기준으로 조회한다. 요청·응답 DTO와 전체 건수는 유지한다. 맞춤 추천 점수 및 찜 목록 정렬은 기존 계약을 유지한다.


## 2026-12-22 · 관광지 탐색의 사진·소개 우선 표시

- `GET /api/v1/destinations/`의 유형별 내부 순서를 표시 가능한 사진·소개를 모두 가진 곳 → 사진만 있는 곳 → 소개만 있는 곳 → 둘 다 없는 곳으로 정렬한다. 같은 상태는 이름·ID 오름차순이다. 유형 미지정 시 사진 보유 여부로 먼저 나눈 뒤 네 유형을 교차하고 전체 건수를 유지하며, 유형 지정 시 해당 유형 안에서 같은 우선순위를 적용한다. 지역·검색어 필터를 먼저 적용하고 정렬 후 페이지를 나눈다.
- 표시 순서는 검토된 TourAPI 출처·참조 ID, 사진 URL·크레딧·공공누리 Type1/Type3·원본 출처 일치, 소개문 출처를 확인한다. 임의 URL·미허용 콘텐츠는 우선 노출하지 않는다. 외부 이미지가 실제로 로드되는지는 브라우저에서 확인되며 실패 시 대체 표시한다. 내부 표시 보유 여부는 응답 DTO나 DB에 추가하지 않는다.
- 맞춤 추천 점수·추천 순서·찜 순서는 유지한다. 카드의 요금 미확인은 무료나 0원을 뜻하지 않으며, 공개 요금만 표시한다. 사진·소개 보유 여부는 탐색 화면 배치에만 사용하고 AI 전달이나 별도 추천 점수로 저장하지 않는다.


## 2026-12-22 · 상세 화면 대표 사진 실시간 조회

- `GET /api/v1/destinations/{id}/photo/`는 로그인 없이 호출한다. 저장된 사진이 없고 TourAPI 원본 ID가 있는 장소만 `detailCommon2`를 조회해 `image_url`, `image_title`, `image_credit`, `image_license_code`, `image_source_url`, `image_license`, `image_license_url`을 반환한다. 공공누리 Type1·Type3이고 관광공사 사진 주소일 때만 값이 있으며, 그 밖의 경우·외부 오류·한도 초과는 모두 200과 null 값이다. 없는 장소는 404, IP당 분당 30회를 넘으면 429다.
- 응답과 사진 주소는 DB에 저장하지 않는다. 호출 한도 보호를 위해 서버 메모리에 결과를 6시간 두고, 한도 초과 뒤 10분은 외부 호출을 멈춘다. 서버 키는 `DATA_GO_KR_KEY`다. 프론트는 상세 화면에서만 호출하며 목록은 일러스트를 유지한다.

### 일정 관광지 검색 페이지와 관계 목록 사진 (2026-12-22, A)

- 직접 일정 작성은 기존 `GET destinations/?city_id={id}&search={query}&page={n}&page_size=10`을 사용한다. DB 검색·정렬·조회 가능 범위와 API 응답은 유지한다. 화면은 기존 `count`, `next`, `previous`, `results`로 페이지를 표시한다. 선택한 장소는 결과 페이지와 별도로 유지하며 서버 검색 결과에 추가하지 않는다. 도시 변경은 장소 선택·페이지를 초기화하고 검색어 변경은 페이지·결과만 초기화한다. 진행 중 요청은 취소하고 요청 번호를 확인해 이전 결과의 덮어쓰기를 막는다.
- 회원 전용 `GET users/{id}/followers/`, `following/`의 항목은 기존 `id`, `nickname`, `following`에 `avatar_url`을 추가한다. 활성 계정의 기존 공개 사진 URL(`/api/v1/users/{id}/avatar/?v=...`)을 재사용하며 사진이 없으면 null이다. 이메일·아이디·파일 저장 경로는 제공하지 않는다. 인증·페이지 처리·비활성 계정 제외·no-store 계약을 유지한다. DB 모델 변경은 없다.
- 프로필 사진은 44px 원형으로 표시하며 로딩 실패와 null에는 로컬 기본 SVG를 사용한다. 사진 URL이 바뀌면 새 URL을 다시 시도한다. 닉네임과 같은 링크 안의 사진은 장식 이미지로 처리해 접근성 이름을 중복하지 않는다.

### 재조정에서 기존 출발편 재사용 범위 (2026-12-22, A)

- 승인 후보에서 출발 일정의 종료 시각이 저장된 일정과 달라지면, 기존 선택 시간표를 새 출발 조건의 근거로 사용하지 않는다. 구간은 `UNVERIFIED`/`ROUTE_RESELECTION_REQUIRED`로 반환한다. 승인 후 기존 `invalidate_segments`로 해당 선택을 STALE 처리하고 사용자가 새 조건으로 다시 선택한다. 변경 전 출발편을 놓친다는 이유만으로 정상적인 지연 재조정이 막히는 문제를 수정했다.
- 출발 조건이 그대로인 선택 시간표의 부족/출발편 놓침 차단, 시각 겹침·고정/과거 보호·계획 버전·정책 권한·승인 응답은 유지한다. DB 모델·API 필드 추가 없음.

## 2026-12-22 · 게시판 사진

- 게시글 응답에 읽기 전용 `images: [{id, url}]`를 업로드 순서로 추가했다. 첫 항목이 대표 사진이다. 게시글 POST/PATCH 본문으로는 바꿀 수 없다.
- `POST posts/{id}/images/`: 작성자 전용, CSRF 필요, `multipart/form-data`의 `images` 필드 1개 이상. 게시글당 합계 10장, 한 장 5 MiB·1,600만 픽셀 이하의 정지 JPEG/PNG/WebP. 한 장이라도 거절되면 전체를 저장하지 않는다. 성공은 201과 전체 사진 목록.
- `GET posts/{id}/images/{image_id}/`: 게시글을 볼 수 있는 사람에게만 `image/webp`를 `no-store`로 제공한다. 공개 글은 누구나, 비공개 글은 작성자만. 삭제 상태 글과 비활성 작성자의 사진은 404.
- `DELETE posts/{id}/images/{image_id}/`: 작성자 전용, 204. 게시글 삭제 시에도 파일을 함께 지운다.
- 저장 시 방향을 바로잡고 긴 변 1600px 이하 WebP로 다시 인코딩해 위치 정보 등 원본 메타데이터를 남기지 않는다.

- 작성자는 자기 글에 좋아요를 누를 수 없고(400), 과거에 저장된 본인 좋아요는 `like_count`에서 제외한다. 작성자의 `courses/{id}/copies/` 요청도 400이다.

## 2026-12-22 · 예산·지출·요금 기능 제거

제거 이유: API 정책에 따라 예산 저장 불가, 소비자의 불필요한 동작 증가.

이 절이 위의 예산·지출·환율·요금·비용 관련 설명보다 우선한다. DB 테이블과 저장된 값은 유지하며 마이그레이션은 없다.

- 삭제한 API: `trips/{tid}/expenses/`(목록·상세), `trips/{tid}/expense-summary/`, `exchange-rates/` (모두 404).
- 여행 응답·입력에서 `budget`, `budget_is_hard_limit`을, 여행 설정에서 `default_budget`을 뺐다. 항공 일정의 `estimated_amount`, `currency_code`도 뺐다. 보내면 무시한다.
- 저장 구간 응답에서 `amount`, `currency_code`, `cost_status`, `cost_basis`, `cost_components`, `fuel_estimate_inputs`를, `route-summary/`에서 `cost`를 뺐다.
- 교통 검색 응답에서 `costs`, `total_cost`, `fuel_estimate`를 뺐다. `budget`, `budget_is_hard_limit`은 공통 DTO에는 남아 있지만 검색에서 사용하지 않는다. 추천 순위는 소요시간 0.75, 환승 0.25로 계산한다. 자동차 조회의 유가(오피넷) 조회와 연료비 계산을 삭제했다.
- AI 제안 후보에서 `known_cost`, `currency_code`를 뺐고 `BUDGET_*`, `TOTAL_COST_UNVERIFIED` 판정을 하지 않는다. AI 상담에 예산을 보내지 않는다.
- 관광지 응답에서 `price_info`, `price_source_url`, `price_checked_at`, `price_status`를 뺐다. `menu_info`, `website_url`은 유지한다.
- 여행과 여행 설정의 `priority`에서 `COST`를 받지 않는다(400). 이미 저장된 `COST`는 응답에서 `BALANCED`로 보이며 DB 값은 유지한다.


## 2026-12-22 · 상담 초안의 조건 확인

- `POST ai/sessions/{id}/draft/`는 확정 조건의 notes를 사용 가능한 여행 도시 카탈로그의 이름·현지 이름·유형 및 지원하는 시간/걷기/동행 조건에 연결한다. 확인 불가 표현이나 일치 후보 없음, 찾을 수 없는 명시 장소는 400 `error.fields.conditions`로 조건 재입력을 요청하고 새 초안을 저장하지 않는다. 장소 검색 서비스 장애는 503으로 재시도를 안내한다. 둘을 같은 후보 없음으로 처리하지 않는다.
- 인사말 또는 조건 없음도 400으로 취향 입력을 요청한다. 정상적인 시간·걷기·동행 조건만 있는 경우는 기존 초안 흐름을 유지한다. 관광지 관련 메모는 실제 후보를 제한하며 지원하지 않는 표현은 추정하지 않는다. 기존 201 초안/승인/버전 계약과 모델 필드는 유지한다.
- `GET .../conditions/`는 현재 notes를 확인할 수 없으면 기존 잘못된 초안을 재개시키지 않도록 `last_proposal_id: null`을 반환한다. 조건 자체와 저장 일정/기존 초안 레코드는 삭제하지 않는다.


## 2026-12-22 · 조건 추가의 저장 전 확인

- `PATCH ai/sessions/{id}/conditions/`에서 새 notes를 추가하면 초안과 같은 카탈로그 일치 검사를 저장 전에 수행한다. 확인 불가 조건은 400 `error.fields.notes`로 반영하지 않았음을 안내하고 조건 revision 및 이전 초안 연결을 유지한다. 과거 잘못된 notes의 삭제는 허용한다. 오래된 revision은 계속 409다.
- `POST .../consult/`에서 추출한 notes가 확인되지 않으면 이전 조건을 보존하고 조건 수정 안내를 assistant_message로 반환한다. 대화 쌍과 대화 revision은 기존처럼 저장하며 조건으로 미확인 텍스트를 등록하지 않는다. 기존 응답 필드는 유지한다.


## 2026-12-22 · 일반 취향 표현의 조건 정규화

- 기존 상담 notes에 사진 명소/사진명소/사진 찍기 좋은 곳/포토존/인생샷 등 표현과 띄어쓰기를 같은 사진 취향으로 해석한다. 힐링·데이트·산책·야경·역사·실내/야외·아이 동반 등의 표현도 이름/유형 기반 후보 검색 힌트로 처리한다. 사진 등 넓은 취향과 카페·숲·호수 같은 구체 유형이 함께 있으면 구체 유형을 우선한다. 새 응답 필드나 모델 변경은 없다.
- 취향 표현 허용은 장소의 사진 품질·혼잡도·실내/접근성/아이 적합성을 확정하는 것이 아니다. 입력 의미를 해석할 수 없거나 후보가 없는 경우의 기존 400 안내와, 외부 검색 장애의 503 구분을 유지한다.


## 2026-12-22 · 대표 테마 선택과 선택 가능 여부

- 상담 조건 응답에 `theme_options: [{value, available}]`를 추가한다. value는 사진·풍경/숲·호수/바다·해변/문화·전시/역사·유적/산책·공원/음식점/카페·디저트 8개이며 available은 여행 도시의 사용 가능한 카탈로그 후보 유무다. 기존 요청/응답 필드를 제거하지 않는다.
- `PATCH .../conditions/`는 기존 notes 배열에 메뉴 값을 받아 저장한다. 메뉴 값은 최대 3개, 전체 notes는 기존대로 최대 5개다. 메뉴 테마끼리는 합집합 후보를 찾고 기타 대화 조건은 추가 조건으로 유지한다. 선택 테마 하나라도 후보가 없으면 기존 400 notes 안내로 반영하지 않는다. 제거는 계속 가능하다.
- 생성 내부 후보에는 선택 테마를 나타내는 숫자 interest_slots를 붙이고 테마별로 후보를 번갈아 선정한다. 장소 이름·외부 식별자는 전송하지 않는다. 이 슬롯은 공개 제안 DTO나 DB 모델 필드가 아니며 테마 다양성을 위한 선호 정보다. 기존 승인·버전·보호 일정 검증 규칙은 유지한다.


## 2026-12-22 · 초안 후보 우선순위와 중복 처리

- 공개 API/모델 필드 변경 없이 새 장소 후보를 소유자의 선호 유형·찜·방문 유형 이력과 최근 제안 노출에 따라 정렬하고 동점은 분산한다. 선택한 테마와 도시/유형의 다양성을 유지한다. 점수·개인 이력 원문·외부 공급원 필드는 AI 응답 DTO나 추가 DB 필드에 저장/전송하지 않는다.
- 이미 현재 일정에 등록되었거나 소유자가 방문한 장소는 기본 새 장소 후보에서 제외한다. required_destination_ids로 명시한 장소는 유지해 사용자가 요청한 재방문/기존 일정 조정은 계속 가능하다. 기존 일정 자체는 후보 생성만으로 삭제·교체하지 않는다.

## 2026-12-22 · 상담 장소 미리보기

- `GET /api/v1/ai/sessions/{id}/place-preview/?name=` — 로그인한 본인 상담에서 AI가 `[[name]]`으로 표시한 이름만 조회(그 외 404), 분당 40회.
- 응답: `name, found, destination_id, category_code, country_code, city_name, description(최대 약 160자)`와 사진 필드(`image_url, image_title, image_credit, image_license_code, image_source_url, image_license, image_license_url`).
- `found=false`여도 저장 일정·최근 수동 초안·장소명의 도시 접두어·단일 방문 도시로 확인한 국가/도시를 반환한다. 여러 국가에서 도시를 특정할 수 없으면 `country_code=null, city_name=''`이다. 프론트는 등록된 원래 장소명과 도시로 국내(KR)는 카카오맵, 해외는 Google Maps 검색 링크를 생성한다. 국가 미확인은 전역 Google Maps 검색을 사용하며 외부 지도 API 조회/DB 저장은 추가하지 않는다.
- 상담 답변 `content`에는 장소 표시 `[[이름]]`이 포함될 수 있다.

## 2026-12-22 · 초안 승인·직접 수정의 일정 빼기

- `edits[]` 항목에 `remove: true`를 추가했다. `index` 또는 `itinerary_id`만 함께 보낸다. `remove`가 아니면 `day_index, sort_order, start, end`가 모두 필요하다.
- 승인(`.../ai-proposals/{id}/approval/`)과 직접 수정(`ai/sessions/{id}/arrange/`)에 적용한다.

## 2026-12-22 · 여행 생성의 통화 선택값

- `POST /api/v1/trips/`의 `base_currency_code`는 선택값이다. 생략하면 회원 기본 통화, 없으면 첫 방문 도시 국가의 기본 통화를 저장한다. 응답에는 계속 포함한다.

## 2026-12-22 · 교통편 검색을 카카오맵 화면과 직접 입력으로 교체

팀 합의에 따른 변경. 이 절이 위의 교통 검색·시간표·후보 선택·거리 제한 설명보다 우선한다.

- 삭제(404): `transport/search/`, `transport/locations/search/`, `transport/stops/search/`, `trips/{tid}/route-search/`, `trips/{tid}/segment-distance/`. TAGO·오피넷 어댑터도 삭제했다.
- `GET trips/{tid}/segment-places/?from_itinerary_id=&to_itinerary_id=`: `origin`, `destination`에 `{name, latitude, longitude}` 또는 null. 관광지 좌표나 이름이 같은 카카오 장소만 쓰며 저장·캐시하지 않는다.
- `PUT trips/{tid}/route-segments/selection/`: `from_itinerary_id`, `to_itinerary_id`, `expected_plan_version`, `mode`, `duration_min`(1~10080), `transfer_count`(선택), `note`(선택, 200자). `option_id`, `query`는 받지 않는다. `provider=MANUAL`, `status=VALID`로 저장하고 이전 값은 지운다.
- 구간 응답에 `note`를 추가했다. `route_segment.note` 열을 더하는 `transport.0002` 마이그레이션이 필요하다.
- 일정 검증은 직접 입력한 소요 시간을 사용한다. 예전에 저장한 TAGO 구간은 다시 선택하도록 안내한다.

## 2026-12-23 · 해외 상담 장소의 확인과 같은 참조 유지

- 기존 `constraints.manual_places[]`와 후보 `changes[].manual_place`에 optional `google_place_id`, `location_confirmed`를 추가한다. 참조가 없는 기존 수동 장소에는 해당 optional 필드를 내보내지 않는다. 이름은 원래 사용자/상담에서 사용한 값이며 Google 응답의 이름·주소·좌표·원문은 저장하지 않는다. Itinerary의 기존 google_place_id 필드를 사용하므로 모델/마이그레이션 추가는 없다.
- 상담 초안은 DB 한글/현지 이름을 우선 확인하고 해외 누락 장소는 기존 Google Places로 확인한다. ID는 서버에만 보관하며 일정 생성 AI에는 M 참조/일차·식사 힌트만 보낸다. 직접 제안 API가 외부 ID를 받는 경우에도 생성 전에 실제 ID/이름/국가·도시를 검증하고, 승인 전에는 재조회한다. 사용자의 장소·위치 확인이 있는 경우 같은 국가의 근교/다른 명칭을 연결할 수 있다. 다른 국가 또는 변경된 ID는 거부한다.
- `POST ai/sessions/{id}/draft/`에 선택적 `skip_recommended_places: string[]`(최대 6개), `confirmed_places: [{query, city_id, google_place_id}]`(최대 6개)를 추가한다. 제외/확인은 현재 상담이 추천했거나 요청 조건에 있는 이름과 여행 도시에만 적용한다. 제외는 상담 추천에만 적용되며 별도 필수 장소 조건은 유지한다. 요청에는 Google 미리보기 원문을 보내지 않는다.
- 확인 불가는 400 PLACE_RESOLUTION_FAILED, 조회 장애는 503 PLACE_RESOLUTION_FAILED/retryable로 반환한다. error.fields.conditions와 place_checks에는 원래 문의 이름·상태·추천 여부를 담는다. 상태는 not_found/unsupported/ambiguous/name_confirmation/wrong_city/limit/unavailable 등이 있으며, 표시/확인이 필요한 경우 policy를 통과한 요청 한정 preview 및 confirmation 또는 options를 반환한다. 해당 미리보기는 클라이언트 표시용이며 DB·캐시·AI 입력에 넣지 않는다.
- 성공 응답의 place_checks는 catalog/added/exists/excluded를 사용하고 Google 확인은 provider:GOOGLE_PLACES로 구분한다. 누락·모호한 이름을 다른 DB 후보로 조용히 바꾸지 않으며, 사용자가 추천 제외를 명시한 경우에만 다른 조건으로 초안을 만들 수 있다. 초안/승인/멱등성/버전·보호 일정 규칙은 유지한다.


## 2026-12-23 · 상담 목록을 그대로 담는 기본 초안

- `POST ai/sessions/{id}/draft/`의 기본값은 이름 복사 모드다. 상담이 추천한 이름은 DB 매칭 성공 시 destination_id, 실패 시 원래 상담 이름의 manual_place로 담는다. DB 부재·지도 확인 미실행을 초안 생성 거부 사유로 삼지 않는다. 같은 추천 이름이 방문 조건에도 있으면 일차·식사 힌트를 보존한다.
- 선택적 verify_recommended_places:boolean(default=false)을 추가한다. true 또는 confirmed_places가 있는 경우는 기존 지도 확인 모드로 동작한다. Google 참조를 붙이는 경우의 정책·국가/ID 재검증을 완화하지 않는다. 기본 모드의 미확인 이름에는 Google ID를 생성하거나 부착하지 않는다. 기본 모드에서 복사한 이름은 여행의 국내 도시 중 한 곳에서 카카오 장소 하나로 확정될 때만 kakao_place_id를 붙이고, 그때는 해당 도시를 사용한다. 후보가 여럿이거나 없거나, 이미 일정에 있는 ID이거나, 조회에 실패하면 ID 없이 이름만 복사하며 초안을 실패시키지 않는다. 조회 실패가 한 번 나면 남은 이름은 조회하지 않는다.
- place_checks에 copied/deferred 상태를 추가한다. copied는 이름을 담았으며 위치/운영시간은 미확인이라는 뜻이다. 여러 도시의 임시 일정 도시 배정에는 city_provisional/city_name을 표시용으로 추가한다. deferred는 기간·속도·장소 수 한도로 이번 초안에서 보류한 이름이다.
- 상담 목록이 있으면 기본 모드는 그 목록과 명시 필수 장소만 새 장소 후보로 보내고 기존 저장 일정은 보존한다. 추가 취향이 없어도 상담 목록 자체로 초안 생성 및 재개가 가능하다. 제안 승인·버전·시간·보호 일정 검증은 유지하며 새 DB 모델/마이그레이션은 없다.


## 2026-12-23 · 상담 목록 초안의 실제 시간표 배치

- 상담 목록 우선 모드의 제안은 서버가 해당 D/M 후보를 실제 ADD 변경으로 배치해 기존 candidates[].changes에 반환한다. 모델의 후속 선택에서 수동 이름이 빠져 승인 불가가 되는 경로를 제거한다. 새 공개 모델 필드는 추가하지 않고 기존 승인/버전/보호 일정 검증을 유지한다.
- 시작·종료 시각은 계획 기본값이며, 안전한 시간 슬롯을 찾기 어려운 미래 날짜는 start/end:null인 ‘시간 미정’ 행을 반환할 수 있다. 일정표 행 자체는 존재하고 사용자가 시간을 수정하거나 기존 승인 API로 저장할 수 있다. 과거 날짜·충돌·속도 상한은 검증을 우회하지 않는다.
- 이미 일정에 있는 필수 장소는 중복 ADD하지 않는다. 추가할 상담 장소가 없는 경우 CHAT_NO_NEW_PLACES, 남은 날짜에 배치할 수 없는 경우 CHAT_SCHEDULE_UNAVAILABLE로 구분한다. 기존 일정은 제안 생성만으로 바꾸지 않으며 승인 후 Itinerary에 저장한다.


## 2026-12-23 · 상담 추천 장소의 누적 초안

- 기존 초안 요청·응답 필드는 유지한다. 추천 원천을 가장 최근 답변에서 같은 상담의 전체 AI 답변으로 변경했다. 처음 언급한 순서로 누적하며 공백·대소문자·유니코드 차이는 같은 이름으로 보고 중복 추가하지 않는다. 다른 상담 및 사용자 메시지의 장소 표시는 섞지 않는다.
- 저장된 일정과 명시 조건에 이미 있는 장소는 새 추천 수용 한도를 소비하지 않는다. 기존 상담 장소도 skip_recommended_places로 명시적 제외할 수 있다. 새 상담은 별도의 추천 목록이다.
- 기본 복사 모드는 기존 여행 기간·속도별 한도와 최대 12개 후보 한도를 유지하며 초과는 deferred로 알린다. 명시 조건과 카탈로그·수동 장소의 합계도 한도에 포함한다. 실제 일정은 기존 승인 API를 통해서만 바뀐다. 별도 위치 확인 모드의 6개 한도는 유지한다.

## 2026-12-23 · 1차 테스트 조치로 추가된 계약

`codex/home-design` 병합으로 들어온 변경을 코드 기준으로 기록한다. DB 모델·마이그레이션 변경은 없다. 추천 정렬, 준비물 중복 판정, 준비물 AI 전달값은 이 절이 위의 설명보다 우선한다.

### 주변 장소

- `GET /api/v1/destinations/{id}/nearby/`: 로그인 없이 조회한다. 기준 장소에서 5km 안의 카탈로그 장소를 가까운 순으로 최대 6곳 반환한다. 응답은 `{results, count}`이며 각 항목은 공개 장소 필드에 `distance_m`(직선거리, 정수 m)을 더한다. 기준 장소에 좌표가 없으면 빈 목록, 조회할 수 없는 장소는 404다. 거리는 저장하지 않는다.

### 일찍 마무리 조건과 초안 경고

- 상담 조건에 `early_end_days`(일차 정수 배열, 최대 31)를 추가했다. 조건 응답은 `early_end_days`와 `early_end_by`("15:00")를 반환하고 `PATCH ai/sessions/{id}/conditions/`는 `early_end_days`를 받는다. 여행 기간을 벗어난 일차는 제외한다.
- 초안 제약(`constraints`)에도 `early_end_days`가 있다.
- 상담 조건에 `meals`(`BREAKFAST`/`LUNCH`/`DINNER` 배열, 최대 3)를 추가했다. 조건 응답이 반환하고 `PATCH ai/sessions/{id}/conditions/`가 받는다. 초안 제약(`constraints`)에도 `meals`가 있으며, 요청한 끼니에 음식점을 넣지 못한 날이 있으면 후보에 `BREAKFAST_NOT_INCLUDED`·`LUNCH_NOT_INCLUDED`·`DINNER_NOT_INCLUDED` 경고를 붙인다. 경고는 승인을 막지 않는다. DB 마이그레이션은 없다.
- 일정 생성·시각(일차) 변경, 항공편 저장, 초안 승인 뒤에는 서버가 그날의 시각 있는 일정 `sort_order`를 시간순으로 다시 배정한다. 시각 없는 일정·취소 일정·출입국 표시는 자리를 지킨다. 다른 일정의 `sort_order`가 바뀔 수 있어 화면은 목록을 다시 읽는다.
- 여행 응답에 읽기 전용 `departure_city_name`(없으면 `null`)을 추가했다.
- 국제선 항공편을 저장하면 같은 방향의 시각 미정 "출국"·"입국" 일정(`journey_boundary`)을 삭제한다. 방문 기록·지출이 연결됐거나 시각을 정한 일정은 남긴다.
- 초안 후보의 경고 코드에 `EARLY_END_NOT_MET`(해당 일차의 일정이 15:00을 넘김)과 `FAR_APART_SAME_DAY`(같은 날 새 장소 간 직선거리 15km 초과, 걷기 적게는 8km 초과)를 추가했다. 경고는 승인을 막지 않는다.

### 추천과 준비물

- `GET destinations/recommendations/`: 도시·국가를 지정하지 않으면 찜하거나 방문한 도시의 장소를 우선한다. 그 지역 후보가 `limit` 이상이면 그 안에서만 추천한다. `reasons`에 지역 이유가 붙고, 지역만 일치해도 `personalized`가 true다. `score`는 기존 유형 기준 그대로다. 정렬 점수가 같으면 소개·사진이 준비된 장소가 먼저다.
- `POST trips/{tid}/checklist-recommendations/`: 응답에 `season`(계절 이름 문자열, 출발일이 없으면 null)과 `notes`(문자열 배열)를 추가했다. AI에는 기존 값에 계절 이름을 더해 보낸다(출발일은 보내지 않는다).
- 추천과 `checklist/bulk-add/`는 뜻이 같은 준비물(예: 신분증 / 여권 대신 신분증)을 중복으로 본다.

## 2026-12-23 · 닉네임 중복 차단

- `POST auth/signup/`과 `PATCH accounts/me/`는 다른 계정이 쓰는 `nickname`을 400 `error.fields.nickname`("이미 사용 중인 닉네임이에요.")으로 거절한다. 대소문자를 구분하지 않고 앞뒤 공백을 뺀 값으로 비교하며, 비활성(탈퇴) 계정의 닉네임도 포함한다.
- 이미 중복된 기존 계정은 그대로 두며, 자기 닉네임을 그대로 다시 저장하는 요청은 허용한다. 요청·응답 필드와 DB 모델은 바꾸지 않았다.
- `GET auth/nickname-check/?nickname=`: 로그인 없이 `{available}`을 반환한다. 위와 같은 기준으로 비교하며 아무것도 저장하지 않는다. 빈 값이나 50자 초과는 400, 비로그인 요청은 IP당 분당 30회를 넘으면 429다. 사용 가능 응답은 닉네임을 예약하지 않으며 가입 시 다시 검사한다.
- `GET auth/username-check/?username=`: 로그인 없이 `{available}`을 반환한다. 가입과 같은 규칙(정규화 후 일치 비교)을 쓰며 형식에 맞지 않거나 빈 값은 400 `error.fields.username`, 비로그인 요청은 IP당 분당 30회를 넘으면 429다. 저장하거나 예약하지 않고 가입 시 다시 검사한다.

## 2026-12-23 · 로그인 세션 만료

- 로그인 세션은 마지막 요청부터 2시간 뒤 만료된다. 요청할 때마다 2시간을 다시 센다. 만료 뒤 로그인이 필요한 요청은 기존과 같이 401 `AUTHENTICATION_REQUIRED`다. 요청·응답 필드와 DB 모델은 바꾸지 않았다.

## 2026-12-23 · 작성자 프로필 사진

- 게시글, 댓글, 공유 코스 응답에 `author_avatar_url`(문자열 또는 `null`)을 추가했다. 값은 기존 공개 프로필 사진 주소(`/api/v1/users/{id}/avatar/?v=…`)다. 기존 필드와 DB 모델은 바꾸지 않았다.

## 2026-12-23 · 프로필 사진 삭제

- `DELETE /api/v1/accounts/me/avatar/`를 추가했다. 본인 세션과 최신 CSRF 토큰이 필요하다. 사진과 저장 파일을 지우고 `avatar_url`이 `null`인 내 정보를 200으로 반환한다. 사진이 없어도 200이다. 미인증은 401, CSRF 실패는 403, 동시 변경 충돌은 409다. DB 모델 변경은 없다.
- 화면은 사진이 있으면 삭제만 제공한다(등록 → 삭제 → 재등록). `PUT`의 교체 동작은 API에 그대로 남아 있다.

## 2026-12-23 · 공유 코스 장소 개수

- 공유 코스 응답에 `place_count`(정수)를 추가했다. 공개한 코스에 담긴 방문·활동 일정 수다. DB 모델 변경은 없다.

## 2026-12-23 · 닉네임 중복확인 (로그인 상태)

- `GET auth/nickname-check/`를 로그인 상태에서 호출하면 본인 닉네임은 중복으로 보지 않는다(대소문자만 바꾸는 경우). 응답 형식은 같다.

## 2026-12-23 · 예산·지출 복구와 직접 입력 교통비

2026-12-22에 제거한 계약 가운데 아래만 되살렸다. DB 모델과 마이그레이션 변경은 없다.

- 여행 `POST`·`PATCH`와 응답의 `budget`(선택, 0 이상, `null` 허용).
- `trips/{id}/expenses/`(목록·생성·수정·삭제), `trips/{id}/expense-summary/`, `exchange-rates/`(참고용, 저장하지 않음).
- 교통편 직접 저장 `PUT trips/{id}/route-segments/selection/`에 `fare`(선택, 전체 인원 합계, 여행 기준 통화, 통화의 소수 자릿수 이하). 구간 응답에 `amount`, `currency_code`를 추가했다.
- 지출 요약의 `estimated_total`은 직접 입력한 `fare`만 더한다. 인원이나 통화가 바뀐 구간, 재확인이 필요한 구간은 `estimated_unknown_count`로 센다. `segment_estimated_total`, `flight_estimated_total`, `flight_unknown_count`는 되살리지 않았다.
- 되살리지 않은 것: 필수 예산 상한, 외부 교통 조회의 요금, 항공비 입력, 관광지 요금 안내, 여행 취향의 예산·비용 우선순위.

## 2026-12-23 · 직접 입력 교통비의 지출 연동

- 교통편 직접 저장에 `fare`가 있고 여행에 시작일이 있으면 지출 1건(카테고리 `TRANSPORT`, 내용 `교통비`, 날짜는 출발 일정의 일차, 여행 기준 통화)을 만든다. 같은 구간을 다시 저장하면 그 지출을 갱신하고, `fare` 없이 저장하면 지운다.
- 구간이 삭제되거나 재입력이 필요해지면(일정·여행 조건 변경) 연결된 지출을 지운다. 직접 추가한 지출은 건드리지 않는다. 일정 상태만 `PLANNED`·`VISITED` 사이에서 바꾸면 지출은 남긴다.
- DB: `expense.route_segment_id`(nullable, unique) 추가. 마이그레이션 `records.0004_expense_route_segment`. 요청·응답 필드는 바뀌지 않았다.

## 2026-12-23 · 대중교통 통합

- 교통편 직접 저장과 여행 취향의 선택지에서 철도·버스·지하철·트램을 `대중교통`(`TRANSIT`) 하나로 합쳤다. API의 교통수단 코드와 저장된 값은 그대로이며, 허용 교통수단 검사에서는 다섯 코드를 같은 묶음으로 본다. 마이그레이션은 없다.

## 2026-12-23 · 해외 구간 교통편의 Google Maps 길찾기

- 교통편 정하기 화면은 양쪽 일정의 방문 도시 country_code로 지도 제공자를 선택한다. 두 일정이 모두 KR이면 기존 KakaoMapFrame과 segment-places 조회를 유지하며, 해외를 포함한 구간은 저장된 장소명·도시·국가와 선택적 google_place_id로 Google Maps Directions URL을 만든다.
- 해외 구간에서는 segment-places 및 Kakao 조회를 하지 않는다. Google Maps 길찾기를 새 탭에서 열며 대중교통을 초기 이동 방식으로 사용한다. Google Directions API 호출/키 추가/외부 응답 저장은 없다. 교통편 직접 저장 API·버전 검증은 그대로다.
- URL은 고정 https://www.google.com/maps/dir/ 주소와 api=1, origin, destination, travelmode=transit, 검증된 origin_place_id/destination_place_id로 생성한다. [Google Maps URLs 공식 문서](https://developers.google.com/maps/documentation/urls/get-started#directions)를 따른다.

## 2026-12-23 · 카카오 장소 ID·URL 저장과 직접 일정의 외부 검색

- 저장: `itinerary.kakao_place_id`, `kakao_place_url`(trips.0006). 카카오 장소명·주소·좌표는 저장하지 않는다. URL은 ID로 만든 `https://place.map.kakao.com/{id}`다. 일정 응답에 두 필드를 읽기 전용으로 추가했다.
- 검색: `POST trips/{tid}/place-lookup/` `{city_id, query}` → `{source, results:[{id,name,address,map_url,attributions}]}`. 국내는 카카오, 해외는 Google이며 저장하지 않고 `no-store`로 응답한다.
- 연결: 일정 POST·PATCH의 `external_place: {id, query}`. 서버가 공급원에 다시 확인한 뒤 저장한다(국내는 같은 검색어로 재검색, 해외는 ID 조회). 생성 때 제목이 없으면 검색어를 제목으로 쓴다. DB 관광지 연결과 함께 보낼 수 없다.
- AI 초안: 카카오 확인에서 이름이 일치하는 결과가 하나일 때만 `manual_places[].kakao_place_id`를 담아 승인 때 일정에 저장한다. 여러 곳이면 이름만 저장한다. ID는 GMS에 보내지 않는다.

## 2026-12-23 · 국내 지도는 카카오, 해외 지도는 Google

- `GET trips/{tid}/itineraries/{pk}/map-place/`: 국내 일정의 좌표를 Google Places 대신 Kakao Local로 조회한다. `source`는 `KAKAO_LOCAL`이며 좌표는 저장하지 않는다. 서버 키는 `KAKAO_REST_API_KEY`다.

- 국내 일정에 저장한 Kakao 장소 ID가 있으면 `map-place`는 이름 검색 결과(최대 15건) 중 ID가 같은 곳만 돌려준다(`matched_by: PLACE_ID`). 없으면 빈 결과이며 화면은 `link/map/장소ID` 링크를 보여 준다. ID가 없는 일정은 기존대로다(`matched_by: NAME`).

## 2026-12-23 · 장소 ID 기준 지도 표시

- `map-place`: 저장한 Kakao 장소 ID가 없고 DB 관광지도 없으면 외부 검색 없이 `source: NONE`, 빈 결과를 돌려준다. 앞서 적은 이름 검색(`matched_by`)은 없앴다.
- 2026-12-24 변경: 저장한 Kakao·Google 장소 ID, 연결한 관광지, 이름이 같은 DB 관광지가 모두 없는 국내 방문·활동 일정은 `도시명 + 제목`(개인정보 가림)으로 검색해 결과(최대 15건)를 `source: KAKAO_LOCAL`, `auto_select: null`로 돌려준다. 화면은 첫 결과를 지도에 표시하고 확인을 요청한다. 선택과 좌표는 저장하지 않는다. 위의 '외부 검색 없이 빈 결과'를 대체한다.
- `GET trips/{tid}/map/?places=1`: 저장한 Google Place ID의 위치를 조회해 `stops`·`connections`에 포함한다(`attributions` 포함, 최대 30곳). `unresolved`는 위치를 못 받은 저장 장소 수다. `places`가 없으면 Google을 호출하지 않는다.
- `POST map/route/`: 요청한 두 일정의 Place ID만 조회한다.

## 2026-12-23 · 추천 다양성과 필수 장소 분리

- 상담 conditions GET/PATCH에 allow_similar_places:boolean(default=false)를 추가했다. 일반적인 선호는 반복 허용으로 보지 않고 명확한 단일 유형 요청/취소 또는 사용자의 체크박스 변경으로 설정한다. 기존 조건의 누락값은 false다. Conditions JSON 내 저장이므로 마이그레이션은 없다.
- 조건 응답에 recommendation_candidates:[{query,destination_id,place_type,type_label}]를 추가했다. 본인 상담 전체의 추천을 중복 없이 유지하고 새로고침 후에도 후보를 복원한다. 읽기 전용이며 PATCH 입력으로 받지 않는다. places는 사용자가 요청한 꼭 갈 장소이며 추천 후보를 자동으로 places에 승격시키지 않도록 상담 지시를 보완했다.
- 기본 상담 목록 초안에서 필수 장소를 우선 배치하고 추천에는 세부 유형 하루 1곳 기본 제한을 적용한다. 같은 유형의 전체 추천 상한도 여행 일수로 제한하며 저장된 일정과 필수 장소를 우선 계산한다. 필수 장소에는 다양성 제한을 적용하지 않는다. 반복 허용에서는 추천 유형 제한을 해제하되 기존 시간·고정 일정·후보 수 검증은 유지한다.
- place_checks의 alternative 상태 및 reason=variety/schedule은 다양성/시간 배치에 따라 다른 후보로 보관한 장소다. 일정에 들어가지 못한 선택적 추천을 필수 장소 누락 오류로 처리하지 않는다. 프론트는 다른 추천 후보에서 꼭 갈 장소로 선택해 기존 places PATCH와 초안 재생성 경로로 우선 반영한다.
- 유형은 저장된 원래 장소명/카탈로그 대분류의 보수적인 로컬 규칙으로 추정한다. 제공자가 검증한 분류가 아니며 미분류는 일괄 제한하지 않는다. 새 외부 조회나 미확인 좌표·운영시간 생성은 없다.


## 2026-12-23 · 해외 초안 반영의 출국·입국 준비 일정

- 해외여행 판정은 기존 trip_type과 동일하게 출발 도시 국가(없으면 KR)와 방문 도시 국가를 비교한다. 제안 승인 트랜잭션에서 첫날 맨 앞 출국/마지막 날 맨 뒤 입국 준비 일정을 누락 시 추가한다. 이미 등록된 실제 출국·입국 항공편 또는 해당 이동 일정이 있으면 중복하지 않는다. 지난 날짜에 출국 항목을 소급 추가하지 않는다.
- 준비 일정은 kind=MOVE, 시각 미정, 실제 flight_id 없음으로 생성한다. 공항/항공편/요금/항공 소요시간을 만들지 않는다. 방문 도시와 시간대를 사용하며 일반 itinerary PATCH로 수정할 수 있다. 실제 항공편 등록은 기존 flights API를 사용한다.
- 일정 응답에 읽기 전용 journey_boundary: OUTBOUND/INBOUND/null을 추가했다. 기존 private_note의 준비 일정 안내에서 판별하며 모델/마이그레이션은 추가하지 않았다. 프론트는 시각 미정이어도 앞뒤에 표시하고 준비 항목을 장소 검색·관광지 간 교통 구간에 쓰지 않는다.
- 첫날 순서 충돌을 막기 위해 기존 첫날 항목의 표시 순서만 한 칸 뒤로 옮긴다. 시간·고정 상태·ID는 유지한다. 후속 초안이 입국 뒤에 장소를 추가하면 자동 입국 준비 항목을 마지막으로 옮긴다. 추가/표시 순서 변경은 승인 전후 snapshot에 포함하며 버전 증가·롤백·재승인 멱등성을 유지한다. 직접 일정 정리(arrange)는 자동 추가를 실행하지 않는다.


## 2026-12-23 · 항공편 기준 현지 체류 시간 검증

- 시각이 등록된 활성 항공편으로 국가별 체류 시간 구간을 UTC 기준으로 계산한다. 상담 초안 배치는 해당 국가 도착 이후~출발 이전으로 제한하며 해당 국가의 시각 있는 항공편 정보가 없으면 기존 동작을 유지한다.
- 관광/활동 후보의 검증 코드에 OUTSIDE_FLIGHT_STAY(체류 구간 밖)와 FLIGHT_TIME_REQUIRED(항공편이 있는 부분 체류일의 관광 시각 미정)를 추가했다. 후보 검증·사용자 승인 수정과 일정 검증 보고서에 적용한다. 신규 공개 입력 필드나 마이그레이션은 없다.
- 귀국일 관광을 항공편 종료 뒤로 밀지 않고 귀국 출발 전 시간에 넣는다. 비행일 후보의 최종 표시 순서를 시간순으로 정규화하며 실제 항공편 ID·시각·고정 상태는 유지한다. 순서 변경은 기존 승인 전후 이력과 트랜잭션에 포함한다.
- 기존 당일 도착 후 계획 간격 30분은 유지한다. 공항 이동·수속 여유 시간의 별도 설정과 날짜를 넘긴 도착 간격 개선은 사용자 확인 이후의 다음 단계로 남긴다.


## 2026-12-23 · 공항 이동·수속 여유 시간

- 상담 conditions GET/PATCH 및 제안 constraints에 arrival_buffer_minutes(기본 120), departure_buffer_minutes(기본 180)를 추가했다. 각각 0~720분 정수이며 JSON 저장으로 모델 마이그레이션은 없다. 상담 모델이 사용자의 화면 설정을 덮어쓰지 않게 유지한다.
- 생성·후보 검증·승인은 UTC 현지 도착+도착 여유 이후, 현지 출발-출발 여유 이전을 관광 가능 시간으로 사용한다. 날짜 변경·밤을 넘긴 도착도 같은 기준이다. 체류 시간 안이지만 공항 여유를 침범하면 INSUFFICIENT_AIRPORT_BUFFER로 안내한다.
- 승인 시 제안에 저장한 값을 사용하고, 저장 일정 검증/직접 일정 정리는 가장 최근 승인된 계획의 값을 사용한다. 아직 반영하지 않은 상담 설정 변경은 기존 승인 일정에 소급 적용하지 않는다. 기능 추가 이전에 승인한 제안에 필드가 없으면 여유값 0으로 과거 검증 기준을 보존한다. 새 초안의 기본값은 120/180이다.
- UI의 여행 속도·이동·방문 시간 아래에서 공항 이동·수속 여유 시간을 조정한다. 값은 실제 수속·도로 조회 결과가 아닌 편집 가능한 계획값이며 초안 재생성·반영 후 저장 일정에 적용된다. 외부 API 호출은 추가하지 않았다.

## 해외 장소 소개글·사진 (2026-12-23)

- 관광지 응답에 `description_attribution`, `description_license`, `description_license_url`을 추가했다. 위키백과 소개글은 세 값이 모두 있고, TourAPI 소개글은 attribution만 있다. 소개글이 없으면 null이다.
- 상담 장소 미리보기 응답에도 위 세 필드와 `description_source_url`을 추가했다.
- `image_license_code`는 기존 Type1·Type3 외에 CC0, Public domain, CC BY x.x, CC BY-SA x.x를 가질 수 있다. Commons 사진의 `image_source_url`은 파일 설명 페이지라 `image_url`과 다르다.
- `DestinationContent.provider`에 WIKIMEDIA(source_external_id는 QID)를 허용한다. 컬럼 변경과 마이그레이션은 없다.
- WIKIMEDIA 콘텐츠는 저장·표시만 허용하며 AI 전송과 계산에는 쓰지 않는다. 설계 당시 정책(Commons 사진·Wikipedia 글 기본 미저장)과 다르며, 파일별 라이선스를 확인하는 조건으로 예외를 둔다.
