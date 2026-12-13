from datetime import datetime

from common.dto import FuelPriceDTO
from common.enums import ErrorCode, FuelType
from integrations.policies import ProviderPolicy

from .common import AdapterFailure, DomesticAdapter, nonnegative


PRODUCT_CODES = {
    FuelType.GASOLINE: "B027",
    FuelType.PREMIUM_GASOLINE: "B034",
    FuelType.DIESEL: "D047",
    FuelType.LPG: "K015",
}
OPINET_POLICY = ProviderPolicy(
    display_fields=frozenset({"fuel_type", "unit_price", "currency_code", "price_date", "fetched_at", "provider"}),
    calculation_fields=frozenset({"unit_price"}),
)


class OpinetFuelPriceAdapter(DomesticAdapter):
    provider = "OPINET"
    url = "https://www.opinet.co.kr/api/avgAllPrice.do"

    def fetch_data(self, fuel_type, now):
        if fuel_type not in PRODUCT_CODES:
            raise AdapterFailure(ErrorCode.INVALID_REQUEST)
        payload = self.client.request(self.url, params={"code": self.key, "out": "json"})
        rows = payload["RESULT"]["OIL"]
        if not isinstance(rows, list):
            raise AdapterFailure(ErrorCode.INVALID_RESPONSE)
        product = next((row for row in rows if row["PRODCD"] == PRODUCT_CODES[fuel_type]), None)
        if product is None:
            raise AdapterFailure(ErrorCode.AMBIGUOUS_EMPTY)
        price = nonnegative(product["PRICE"])
        if price is None or price == 0:
            raise AdapterFailure(ErrorCode.INVALID_RESPONSE)
        trade_date = product.get("TRADE_DT")
        date = datetime.strptime(str(trade_date), "%Y%m%d").date() if trade_date else None
        warnings = [] if date else ["OPINET_PRICE_DATE_UNAVAILABLE"]
        return FuelPriceDTO(provider=self.provider, fuel_type=fuel_type, unit_price=price,
                            currency_code="KRW", price_date=date, fetched_at=now), warnings
