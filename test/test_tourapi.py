from api_test_support import TOUR, cli, fail, fields, first


def tour(run, key):
    api = "TourAPI"

    def call(operation, **params):
        return run.public(TOUR, operation, key, **params)

    run.check(api, "서울 관광지 목록", lambda: fields(first(call("areaBasedList2", areaCode=1,
              contentTypeId=12)), "contentid title mapx mapy"))

    def palace():
        rows = call("searchKeyword2", keyword="경복궁", contentTypeId=12)
        row = next((row for row in rows if row.get("title") == "경복궁"), None)
        return fields(row or first(rows), "contentid title mapx mapy")

    hit = run.check(api, "경복궁 키워드 검색", palace)
    if hit:
        content_id = hit["contentid"]
    else:
        content_id = "126508"  # 경복궁 공개 콘텐츠 ID
    def detail():
        row = first(call("detailCommon2", contentId=content_id))
        return {**fields(row, "contentid title addr1"), "소개 글자 수": len(row["overview"] or "")}

    def images():
        rows = call("detailImage2", contentId=content_id, imageYN="Y")
        row = first(rows)
        if not row.get("originimgurl"):
            fail("응답 필드 확인 필요", "첫 번째 이미지에 원본 URL이 없어요.")
        return {"응답 이미지 수": len(rows), "첫 이미지 공공누리 유형": row.get("cpyrhtDivCd")}

    run.check(api, "관광지 상세", detail)
    run.check(api, "관광지 이미지", images)


SERVICE = ("TourAPI", "DATA_GO_KR_KEY", tour)


if __name__ == "__main__":
    raise SystemExit(cli({"tour": SERVICE}))
