# 국내외 실시간 장소 검색 연결

> 후속 변경: Google 결과는 [Place ID만 저장하는 일정 등록](external-place-itinerary-registration.md)을 지원한다. 카카오는 연결 저장 제한과 일반 일정 작성 대안을 제공한다. 아래의 전체 조회 전용 설명은 최초 검색 구현 기준이다.

- 작성일: 2026-12-21
- 담당: 팀원 A
- 브랜치: `feature/trip-guided-planning`
- 대상: 여행 상세 → 여행 전 → 장소 선택(2/4)의 검색

## 구현 결과

검색할 도시를 선택하고 장소명을 입력하면 해당 도시의 허용 카탈로그 DB를 먼저 검색한다. DB 결과가 있으면 기존 장소 선택 기능을 제공하며 외부 API를 호출하지 않는다. DB에 결과가 없을 때만 기존 어댑터를 사용한다.

| 선택 도시 | 기존 어댑터 | 실시간 호출 |
| --- | --- | --- |
| 국내 KR | `KakaoLocalAdapter` | Kakao Local 키워드 검색 |
| 해외 | `GooglePlacesAdapter` | Google Places API (New) Text Search |

조회 결과에 장소명·주소·공급원·조회 시각·지도 확인 링크를 표시한다. Google은 Google Maps 표기와 제공된 제3자 출처를 함께 표시한다. 이름이 같은 장소를 구분하도록 주소를 표시하며, 도시 이름을 검색어에 포함해 조회한다. 인근 도시 결과가 섞일 수 있다는 안내를 제공하고 실제 도시 일치를 보장한 것으로 표시하지 않는다. Google 어댑터는 기존 국가 불일치 결과 제외 검증을 유지한다.

도시 변경·안내 단계 변경 시 이전 결과와 검색어를 지운다. 빈 결과, 인증·설정 문제, 호출 한도, 응답 지연, 형식 오류를 구분한다. 조회 실패 시 검색어 변경·재검색·DB 장소 선택·안내 건너뛰기가 가능하다.

기존 장소 검색의 자동 LLM 지식 후보 생성은 실시간 어댑터 조회로 대체했다. 여행 방식 및 DB 장소 유형 추천은 기존 LLM 안내 기능을 유지한다. 이전에 저장한 `LLM_UNVERIFIED` 답변의 호환 처리는 유지하지만 외부 공급원 결과를 이 출처로 바꿔 저장하지 않는다.

## 데이터 정책과 기능 범위

프로젝트의 `docs/specifications/중요 API 데이터 이용 및 저장 정책 검토 …md`를 적용했다. 이 정책은 Kakao Local 장소 ID·상세의 영구 저장을 기본 차단하며, Google은 Place ID만 저장 예외로 허용하고 일반 상세는 기본 미저장으로 정한다. 양쪽의 제한 결과를 GMS에 전달하는 것도 차단한다.

따라서 이번 **실시간 결과는 조회·지도 확인 전용**이다. 외부 결과에 일정 선택 버튼을 제공하거나 장소명·주소·좌표를 `Destination`, `TripGuide.answers`, `AIProposal`, 일정·코스 등에 복제하지 않는다. DB 장소의 기존 필수 방문지 선택은 계속 가능하다. Google Place ID 저장 예외가 있어도 이번 검색에서는 식별자 저장 기능을 새로 만들지 않았다.

- 서버 응답은 private/no-store이며 DB·파일·로그·Redis 캐시를 만들지 않는다.
- 외부 결과는 현재 화면 상태에만 보관한다. localStorage·sessionStorage에 저장하지 않는다.
- `ProviderPolicy`의 DISPLAY 허용 목록으로 결과를 투영한다. Google의 이름·주소·공급원·지도 링크·출처 및 Kakao의 지도 링크 표시를 명시적으로 허용했다. 기존 PERSIST/CACHE/AI_EXPORT 차단은 유지했다.
- Google 조회 DTO에 선택적 `attributions` 배열을 추가해 공급원 출처를 누락하지 않는다. URI는 HTTPS·호스트·자격증명 없는 링크만 허용하고 부적합 링크는 제거하되 출처명은 남긴다. Vue 텍스트 렌더링을 사용하고 HTML을 실행하지 않는다.
- 좌표·전화번호·사진·리뷰·원본 JSON·공급원 오류 원문은 검색 응답에서 제외한다. 지도 링크는 서버가 고정된 Kakao/Google 도메인으로 만든다. 비Google 지도에 Google 결과를 표시하지 않는다.

외부 검색 장소를 그대로 자동 등록·장기 보관하려면 공급원별 저장 허용 근거와 출처별 모델·조회 방식이 추가로 필요하다. API 값을 사용자 직접 입력이나 LLM 생성으로 재분류해 저장하는 우회는 구현하지 않았다.

표시와 링크 구현은 [Kakao Local 공식 문서](https://developers.kakao.com/docs/ko/local/dev-guide), [Kakao 지도 링크](https://apis.map.kakao.com/web/guide/), [Google Places 정책·출처 표시](https://developers.google.com/maps/documentation/places/web-service/policies)를 확인했다. Google Maps 출처는 좁은 출처 줄에서 허용된 텍스트 스타일로 표시하며 제3자 출처도 유지한다. 공개 배포 시 서비스의 이용약관·개인정보처리방침 등 공급원별 운영 요건도 함께 확인해야 한다.

## API 계약

`POST /api/v1/trips/{tid}/guide/place-search/`

```json
{"expected_revision": 3, "query": "찾을 장소", "city_id": 1}
```

- 본인의 여행, 세션·CSRF, 여행 전 장소 선택 단계, 최신 안내 revision을 요구한다.
- `city_id`는 여행의 활성 방문 도시여야 한다. 생략하면 방문 순서상 첫 활성 도시를 사용한다. UI는 선택 도시를 항상 보낸다.
- 검색어는 2~120자, 도시 접두어를 합한 공급원 검색어는 최대200자다.
- DB 결과: `{source:"DB",results,search_city_id}`. DB 장소는 기존 필수 방문지 선택이 가능하다.
- 외부 결과: `{source:"KAKAO_LOCAL"|"GOOGLE_PLACES",results,fetched_at,search_city_id,search_city_name,attribution,notice}`. 최대10개며 각 항목은 표시 허용 이름·주소·공급원·map_url 및 Google 출처, `selectable:false`를 가진다. 결과를 실제 여행 도시로 확정한 `city_id`는 부여하지 않는다.
- 공급원 호출 도중 안내 revision 또는 여행 plan_version이 바뀌면 결과를 폐기하고409를 반환한다.
- 오류는 공통 `error.code/message/fields/retryable`, `request_id` 형식을 사용하고 source·빈 results를 추가한다. 공급원 오류 원문과 실제 키를 반환하지 않는다.

| 상황 | 상태 |
| --- | --- |
| 유효한 빈 응답 | 200, 빈 results |
| 여행 밖 도시·잘못된 검색어·미지원 국가 | 400 |
| 오래된 안내/여행 상태 | 409 |
| 공급원 한도 | 429 |
| 잘못된 공급원 응답·연결 오류 | 502 |
| API 키 누락·인증·서비스 권한 문제 | 503, 설정 이름만 안내 |
| 공급원 시간 초과 | 504 |

Google 국가 범위는 기존 어댑터의 US·JP·AU·IT·CH·SG·TW·VN을 유지한다. 범위 밖 국가도 DB 검색은 가능하며 DB 미일치 시 실시간 검색 미지원으로 안내한다. 국가 지원을 임의로 자동 확장하지 않는다.

## 키 설정

기존 `backend/.env`의 다음 서버 설정을 재사용한다. 실제 값은 문서에 포함하지 않는다.

```dotenv
KAKAO_REST_API_KEY=
GOOGLE_MAPS_SERVER_KEY=
```

- 국내: Kakao 앱의 REST API 키와 Local 키워드 검색 사용 권한이 필요하다. 이 검색과 지도 링크에는 Kakao JS 키를 추가할 필요가 없다.
- 해외: Google 키가 속한 프로젝트에서 Places API (New)와 결제를 활성화해야 한다. 서버 키에 필요한 API·애플리케이션 제한을 적용한다. [공식 설정 안내](https://developers.google.com/maps/documentation/places/web-service/get-api-key)
- 서버 키를 `VITE_*`에 넣지 않는다. 설정 변경 시 Django를 재시작한다.
- **현재 환경에서는 두 키가 이미 설정되어 있었고, 실제 키워드 검색과 Google Text Search가 모두 성공했다. 추가 키 설정은 현재 필요하지 않다.** 설정 유무·성공 여부·DTO 타입만 확인했으며 키와 응답 원문은 출력·저장하지 않았다.

## 변경 파일 및 검증

서버: `assistant/guide_places.py`, `guide.py`, `common/dto.py`, 기존 Kakao/Google 어댑터의 표시 정책·출처 처리, `.env.example`.

화면: `TripGuide.vue`, 새 `PlaceSearchResults.vue`, `api/tripGuide.js`. 기존 색상·글꼴·버튼과 반응형 구성을 유지했다.

테스트: 새 `tests/test_live_place_search.py`16건, 기존 guide 테스트의 LLM 검색 두 사례를 실시간 검색 테스트로 대체, 프론트 API 도시/출처 계약 갱신.

- Python3.11.9, 파일 SQLite 전체 Django 테스트 **352건**, 시스템 검사·미생성 마이그레이션 검사 통과.
- Node 테스트 **22건**, Vue 프로덕션 빌드 통과.
- 실제 Django·세션·CSRF 및 합성 공급원 응답으로 브라우저 **6개 흐름** 통과: 도시/DB 선택, Google 출처·조회 시각·지도 링크, 도시 전환·카카오 결과, 오류/빈 결과·답변 보존, 390px/320px 가로 넘침 없음, 외부 결과의 답변·초안·브라우저 저장소 미복제. JavaScript 예외 없음.
- 실제 카카오 keyword 엔드포인트와 Google Places New Text Search 엔드포인트를 공개 장소 검색어로 각1회 호출해 모두 성공·비어 있지 않은 결과·이름/주소/좌표 DTO 타입 호환을 확인했다. Google attributions 배열 타입도 확인했다. 콘텐츠·좌표값·응답 원문·키를 검증 파일이나 문서에 저장하지 않았다.
- 모델·DB 스키마 변경과 데이터 마이그레이션은 없다. 기존 여행·안내 데이터는 수정하지 않았다. 테스트는 격리 DB를 사용했다.
- 반영 직전 파일 해시로 동시 변경을 확인했다. 커밋·push·MR·병합은 수행하지 않았다.

미검증: 공급원 실제 타임아웃·한도 소진은 합성 응답으로만 검사했다. 실제 운영시간·예약 가능 여부·정확한 도시 경계·현재 계정의 개별 약관 예외를 보장하지 않는다. 실제 검색 성공은 저장 권한 확대의 근거로 사용하지 않았다.

추천 커밋: `feat(trips): DB 우선 국내외 실시간 장소 검색 연결 [FR-AI-002]`
