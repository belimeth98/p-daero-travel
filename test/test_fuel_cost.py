"""Fuel estimates and local cost/transport error checks."""

from decimal import Decimal
from urllib.error import URLError
from unittest.mock import patch

from api_test_support import Run, TestIssue
from domestic_dto import FuelPriceDTO, car_costs
from extended_check import Outcome, check


def fuel_cost(run, prices):
    api = "자동차 예상 비용"
    price = prices.get("B027")
    prior = next((row for row in run.baseline + run.results
                  if row.get("API") == "Kakao Mobility" and row.get("상태") == "통과"
                  and row.get("테스트") == "대전역 → 국립중앙과학관" and "확인" in row), None)
    origin = prior["확인"] if prior else {}

    def calculate():
        if "거리(m)" not in origin:
            return Outcome("NOT_RUN", note="기존 실호출 결과를 --baseline-report로 지정하거나 mobility를 함께 실행")
        if price is None:
            return Outcome("NOT_RUN", note="오피넷 보통휘발유 실제 조회 결과 필요")
        parts, total = car_costs(origin["거리(m)"], origin.get("통행료(원)"), Decimal("12"), price)
        run.samples["car"] = (*parts, total)
        return Outcome("PARTIAL" if total.amount is None else "PASS", {
            "distance_m": origin["거리(m)"], "efficiency_km_per_liter": "12",
            "fuel_price": price.model_dump(mode="json"), "costs": [part.model_dump(mode="json") for part in parts],
            "total_cost": total.model_dump(mode="json"),
        }, note="12km/L 및 보통휘발유는 테스트 가정. 원 단위 소수 둘째 자리에서 표시하며 실제 지출은 생성하지 않음.")

    check(run, "EXT-08", api, "기존 자동차 경로와 실유가로 연료비 계산",
          {"route": "대전역 → 국립중앙과학관", "distance_source": "기존 Kakao Mobility 실호출", "product_code": "B027"},
          calculate, evidence="local_with_api_data")

    def boundaries():
        data = {"product_code": "B027", "product_name": "테스트 휘발유", "price_per_liter": "1800",
                "trade_date": "2026-12-10", "fetched_at": "2026-12-10T00:00:00+09:00"}
        sample = FuelPriceDTO.model_validate(data)
        cases = {
            "missing_toll": (1000, None, 12, sample, None, Decimal("150.00"), None),
            "missing_price": (1000, 0, 12, None, Decimal(0), None, None),
            "missing_efficiency": (1000, 10, None, sample, Decimal(10), None, None),
            "zero_toll": (1000, 0, 12, sample, Decimal(0), Decimal("150.00"), Decimal("150.00")),
            "zero_distance": (0, 0, 12, sample, Decimal(0), Decimal("0.00"), Decimal("0.00")),
        }
        verified = []
        for name, values in cases.items():
            distance, toll, efficiency, price, expected_toll, expected_fuel, expected_total = values
            parts, total = car_costs(distance, toll, efficiency, price)
            if (parts[0].amount, parts[1].amount, total.amount) != (expected_toll, expected_fuel, expected_total):
                return Outcome("FAIL", error=name)
            verified.append(name)
        invalid = {"zero_efficiency": lambda: car_costs(1000, 0, 0, sample),
                   "negative_efficiency": lambda: car_costs(1000, 0, -1, sample),
                   "invalid_product_code": lambda: FuelPriceDTO.model_validate({**data, "product_code": "BAD"})}
        for name, action in invalid.items():
            try:
                action()
            except ValueError:
                verified.append(name)
            else:
                return Outcome("FAIL", error=name)
        return Outcome(data={"verified_cases": verified})

    check(run, "EXT-09", api, "비용 누락 및 경계값",
          {"source": "synthetic local cases"}, boundaries, evidence="local")

    def network_errors():
        synthetic = Run(True, run.report)
        with patch("api_test_support.OPENER.open", side_effect=URLError(TimeoutError())):
            try:
                synthetic.request("https://example.invalid")
            except TestIssue as exc:
                if exc.status != "타임아웃":
                    return Outcome("FAIL", error="타임아웃 분류 오류")
            else:
                return Outcome("FAIL", error="타임아웃 누락")
        with patch.object(synthetic, "request", return_value={"response": {"header": {
            "resultCode": "22", "resultMsg": "LIMITED_NUMBER_OF_SERVICE_REQUESTS"}}}):
            synthetic.http = 200
            try:
                synthetic.public("https://example.invalid", "fixture", "fixture")
            except TestIssue as exc:
                if (exc.status, exc.code) != ("호출 한도", "22"):
                    return Outcome("FAIL", error="공급원 업무 오류 분류 오류")
            else:
                return Outcome("FAIL", error="공급원 업무 오류 누락")
        return Outcome("MOCK_ONLY", {"timeout": "타임아웃", "http_200_provider_code_22": "호출 한도"},
                       note="타임아웃과 서버 한도 오류는 모의 응답으로 검증")

    check(run, "EXT-09", "공통 전송 처리", "타임아웃 및 HTTP 200 업무 오류",
          {"source": "mock"}, network_errors, evidence="mock")
