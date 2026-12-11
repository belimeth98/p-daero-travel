from api_test_support import DATA, cli, tago


def bus(run, key):
    tago(run, key, api="TAGO 고속버스", base=f"{DATA}/1613000/ExpBusInfo",
         lookup_op="GetExpBusTrminlList", trip_op="GetStrtpntAlocFndExpbusInfo",
         lookup_cases=[("서울경부", {"terminalNm": "서울경부"}), ("대전복합", {"terminalNm": "대전복합"})],
         id_field="terminalId", name_field="terminalNm", origin_field="depTerminalId",
         destination_field="arrTerminalId", fare_field="charge", class_field="gradeNm")


SERVICE = ("TAGO 고속버스", "DATA_GO_KR_KEY", bus)


if __name__ == "__main__":
    raise SystemExit(cli({"bus": SERVICE}))
