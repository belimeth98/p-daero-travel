# API 검증 기록

기존 실호출 원본 JSON은 별도로 보관되지 않았다. 공급원 응답은 Notion 기록을 참고하고, DTO v1.2의 코드·JSON Schema·합성 테스트는 저장소에 제공된 ZIP을 사용한다.

## Notion에 남은 과거 검증

| 범위 | 문서에서 확인한 기록 | 현재 프로젝트 Adapter 검증 |
| --- | --- | --- |
| 국내 기본 | 12월 10일 국내 API 8종, 세부 17건 성공 보고. GMS 제외. TourAPI, Kakao Local·Mobility·Maps SDK, TAGO 열차·고속버스, TMAP, ODsay. | 미검증 |
| 국내 추가 | TAGO 국내항공·시외버스 대조 노선, 오피넷·연료비 및 일부 DTO JSON 왕복 기록. 운영 권한과 미확인 노선·필드는 개별 확인 필요. | 미검증 |
| 해외 | Google Places·Routes, Frankfurter 및 지도 대표 사례 기록. Route Matrix는 합성 검증으로 기록되어 있다. 사진·리뷰는 Demo 키 미지원, 일본 대중교통 자동조회는 초기 제외. | 미검증 |
| AI | 교육용 GMS 키 발급 이후 검증 예정. | 미검증 |

[국내 API 테스트 결과](https://app.notion.com/p/432d8af2d4a2805aab99c665dda06c73) · [해외 API 테스트 결과](https://app.notion.com/p/42ed8af2d4a280deb5fcc8997636a302) · [API 테스트 및 DTO 계약](https://app.notion.com/p/42bd8af2d4a28020856edd5ed4063e7a)

## 초기 세팅

`test/`의 기존 공급원 호출 스크립트는 참조용으로 열람했다. 새로운 실호출은 없었다. 로컬에서 실행한 합성·런타임 검증은 [진행 기록](progress.md)에 남긴다.

### 기존 국내 스모크 코드와 DTO v1.2 비교

- 기존 `test/domestic_dto.py`의 `LocationDTO.external_ref`는 중첩 객체다. v1.2는 `location_type`이 필수이며 `provider`와 `external_id`를 개별 필드로 사용한다.
- 기존 교통편의 `service_type`과 `PROVIDER_RESPONSE`·`HISTORICAL_RESPONSE`는 v1.2의 `transport_service_type`과 `VerificationStatus`에 맞춰 의미를 확인해야 한다. 일정의 `route_ref`와 `service_ref`는 실제 제공되는 식별자에 따라 각각 채운다.
- 기존 오피넷 스모크의 `product_code`, `price_per_liter`, `trade_date`는 v1.2의 `fuel_type`, `unit_price`, `price_date`와 매핑한다. 위 비교는 코드 기준이며 실제 응답으로 매핑을 실행하지 않았다.


## Adapter 작업에서 기록할 항목

- 실제 구현하는 엔드포인트만 호출한다. 공급원·기능, 실행일, 환경, 테스트 유형(실호출·합성), 결과를 기록한다.
- 필수·선택 필드, 타입, 단위, 시각과 타임존, null·빈 목록·실패 여부를 DTO와 대조한다. 실행하지 않은 사례는 미검증으로 기록한다.
- 영구 보존 기록에는 상태, 필드 경로·타입, 매핑 차이, 합성 테스트 근거를 남긴다. 공급원 원본·키·권한이 미확인되거나 제한된 값은 남기지 않는다.
- 기존 `test/` 스크립트는 파일에 결과를 기록하는 동작이 있으므로, 제한 데이터가 있는 Adapter 검증에는 결과 파일을 만들지 않는 방식으로 진행한다.

[API 데이터 이용 및 저장 정책](https://app.notion.com/p/432d8af2d4a2801a8578cfbe2b274ca2)

## 2026-12-11 · B 관광지 수집 코드 및 화면 연결

TourAPI `KorService2/areaBasedList2` 수집/정규화 코드는 합성 입력으로 검증했다. 공식 안내 출처는 https://www.data.go.kr/data/15101578/openapi.do 이다. 콘텐츠 유형 12/14/28을 ATTRACTION/CULTURE/LEISURE로 매핑하며 공급원 ID·제목·주소·좌표·도시 연결의 허용 필드만 저장한다. 원본·이미지·개요는 제외한다.

현재 키 미설정으로 실제 엔드포인트 응답, 페이지 순회, 실제 500개 정제 결과는 미검증이다. 개발 DB의 최소 500개 검사는 0개로 실패했다. 합성 테스트 성공을 실호출 성공으로 해석하지 않는다.

합성 DB에서 실제 내부 API를 통한 로그인, 여행 취향 저장/재조회, 찜, 선호 유형·찜 기반 추천 및 로그아웃은 브라우저에서 검증했다. 여행/일정/지출은 합성 읽기 응답으로 화면 배치만 확인했고 실제 저장 API는 없다. 상세 내용은 [화면 검증 기록](frontend-design.md)을 참조한다.

## 2026-12-13 · W2-02 국내 교통 Adapter

로컬 Django 가상환경에서 구현한 Adapter로 대표 요청을 실행했다. 아래 기록은 필드와 DTO 확인 결과만 남긴다.

| 공급원 및 사용 기능 | 실호출 상태 | 응답 및 DTO 확인 |
| --- | --- | --- |
| Kakao Mobility 자동차 길찾기 | 통과 | `routes.summary`의 거리·시간을 정수, `fare.toll`을 Decimal로 정규화했다. |
| TMAP 보행자 경로 | 통과 | 첫 피처 요약의 거리·시간을 m·초 정수로 정규화했다. |
| ODsay 대중교통 경로 | 통과 | `info`의 거리·시간·요금 및 `subPath.trafficType`을 읽어 초 단위·Decimal 운임·교통수단으로 변환했다. |
| TAGO 열차 역·시간표 | 통과 | 역 식별자, 복수 페이지 시간표, 출·도착 시각과 운임 DTO를 확인했다. |
| TAGO 고속버스 터미널·시간표 | 부분 검증 | 터미널과 유효 시간표·운임 변환을 확인했다. 대표 응답의 시각 변환 불가 행은 제외하고 경고로 표시한다. 그 행의 올바른 시각은 미확인이다. |
| TAGO 시외버스 터미널·당일 시간표 | 통과 | 당일 출·도착 시각과 노선 참조, 운임 DTO를 확인했다. 노선 ID를 개별 운행편 ID로 사용하지 않는다. |
| TAGO 국내항공 공항·운항 | 통과 | 공항·편명·시간대 포함 시각, 일반석 참고 운임 DTO를 확인했다. 판매가와 예약 가능 여부는 미검증이다. |
| 오피넷 전국 평균 유가 및 자동차 비용 | 통과 | 보통휘발유 단가와 기준일을 Decimal과 날짜로 변환했고, Kakao Mobility 거리·통행료와 함께 자동차 전체 비용 DTO를 검증했다. 나머지 유종의 변환, 유가 공백, 수동 유가와 통화 불일치는 합성 데이터로 검증했다. |

HTTP 인증 실패·429·타임아웃·비정상 응답, ODsay 도보 전용/검색 안내, 자동차 통행료 0·누락은 합성 데이터로 검증했다. 실오류, 경로 전역 지원, 운영 한도는 미검증이다.
