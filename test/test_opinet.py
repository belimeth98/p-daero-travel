"""Live national average fuel price checks."""

from datetime import datetime

from api_test_support import KST, cli, fail
from domestic_dto import FuelPriceDTO
from extended_check import Outcome, check
from test_fuel_cost import fuel_cost


API = "오피넷"
ENDPOINT = "https://www.opinet.co.kr/api/avgAllPrice.do"
PRODUCT_CODES = ("B027", "B034", "D047", "K015")


def opinet(run, key):
    prices = {}

    def average():
        if not key:
            fail("키 미제공", "OPINET_API_KEY")
        payload = run.request(ENDPOINT, {"code": key, "out": "json"})
        rows = payload["RESULT"]["OIL"]
        if not rows:
            return Outcome("PARTIAL", {"prices": []}, PRODUCT_CODES,
                           "HTTP 200의 빈 배열만으로 인증 실패·집계 누락을 구분할 수 없음")
        when = datetime.now(KST)
        for row in rows:
            code = row["PRODCD"]
            if code in PRODUCT_CODES:
                prices[code] = FuelPriceDTO(product_code=code, product_name=row["PRODNM"], price_per_liter=row["PRICE"],
                                            trade_date=datetime.strptime(row["TRADE_DT"], "%Y%m%d").date(), fetched_at=when)
        missing = tuple(code for code in PRODUCT_CODES if code not in prices)
        run.samples["oil"] = list(prices.values())
        return Outcome("PARTIAL" if missing else "PASS", {
            "price_unit": "KRW/L", "prices": [price.model_dump(mode="json") for price in prices.values()],
            "documented_standard_requests_per_day": 300, "provider_response_code_present": False,
        }, missing, "일반 API 문서 한도 300회/일. 한도 소진은 실호출하지 않음. 공식 표의 certkey 대신 실제 JSON에서 code가 동작함.")

    check(run, "EXT-07", API, "전국 평균 유가 4종",
          {"method": "GET", "operation": "avgAllPrice.do", "out": "json", "products": PRODUCT_CODES}, average)

    def invalid_key():
        payload = run.request(ENDPOINT, {"code": "PDAERO-INVALID-KEY", "out": "json"})
        rows = payload["RESULT"]["OIL"]
        if rows:
            return Outcome("FAIL", error="잘못된 키로 유가가 반환됨")
        return Outcome("PARTIAL", {"prices": []}, ("authentication_error_code",),
                       "잘못된 키도 HTTP 200/빈 OIL 배열. 응답만으로 인증 실패와 빈 결과를 확정적으로 구분할 수 없음.")

    check(run, "EXT-09", API, "잘못된 인증키로 요청",
          {"method": "GET", "operation": "avgAllPrice.do", "credential_case": "invalid"}, invalid_key)
    fuel_cost(run, prices)


SERVICE = (API, "OPINET_API_KEY", opinet)

if __name__ == "__main__":
    raise SystemExit(cli({"opinet": SERVICE}, allow_missing=("opinet",)))
