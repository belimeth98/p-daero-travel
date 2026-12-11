"""Live TAGO intercity terminal and schedule checks."""

from datetime import datetime, timedelta

from api_test_support import DATA, KST, cli, fail
from domestic_dto import amount, cost, scheduled_option, tago_location
from extended_check import Outcome, check


API = "TAGO 시외버스"
BASE = f"{DATA}/1613000/SuburbsBusInfo"
LOOKUP = "GetSuberbsBusTrminlList"
TIMETABLE = "GetStrtpntAlocFndSuberbsBusInfo"
CONTROL_ORIGIN = {"terminalId": "NAI0671801", "terminalNm": "서울남부"}
CONTROL_DESTINATION = {"terminalId": "NAI3214401", "terminalNm": "태안"}


def intercity(run, key):
    today = datetime.now(KST).date()
    candidates = {}

    def public(operation, **params):
        if not key:
            fail("키 미제공", "DATA_GO_KR_KEY")
        return run.public(BASE, operation, key, **params)

    def lookup():
        result = {}
        for name, city in (("대전", "대전광역시"), ("공주", "충청남도")):
            rows = public(LOOKUP, terminalNm=name, numOfRows=100)
            result[name] = [{"terminal_id": row["terminalId"], "name": row["terminalNm"],
                             "city": row["cityName"]} for row in rows]
            candidates[name] = [row for row in rows if row["cityName"] == city]
        empty = public(LOOKUP, terminalNm="PDAERO-NONEXISTENT-TERMINAL")
        if empty or not all(candidates.values()):
            return Outcome("FAIL", {**result, "empty_search": empty}, error="검색 후보 또는 빈 배열 검증 실패")
        return Outcome(data={**result, "empty_search": empty}, note="도시명으로 동명·유사 명칭 후보를 구분")

    lookup_result = check(run, "EXT-01", API, "대전·공주 터미널 및 빈 검색",
                          {"method": "GET", "operation": LOOKUP, "terminal_names": ["대전", "공주", "PDAERO-NONEXISTENT-TERMINAL"]}, lookup)

    def timetable(origin, destination, day):
        date_parameter = day.strftime("%Y%m%d")
        rows = public(TIMETABLE, depTerminalId=origin["terminalId"], arrTerminalId=destination["terminalId"],
                      depPlandTime=date_parameter, numOfRows=20)
        if any(not str(row["depPlandTime"]).startswith(date_parameter) for row in rows):
            fail("API 오류", "요청한 출발일과 응답 출발일이 일치하지 않아요.")
        return rows, run.total_count

    selected = {}

    def summarize(origin, dest, row):
        fare = cost(amount(row.get("charge")), "FARE", "PER_PERSON", "TAGO")
        option = scheduled_option(tago_location(origin["terminalNm"], origin["terminalId"]),
                                  tago_location(dest["terminalNm"], dest["terminalId"]), row, "BUS",
                                  fetched_at=datetime.now(KST), fare=fare, grade=row.get("gradeNm"), service_type="INTERCITY_BUS")
        run.samples["intercity"] = option
        return {"route_id": row.get("routeId"), "trip_id": None, "grade": row.get("gradeNm"),
                "schedule": option.schedule.model_dump(mode="json"), "duration_sec": option.duration_sec,
                "fare_krw": str(fare.amount) if fare.amount is not None else None,
                "response_fields": sorted(row)}

    def current_day():
        if lookup_result.status != "PASS":
            return Outcome("NOT_RUN", note="터미널 조회 선행 필요")
        probes = []
        sample = None
        for origin in candidates["대전"]:
            for dest in candidates["공주"]:
                rows, total = timetable(origin, dest, today)
                probes.append({"origin": origin["terminalNm"], "destination": dest["terminalNm"],
                               "origin_id": origin["terminalId"], "destination_id": dest["terminalId"],
                               "count": total if total is not None else len(rows)})
                if rows and sample is None:
                    sample = summarize(origin, dest, rows[0])
                    selected["representative"] = (origin, dest)
        if "representative" not in selected:
            selected["representative"] = (candidates["대전"][0], candidates["공주"][0])
        origin, dest = CONTROL_ORIGIN, CONTROL_DESTINATION
        rows, total = timetable(origin, dest, today)
        selected["control"] = (origin, dest, len(rows))
        control = {"origin": origin["terminalNm"], "destination": dest["terminalNm"],
                   "origin_id": origin["terminalId"], "destination_id": dest["terminalId"],
                   "ids_source": "공공데이터포털 공식 명세 샘플", "count": total if total is not None else len(rows), "sample": None}
        if rows:
            control["sample"] = summarize(origin, dest, rows[0]) if sample is None else {
                "departure": rows[0]["depPlandTime"], "arrival": rows[0]["arrPlandTime"],
                "fare_krw": rows[0].get("charge"), "grade": rows[0].get("gradeNm"),
            }
        best_sample = sample or control["sample"]
        missing = tuple(field for field, value in (
            ("trip_id", None), ("fare", best_sample and best_sample.get("fare_krw")),
            ("grade", best_sample and best_sample.get("grade")),
        ) if value is None)
        return Outcome("PARTIAL" if sample is None or missing else "PASS",
                       {"representative_routes": probes, "representative_sample": sample, "control": control}, missing,
                       "routeId는 노선 ID이며 개별 운행편 ID는 확인되지 않음. 빈 편수는 조회한 터미널 조합 기준.")

    check(run, "EXT-02", API, "당일 운행편 및 공식 예제 노선 대조",
          {"method": "GET", "operation": TIMETABLE, "date": today.isoformat(), "route": "대전 → 공주", "control": "서울남부 → 태안"}, current_day)

    def future():
        if "control" not in selected:
            return Outcome("NOT_RUN", note="당일 대조 노선 조회 선행 필요")
        origin, dest = selected["representative"]
        representative, _ = timetable(origin, dest, today + timedelta(days=1))
        origin, dest, today_count = selected["control"]
        observations = []
        for offset in (1, 7, 30):
            date = today + timedelta(days=offset)
            rows, total = timetable(origin, dest, date)
            observations.append({"offset_days": offset, "date": date.isoformat(),
                                 "count": total if total is not None else len(rows),
                                 "returned_departures": [row["depPlandTime"] for row in rows[:3]]})
        data = {"representative_next_day_count": len(representative), "control_today_sample_count": today_count,
                "control_future_observations": observations}
        if representative or any(item["count"] for item in observations):
            return Outcome("PARTIAL", data, note="당일만 제공한다는 공식 안내와 달리 미래 날짜 응답이 관측됨. 전체 지원 기간은 확인되지 않음.")
        if today_count:
            return Outcome("UNSUPPORTED", data, note="공식 명세는 당일만 제공. 당일 운행이 확인된 대조 노선도 테스트한 미래 날짜에는 빈 배열.")
        return Outcome("PARTIAL", data, note="당일 대조 운행편도 비어 있어 날짜 제한과 구분할 수 없음.")

    check(run, "EXT-03", API, "당일·미래 날짜 비교",
          {"method": "GET", "operation": TIMETABLE, "today": today.isoformat(), "offset_days": [1, 7, 30]}, future)


SERVICE = (API, "DATA_GO_KR_KEY", intercity)

if __name__ == "__main__":
    raise SystemExit(cli({"intercity": SERVICE}, allow_missing=("intercity",)))
