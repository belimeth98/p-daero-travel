"""Validate DTO JSON round-trips using observations from this run."""

from api_test_support import cli
from domestic_dto import CostDTO, FuelPriceDTO, TransportOptionDTO, amount, cost, scheduled_option, tago_location
from extended_check import Outcome, check


def baseline_options(rows):
    profiles = (
        ("TAGO 열차", "RAIL", None, "서울 ID", "대전 ID", "nodename", "nodeid"),
        ("TAGO 고속버스", "BUS", "EXPRESS_BUS", "서울경부 ID", "대전복합 ID", "terminalNm", "terminalId"),
    )
    successful = {(row["API"], row["테스트"]): row["확인"] for row in rows
                  if row.get("상태") == "통과" and "확인" in row}
    options = []
    for provider, mode, service_type, dep_check, arr_check, name_field, id_field in profiles:
        departure = successful.get((provider, dep_check))
        arrival = successful.get((provider, arr_check))
        schedule = successful.get((provider, "시간표·운임"))
        if departure and arrival and schedule:
            options.append(scheduled_option(
                tago_location(departure[name_field], departure[id_field]), tago_location(arrival[name_field], arrival[id_field]),
                {"depPlandTime": schedule["출발"], "arrPlandTime": schedule["도착"]}, mode, fetched_at=None,
                grade=schedule.get("등급"), fare=cost(amount(schedule.get("운임(원)")), "FARE", "PER_PERSON", "TAGO"),
                service_type=service_type,
            ))
    return options


def dto(run, _key):
    def round_trip():
        classes = {"intercity": TransportOptionDTO, "flight": TransportOptionDTO, "car": CostDTO, "oil": FuelPriceDTO}
        if run.baseline:
            run.samples["baseline_tago"] = baseline_options(run.baseline)
            classes["baseline_tago"] = TransportOptionDTO
        result = {}
        missing = []
        for name, model in classes.items():
            items = run.samples.get(name)
            if not items:
                missing.append(name)
                continue
            if not isinstance(items, (list, tuple)):
                items = [items]
            verified = []
            for item in items:
                wire = item.model_dump_json()
                if model.model_validate_json(wire) != item:
                    return Outcome("FAIL", error=f"DTO JSON 왕복 실패: {name}")
                verified.append(item.model_dump(mode="json"))
            result[name] = verified
        status = "PASS" if not missing else ("PARTIAL" if result else "NOT_RUN")
        return Outcome(status, result, tuple(missing),
                       "시외버스는 실제 응답이 나온 대조 노선 사용. 기존 열차·고속버스의 저장 응답도 재사용. 노선 ID와 편명을 개별 외부 운행편 ID로 사용하지 않음.")

    check(run, "EXT-10", "공통 DTO", "공급사 응답 변환 및 JSON 왕복",
          {"models": ["TransportOptionDTO", "CostDTO", "FuelPriceDTO"]}, round_trip, evidence="local_with_api_data")


SERVICE = ("공통 DTO", None, dto)
