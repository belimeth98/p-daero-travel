"""Synthetic route lookup results for the schedule travel check."""
from datetime import UTC, datetime, timedelta
from unittest.mock import Mock

from common.dto import ApiResultDTO, CostDTO, ErrorDTO, ScheduleDTO, TransportOptionDTO
from integrations.policies import ProviderPolicy


NOW = datetime(2027, 1, 5, tzinfo=UTC)
CALCULABLE = ProviderPolicy(calculation_fields=frozenset({"duration_sec", "schedule.arrival_at"}))


def route_option(query, option_id, *, provider="KAKAO_MOBILITY", mode="CAR", seconds=100, fare=0, transfers=0,
                 waiting=False, has_schedule=False, currency="KRW", **overrides):
    departure = query.departure_at or NOW
    schedule = ScheduleDTO(departure_location=query.origin, arrival_location=query.destination,
                           departure_at=departure, arrival_at=departure + timedelta(seconds=seconds))
    return TransportOptionDTO(
        option_id=option_id, provider=provider, mode=mode, requested_mode=mode, origin=query.origin,
        destination=query.destination, duration_sec=seconds, transfer_count=transfers, includes_waiting=waiting,
        schedule=schedule if has_schedule else None, fetched_at=NOW, verification_status="VERIFIED",
        costs=[CostDTO(amount=fare, currency_code=currency, cost_type="FARE", cost_basis="PER_PERSON",
                       amount_status="PROVIDED" if fare is not None else "UNKNOWN")], **overrides,
    )


def successful(options, provider="KAKAO_MOBILITY"):
    return ApiResultDTO(ok=True, provider=provider, fetched_at=NOW, data=options)


def failed(code, provider="KAKAO_MOBILITY"):
    return ApiResultDTO(ok=False, provider=provider, fetched_at=NOW, error=ErrorDTO(code=code, message="fixture"))


def transport_stub(responses, policies=None):
    transport = Mock()
    transport.transit_provider = "ODSAY"
    transport.search.side_effect = lambda key, query: responses[key]
    transport.routes.resolve.side_effect = lambda key: (None, (policies or {}).get(key, CALCULABLE))
    return transport
