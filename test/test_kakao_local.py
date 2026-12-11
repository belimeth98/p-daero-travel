from api_test_support import cli, first


LOCAL = "https://dapi.kakao.com/v2/local/search"


def kakao_local(run, key):
    def search(operation, query):
        payload = run.request(f"{LOCAL}/{operation}.json", {"query": query, "size": 5},
                              {"Authorization": f"KakaoAK {key}"})
        row = first(payload["documents"])
        return {"이름": row.get("place_name"), "주소": row["address_name"],
                "경도": float(row["x"]), "위도": float(row["y"])}

    for query in ("서울역", "대전역"):
        run.check("Kakao Local", f"장소 검색 · {query}", lambda: search("keyword", query))
    run.check("Kakao Local", "주소 → 좌표", lambda: search("address", "서울 종로구 사직로 161"))


SERVICE = ("Kakao Local", "KAKAO_REST_API_KEY", kakao_local)


if __name__ == "__main__":
    raise SystemExit(cli({"local": SERVICE}))
