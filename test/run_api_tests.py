"""Run domestic API smoke tests, or select a subset with --only."""

from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import re
from time import monotonic
import webbrowser

from api_test_support import cli, fail
from test_dto import SERVICE as DTO
from test_opinet import SERVICE as OPINET
from test_tago_flight import SERVICE as FLIGHT
from test_tago_intercity import SERVICE as INTERCITY
from test_kakao_local import SERVICE as LOCAL
from test_kakao_mobility import SERVICE as MOBILITY
from test_odsay import GYEONGBOKGUNG, SEOUL_STATION, SERVICE as ODSAY
from test_tago_bus import SERVICE as BUS
from test_tago_train import SERVICE as TRAIN
from test_tmap import SERVICE as TMAP
from test_tourapi import SERVICE as TOUR


def kakao_maps(run, key):
    from secrets import token_urlsafe

    def render():
        if not re.fullmatch(r"[a-zA-Z0-9_-]+", key):
            fail("키 형식 확인 필요", "Kakao JavaScript 키를 확인해 주세요.")
        path = run.car_path if len(run.car_path) > 1 else [
            SEOUL_STATION[::-1], (37.563, 126.9769), GYEONGBOKGUNG[::-1],
        ]
        label = "Kakao Mobility 자동차 경로" if len(run.car_path) > 1 else "테스트용 경로선"
        token = token_urlsafe(24)
        config = json.dumps({"key": key, "path": path, "label": label, "token": token})
        template = Path(__file__).with_name("test_kakao_map.html").read_text(encoding="utf-8")
        page = template.replace("/* CONFIG */ null", config, 1).encode("utf-8")
        results = []

        class MapHandler(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                pass

            def do_GET(self):
                if self.path != f"/{token}":
                    self.send_error(404)
                    return
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Referrer-Policy", "origin")
                self.end_headers()
                self.wfile.write(page)

            def do_POST(self):
                size = int(self.headers.get("Content-Length", "0"))
                if self.path != f"/result/{token}" or not 1 <= size <= 24:
                    self.send_error(404)
                    return
                result = self.rfile.read(size).decode("ascii", errors="replace")
                results.append(result)
                self.send_response(204)
                self.end_headers()

        try:
            server = HTTPServer(("127.0.0.1", 8000), MapHandler)
        except OSError:
            fail("로컬 서버 시작 실패", "localhost:8000 포트를 확인해 주세요.")
        with server:
            server.timeout = 1
            url = f"http://localhost:8000/{token}"
            webbrowser.open(url)
            print(f"Kakao Maps SDK 브라우저 확인 · {url}", flush=True)
            deadline = monotonic() + 40
            while not results and monotonic() < deadline:
                server.handle_request()
        result = results[0] if results else "browser-timeout"
        if result == "pass":
            return {"마커": 2, "경로선": label, "지도 타일": "로드됨"}
        if result == "sdk-error":
            fail("SDK 로드 실패", "JavaScript 키, 지도 사용 설정, 등록 도메인 http://localhost:8000 확인")
        fail("렌더링 확인 실패", result)

    run.check("Kakao Maps SDK", "지도·마커·경로선", render)


SERVICES = {
    "odsay": ODSAY,
    "tour": TOUR,
    "train": TRAIN,
    "bus": BUS,
    "local": LOCAL,
    "mobility": MOBILITY,
    "tmap": TMAP,
    "maps": ("Kakao Maps SDK", "KAKAO_JS_KEY", kakao_maps),
    "intercity": INTERCITY,
    "flight": FLIGHT,
    "opinet": OPINET,
    "dto": DTO,
}


if __name__ == "__main__":
    raise SystemExit(cli(SERVICES, allow_missing=("intercity", "flight", "opinet")))
