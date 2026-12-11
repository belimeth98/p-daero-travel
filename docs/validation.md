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
