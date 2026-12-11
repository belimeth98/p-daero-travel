from urllib.parse import quote

from api_test_support import cli, error_status, fail, first, inspect_error


TMAP = "https://apis.openapi.sk.com/tmap/routes/pedestrian"
GYEONGBOKGUNG = (126.9769, 37.5759)
GWANGHWAMUN = (126.9769, 37.5726)


def tmap(run, key):
    def directions():
        payload = run.request(TMAP, {"version": 1}, {"appKey": key}, body={
            "startX": GYEONGBOKGUNG[0], "startY": GYEONGBOKGUNG[1],
            "endX": GWANGHWAMUN[0], "endY": GWANGHWAMUN[1],
            "startName": quote("경복궁"), "endName": quote("광화문광장"),
            "reqCoordType": "WGS84GEO", "resCoordType": "WGS84GEO",
        })
        if "error" in payload or "tmapError" in payload:
            code, message = inspect_error(payload)
            fail(error_status(run.http, message), "TMAP 결과 코드", code)
        summary = first(payload["features"])["properties"]
        return {"거리(m)": summary["totalDistance"], "시간(초)": summary["totalTime"]}

    run.check("TMAP", "경복궁 → 광화문광장", directions)


SERVICE = ("TMAP", "TMAP_APP_KEY", tmap)


if __name__ == "__main__":
    raise SystemExit(cli({"tmap": SERVICE}))
