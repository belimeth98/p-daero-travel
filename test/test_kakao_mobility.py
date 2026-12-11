from api_test_support import cli, fail, first, get_code


MOBILITY = "https://apis-navi.kakaomobility.com/v1/directions"
DAEJEON_STATION = (127.4348, 36.3324)
SCIENCE_MUSEUM = (127.3753, 36.3756)


def kakao_mobility(run, key):
    def directions():
        payload = run.request(MOBILITY, {"origin": ",".join(map(str, DAEJEON_STATION)),
                              "destination": ",".join(map(str, SCIENCE_MUSEUM))},
                              {"Authorization": f"KakaoAK {key}"})
        route = first(payload["routes"])
        if route["result_code"] != 0:
            fail("API 오류", "길찾기 결과 코드", get_code(route["result_code"]))
        summary = route["summary"]
        for section in route.get("sections", []):
            for road in section.get("roads", []):
                vertices = road.get("vertexes", [])
                run.car_path.extend(zip(vertices[1::2], vertices[::2]))
        return {"거리(m)": summary["distance"], "시간(초)": summary["duration"],
                "통행료(원)": summary.get("fare", {}).get("toll")}

    run.check("Kakao Mobility", "대전역 → 국립중앙과학관", directions)


SERVICE = ("Kakao Mobility", "KAKAO_REST_API_KEY", kakao_mobility)


if __name__ == "__main__":
    raise SystemExit(cli({"mobility": SERVICE}))
