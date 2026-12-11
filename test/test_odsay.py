import ctypes
import os
from threading import Thread
from urllib.parse import unquote

from api_test_support import cli, error_status, fail, first, inspect_error, number


ODSAY = "https://api.odsay.com/v1/api/searchPubTransPathT"
SEOUL_STATION = (126.9707, 37.5547)
GYEONGBOKGUNG = (126.9769, 37.5759)


def odsay(run, key):
    def directions():
        payload = run.request(ODSAY, {"SX": SEOUL_STATION[0], "SY": SEOUL_STATION[1],
                              "EX": GYEONGBOKGUNG[0], "EY": GYEONGBOKGUNG[1],
                              "apiKey": unquote(key), "output": "json"})
        if "error" in payload:
            code, message = inspect_error(payload)
            status = error_status(run.http, message)
            fail(status, "ODsay 결과 코드", code)
        paths = payload["result"]["path"]
        info = first(paths)["info"]
        return {"경로 수": len(paths), "거리(m)": info.get("totalDistance"),
                "시간(초)": number(info["totalTime"]) * 60, "운임(원)": number(info.get("payment")),
                "버스 환승": info["busTransitCount"], "지하철 환승": info["subwayTransitCount"]}

    if run.check("ODsay", "서울역 → 경복궁", directions) is None and os.name == "nt" and not run.no_prompt:
        row = run.results[-1]
        message = row["상태"]
        if row.get("HTTP") is not None:
            message += f"\nHTTP {row['HTTP']}"
        if row.get("코드") is not None:
            message += f"\nODsay 코드 {row['코드']}"
        if row["상태"] == "인증·권한 오류":
            message += "\nODsay LAB의 Server 키, 등록 공인 IP, 승인 상태를 확인하세요."
        Thread(target=ctypes.windll.user32.MessageBoxW,
               args=(None, message, "ODsay API 테스트", 0x00040030)).start()


SERVICE = ("ODsay", "ODSAY_API_KEY", odsay)


if __name__ == "__main__":
    raise SystemExit(cli({"odsay": SERVICE}))
