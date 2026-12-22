from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from common.dto import TransportOptionDTO
from common.enums import CostBasis, CostType, ErrorCode, LocationType, Mode, VerificationStatus
from integrations.policies import DataUse, ProviderPolicy

from .domestic import DomesticTransport, TAGO_ROUTES


ROAD_PROVIDERS = {Mode.CAR: "KAKAO_MOBILITY", Mode.WALK: "TMAP", Mode.TRANSIT: "KAKAO_TRANSIT", Mode.TAXI: "KAKAO_TAXI"}
TIMETABLE_PROVIDERS = {
    LocationType.STATION: (Mode.RAIL, ("TAGO_TRAIN",)),
    LocationType.TERMINAL: (Mode.BUS, ("TAGO_EXPRESS_BUS", "TAGO_INTERCITY_BUS")),
    LocationType.AIRPORT: (Mode.FLIGHT, ("TAGO_DOMESTIC_FLIGHT",)),
}
RANK_WEIGHTS = (Decimal("0.50"), Decimal("0.35"), Decimal("0.15"))


def eligible_providers(query, *, transit_provider="KAKAO_TRANSIT"):
    origin, destination = query.origin, query.destination
    if any(place.country_code not in {None, "KR"} for place in (origin, destination)):
        return []
    allowed = set(query.allowed_modes) or set(Mode)
    providers = []
    if origin.coordinate is not None and destination.coordinate is not None:
        providers.extend(transit_provider if mode == Mode.TRANSIT else provider
                         for mode, provider in ROAD_PROVIDERS.items() if mode in allowed)
    if origin.provider == destination.provider and origin.provider in TAGO_ROUTES:
        service = TAGO_ROUTES[origin.provider]
        if origin.external_id and destination.external_id and origin.location_type == destination.location_type == service.location_type and service.mode in allowed:
            providers.append(origin.provider)
    if origin.provider == destination.provider == "TAGO" and origin.external_id and destination.external_id:
        if origin.location_type == destination.location_type and origin.location_type in TIMETABLE_PROVIDERS:
            mode, scheduled = TIMETABLE_PROVIDERS[origin.location_type]
            if mode in allowed:
                providers.extend(scheduled)
    return providers


@dataclass
class Candidate:
    provider_key: str
    option: TransportOptionDTO
    policy: ProviderPolicy
    reasons: list[str] = field(default_factory=list)
    selection_allowed: bool = True
    score: Decimal | None = None


def visible_option(candidate, option_id=None):
    option = candidate.option
    display_fields = (
        "distance_m", "duration_sec", "transfer_count", "includes_waiting", "time_type", "schedule",
        "costs", "total_cost", "fuel_estimate", "verification_status", "expires_at",
    )
    data = option.model_dump(mode="json", include=set(display_fields))
    projection = {name: data[name] for name in display_fields if candidate.policy.allows(name, DataUse.DISPLAY)}
    if projection.get("schedule"):
        schedule = projection["schedule"]
        for endpoint in ("departure_location", "arrival_location"):
            schedule[endpoint] = {"name": schedule[endpoint]["name"]}
    return {
        **projection, "option_id": option_id or option.option_id, "provider": option.provider,
        "mode": option.mode, "requested_mode": option.requested_mode,
        "transport_service_type": option.transport_service_type, "fetched_at": option.fetched_at.isoformat(),
        "origin": {"name": option.origin.name}, "destination": {"name": option.destination.name},
        "costs": projection.get("costs", []), "score": str(candidate.score) if candidate.score is not None else None,
        "selection_allowed": candidate.selection_allowed, "reasons": candidate.reasons,
    }


def route_cost(option):
    if option.total_cost is not None:
        return option.total_cost
    if len(option.costs) == 1 and option.costs[0].cost_type in {CostType.FARE, CostType.TOTAL}:
        return option.costs[0]
    return None


def same_currency_group_cost(cost, currency, party_size):
    if cost is None or cost.amount is None or cost.currency_code != currency:
        return None
    if cost.cost_basis == CostBasis.GROUP and cost.party_size not in {None, party_size}:
        return None
    return group_amount(cost.amount, cost.cost_basis, party_size)


def group_amount(amount, cost_basis, party_size):
    if amount is None:
        return None
    if cost_basis == CostBasis.PER_PERSON:
        return amount * party_size
    if cost_basis == CostBasis.GROUP:
        return amount
    return None


def evaluate(candidate, query):
    option, policy = candidate.option, candidate.policy
    duration = option.duration_sec if policy.allows("duration_sec", DataUse.CALCULATE) else None
    transfers = option.transfer_count if policy.allows("transfer_count", DataUse.CALCULATE) else None
    cost_field = "total_cost" if option.total_cost is not None else "costs"
    cost = None
    if policy.allows(cost_field, DataUse.CALCULATE):
        cost = same_currency_group_cost(route_cost(option), query.base_currency_code, query.party_size)

    if option.verification_status == VerificationStatus.UNSUPPORTED:
        return None
    if query.allowed_modes and option.mode not in query.allowed_modes:
        if option.verification_status != VerificationStatus.WALK_ONLY:
            return None
        candidate.reasons.append("WALK_ONLY")
        candidate.selection_allowed = False
    if query.budget_is_hard_limit:
        if cost is not None and cost > query.budget:
            candidate.reasons.append("BUDGET_EXCEEDED")
            return None
        if cost is None:
            candidate.reasons.append("BUDGET_UNVERIFIED")
            candidate.selection_allowed = False
    if query.arrival_deadline is not None:
        arrival = None
        if option.schedule is not None and policy.allows("schedule.arrival_at", DataUse.CALCULATE):
            arrival = option.schedule.arrival_at
        elif option.schedule is None and duration is not None and query.departure_at is not None:
            try:
                arrival = query.departure_at + timedelta(seconds=duration)
            except OverflowError:
                pass
        if arrival is not None and arrival > query.arrival_deadline:
            return None
        if arrival is None:
            candidate.reasons.append("ARRIVAL_UNVERIFIED")
            candidate.selection_allowed = False
    if option.verification_status == VerificationStatus.UNVERIFIED:
        candidate.reasons.append("ROUTE_UNVERIFIED")
        candidate.selection_allowed = False
    if option.expires_at is not None and option.expires_at <= datetime.now(UTC):
        candidate.reasons.append("OPTION_EXPIRED")
        candidate.selection_allowed = False
    metrics = duration, cost, transfers
    if (not candidate.selection_allowed or option.verification_status == VerificationStatus.WALK_ONLY
            or None in metrics or option.includes_waiting is None):
        candidate.reasons.append("COMPARISON_UNAVAILABLE")
        return ()
    return metrics


def rank(groups):
    if not groups:
        return []
    # Scores share a normalization range only when waiting time has the same meaning.
    selected = max(groups, key=lambda key: (len(groups[key]), key))
    rows = groups[selected]
    for key, other_rows in groups.items():
        if key != selected:
            for candidate, _ in other_rows:
                candidate.reasons.append("WAITING_BASIS_DIFFERS")
    limits = [(min(column), max(column)) for column in zip(*(metrics for _, metrics in rows))]
    for candidate, metrics in rows:
        score = sum(weight * (Decimal(value) - low) / (high - low)
                    for value, weight, (low, high) in zip(metrics, RANK_WEIGHTS, limits) if high != low)
        candidate.score = Decimal(score)
    return sorted((candidate for candidate, _ in rows), key=lambda row: (
        row.score, row.option.duration_sec, row.provider_key, row.option.option_id,
    ))


@dataclass
class SearchResult:
    candidates: list[Candidate]
    ranked: list[Candidate]
    warnings: list[str]
    provider_errors: list[dict]
    all_failed: bool
    excluded: list[dict] = field(default_factory=list)

    def response(self, ids=None):
        ids = ids or {}
        projected = {id(row): visible_option(row, ids.get(id(row))) for row in self.candidates}
        alternatives = []
        if self.ranked:
            first = self.ranked[0]
            seen = {alternative_key(first.option)}
            for row in self.ranked[1:]:
                key = alternative_key(row.option)
                if key not in seen:
                    seen.add(key)
                    alternatives.append(projected[id(row)])
                if len(alternatives) == 2:
                    break
        return {
            "recommended": projected[id(self.ranked[0])] if self.ranked else None,
            "alternatives": alternatives,
            "options": [projected[id(row)] for row in self.candidates],
            "unranked": [projected[id(row)] for row in self.candidates if row.score is None],
            "warnings": self.warnings,
            "provider_errors": self.provider_errors,
            "excluded": self.excluded,
        }


def alternative_key(option):
    cost = route_cost(option)
    return (option.mode, option.transport_service_type, option.duration_sec, option.transfer_count,
            cost.amount if cost else None, cost.currency_code if cost else None, cost.cost_basis if cost else None,
            option.schedule.departure_at if option.schedule else None)


def search_routes(query, *, transport=None, provider_key=None):
    transport = transport if transport is not None else DomesticTransport()
    transit_provider = getattr(transport, "transit_provider", "KAKAO_TRANSIT")
    providers = eligible_providers(query, transit_provider=transit_provider)
    if provider_key is not None:
        providers = [key for key in providers if key == provider_key]
    warnings = [] if providers else ["UNSUPPORTED_MODE"]
    errors, candidates, excluded = [], [], []
    groups, seen = {}, set()
    non_failure = False

    def fetch(key):
        return transport.search(key, query)

    if len(providers) > 1:
        with ThreadPoolExecutor(max_workers=min(3, len(providers))) as pool:
            responses = list(pool.map(fetch, providers))
    else:
        responses = [fetch(key) for key in providers]
    for key, response in zip(providers, responses):
        warnings.extend(response.warnings)
        if not response.ok:
            code = response.error.code
            errors.append({"provider": key, "code": code, "retryable": response.error.retryable})
            warnings.append(code.value)
            non_failure |= code == ErrorCode.UNSUPPORTED_MODE
            continue
        non_failure = True
        _, policy = transport.routes.resolve(key)
        for option in response.data:
            identity = (key, option.option_id)
            if identity in seen:
                continue
            seen.add(identity)
            candidate = Candidate(key, option, policy)
            metrics = evaluate(candidate, query)
            if metrics is None:
                if "BUDGET_EXCEEDED" in candidate.reasons:
                    excluded.append({"mode": str(option.mode), "reason": "BUDGET_EXCEEDED"})
                continue
            candidates.append(candidate)
            if metrics:
                groups.setdefault(option.includes_waiting, []).append((candidate, metrics))
    ranked = rank(groups)
    unranked = [row for row in candidates if row.score is None]
    if excluded:
        warnings.append("BUDGET_LIMIT_EXCLUDED")
    if not candidates and non_failure:
        warnings.append("NO_COMPATIBLE_ROUTES")
    return SearchResult(ranked + unranked, ranked, list(dict.fromkeys(warnings)), errors,
                        bool(errors) and not non_failure, excluded=excluded)
