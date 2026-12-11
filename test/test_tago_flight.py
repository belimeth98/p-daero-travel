"""Live TAGO airport, airline and domestic flight checks."""

from datetime import datetime, timedelta

from api_test_support import DATA, KST, cli, fail
from domestic_dto import amount, cost, scheduled_option, tago_location
from extended_check import Outcome, check


API = "TAGO 국내항공"
BASE = f"{DATA}/1613000/DmstcFlightNvgInfo"
DEPARTURES = "GetFlightOpratInfoList"


def normalized_name(name):
    return "".join(name.split())


def flight(run, key):
    today = datetime.now(KST).date()
    airports = {}
    carriers = {}

    def public(operation, **params):
        if not key:
            fail("키 미제공", "DATA_GO_KR_KEY")
        return run.public(BASE, operation, key, **params)

    def airport_list():
        rows = public("GetArprtList")
        for city in ("김포", "제주"):
            row = next((row for row in rows if row["airportNm"].startswith(city)), None)
            if row is None:
                return Outcome("FAIL", missing=(city,), error="공항 목록에서 테스트 노선을 찾지 못했어요.")
            airports[city] = tago_location(row["airportNm"], row["airportId"])
        return Outcome(data={"airport_count": len(rows), "selected": {key: value.model_dump(mode="json") for key, value in airports.items()}})

    check(run, "EXT-04", API, "김포·제주 공항 ID 조회", {"method": "GET", "operation": "GetArprtList"}, airport_list)

    def airline_list():
        rows = public("GetAirmanList")
        carriers.update((normalized_name(row["airlineNm"]), row["airlineId"]) for row in rows)
        if not carriers or len(carriers) != len(rows) or any(not code for code in carriers.values()):
            return Outcome("FAIL", error="항공사명과 ID 매핑 검증 실패")
        return Outcome(data={"airline_count": len(rows), "airlines": rows})

    check(run, "EXT-05", API, "항공사 목록 조회", {"method": "GET", "operation": "GetAirmanList"}, airline_list)

    def schedules():
        if len(airports) != 2:
            return Outcome("NOT_RUN", note="김포·제주 공항 ID 필요")
        origin, dest = airports["김포"], airports["제주"]
        params = {"depAirportId": origin.external_ref.external_id,
                  "arrAirportId": dest.external_ref.external_id, "numOfRows": 10}
        dates = []
        missing = set()
        filter_check = None
        for offset in (0, 1, 7):
            day = today + timedelta(days=offset)
            travel_date = day.strftime("%Y%m%d")
            rows = public(DEPARTURES, **params, depPlandTime=travel_date)
            date_summary = {"date": day.isoformat(), "count": run.total_count if run.total_count is not None else len(rows), "sample": None}
            if any(not str(row["depPlandTime"]).startswith(travel_date) for row in rows):
                return Outcome("FAIL", {"requested_date": day.isoformat()}, error="요청 출발일과 반환 시각 불일치")
            if rows:
                row = rows[0]
                carrier = row["airlineNm"]
                carrier_id = carriers.get(normalized_name(carrier))
                economy = amount(row.get("economyCharge"))
                prestige = amount(row.get("prestigeCharge"))
                option = scheduled_option(origin, dest, row, "FLIGHT", fetched_at=datetime.now(KST),
                                          fare=cost(economy, "FARE", "PER_PERSON", "TAGO"),
                                          operator=carrier, number=row["vihicleId"])
                run.samples.setdefault("flight", option)
                date_summary["sample"] = {"service_number": option.schedule.service_number, "airline": carrier,
                                          "airline_id_by_name": carrier_id, "departure_at": option.schedule.departure_at.isoformat(),
                                          "arrival_at": option.schedule.arrival_at.isoformat(), "duration_sec": option.duration_sec,
                                          "economy_charge_krw": str(economy) if economy is not None else None,
                                          "prestige_charge_krw": str(prestige) if prestige is not None else None,
                                          "response_fields": sorted(row)}
                if economy is None:
                    missing.add("economyCharge")
                if prestige is None:
                    missing.add("prestigeCharge")
                if carrier_id and filter_check is None:
                    filtered = public(DEPARTURES, **params, depPlandTime=travel_date, airlineId=carrier_id)
                    filter_check = {"airline_id": carrier_id, "matches": bool(filtered) and all(
                        normalized_name(item["airlineNm"]) == normalized_name(carrier) for item in filtered)}
            dates.append(date_summary)
        if not filter_check or not filter_check["matches"]:
            missing.add("airline_id_mapping")
        missing.update({"bookability", "fare_conditions"})
        data = {"origin": origin.model_dump(mode="json"), "destination": dest.model_dump(mode="json"),
                "dates": dates, "airline_filter": filter_check}
        return Outcome("PARTIAL" if any(item["count"] for item in dates) else "FAIL", data, tuple(sorted(missing)),
                       "일반석·비즈니스석 운임 필드를 관측. 0은 원본값이며 무료로 해석할 근거 없음. 예약·판매가 산정에 사용하기 전 별도 확인 필요.")

    check(run, "EXT-06", API, "김포 → 제주 당일·미래 운항 및 운임",
          {"method": "GET", "operation": DEPARTURES, "offset_days": [0, 1, 7], "route": "김포 → 제주"}, schedules)


SERVICE = (API, "DATA_GO_KR_KEY", flight)

if __name__ == "__main__":
    raise SystemExit(cli({"flight": SERVICE}, allow_missing=("flight",)))
