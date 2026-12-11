from api_test_support import DATA, cli, tago


def train(run, key):
    tago(run, key, api="TAGO 열차", base=f"{DATA}/1613000/TrainInfo",
         lookup_op="GetCtyAcctoTrainSttnList", trip_op="GetStrtpntAlocFndTrainInfo",
         lookup_cases=[("서울", {"cityCode": 11}), ("대전", {"cityCode": 25})],
         id_field="nodeid", name_field="nodename", origin_field="depPlaceId",
         destination_field="arrPlaceId", fare_field="adultcharge", class_field="traingradename")


SERVICE = ("TAGO 열차", "DATA_GO_KR_KEY", train)


if __name__ == "__main__":
    raise SystemExit(cli({"train": SERVICE}))
