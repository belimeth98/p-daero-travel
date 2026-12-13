from decimal import Decimal, DecimalException, ROUND_HALF_UP

from common.dto import CostDTO, FuelEstimateDTO, TransportOptionDTO
from common.enums import AmountStatus, CostBasis, CostType, PriceKind


def estimate_car_cost(option, query, price, *, can_calculate_distance, can_calculate_toll):
    toll = next((part for part in option.costs if part.cost_type == CostType.TOLL), None)
    distance = option.distance_m if can_calculate_distance else None
    amount = None
    usable_price = price if price and price.fuel_type == query.fuel_type else None
    if distance is not None and usable_price:
        try:
            amount = (Decimal(distance) / 1000 / query.efficiency_km_per_l * usable_price.unit_price).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP,
            )
        except DecimalException:
            amount = None
    fuel_cost = CostDTO(
        amount=amount, currency_code=usable_price.currency_code if usable_price else "KRW", cost_type=CostType.FUEL,
        cost_basis=CostBasis.GROUP, price_kind=PriceKind.ESTIMATE,
        amount_status=AmountStatus.ESTIMATED if amount is not None else AmountStatus.UNKNOWN,
        source=usable_price.provider if usable_price else None,
    )
    total = None
    if (can_calculate_toll and toll is not None and toll.amount is not None and amount is not None
            and toll.currency_code == fuel_cost.currency_code):
        total = toll.amount + amount
    total_cost = CostDTO(amount=total, currency_code="KRW" if total is None else toll.currency_code,
                         cost_type=CostType.TOTAL, cost_basis=CostBasis.GROUP, price_kind=PriceKind.ESTIMATE,
                         amount_status=AmountStatus.CALCULATED if total is not None else AmountStatus.UNKNOWN,
                         source="PDAERO")
    estimate = FuelEstimateDTO(distance_m=distance, efficiency_km_per_l=query.efficiency_km_per_l,
                               fuel_type=query.fuel_type, fuel_price=usable_price, estimated_fuel_cost=fuel_cost)
    return TransportOptionDTO.model_validate({
        **option.model_dump(), "costs": [*option.costs, fuel_cost], "fuel_estimate": estimate, "total_cost": total_cost,
    })
