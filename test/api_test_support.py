"""HTTP requests and local reporting for the domestic API smoke tests."""

import argparse
from datetime import datetime, timedelta, timezone
from getpass import GetPassWarning, getpass
import json
import os
from pathlib import Path
import re
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener
import warnings
from xml.etree import ElementTree


DATA = "https://apis.data.go.kr"
TOUR = f"{DATA}/B551011/KorService2"
KST = timezone(timedelta(hours=9))


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


OPENER = build_opener(NoRedirect)


class TestIssue(Exception):
    def __init__(self, status, detail, code=None):
        self.status = status
        self.detail = detail
        self.code = code


def fail(status, detail, code=None):
    raise TestIssue(status, detail, code)


def get_code(value):
    if value is None:
        return None
    if re.fullmatch(r"[-\w]{1,24}", str(value), flags=re.ASCII):
        return str(value)
    return None


def inspect_error(payload):
    header = payload.get("response", {}).get("header", {}) or payload.get("header", {})
    error = payload.get("error") or payload.get("tmapError") or header
    if isinstance(error, list):
        error = error[0] if error else {}
    if not isinstance(error, dict):
        error = {}
    code = error.get("code", error.get("resultCode", error.get("errorCode", payload.get("code"))))
    message = " ".join(str(source.get(field, "")) for source in (error, payload)
                       for field in ("message", "msg", "resultMsg", "errorMessage", "errorType", "error"))
    return get_code(code), message.lower()


def error_status(http, message):
    if http == 429 or re.search(r"quota|request.limit|limited.number|too.many|초과", message):
        return "호출 한도"
    if http in (401, 403) or re.search(
        r"auth.*fail|unauthoriz|forbidden|access.denied|permission|service.key|app.key|"
        r"apikey|invalid.key|not.registered|referer|origin.mismatch|인증|승인|권한|등록.*ip|키.*등록", message
    ):
        return "인증·권한 오류"
    return "API 오류" if http < 300 else "HTTP 오류"


def decode_response(raw):
    try:
        payload = json.loads(raw)
        return payload if isinstance(payload, dict) else {}
    except (ValueError, UnicodeError):
        try:
            root = ElementTree.fromstring(raw)
        except ElementTree.ParseError:
            return {}
        return {"header": {
            "resultCode": root.findtext(".//returnReasonCode") or root.findtext(".//resultCode"),
            "resultMsg": root.findtext(".//returnAuthMsg") or root.findtext(".//resultMsg"),
        }}


class Run:
    def __init__(self, no_prompt, report, file_keys=None):
        self.no_prompt = no_prompt
        self.report = report
        self.keys = {}
        self.file_keys = file_keys or {}
        self.results = []
        self.car_path = []
        self.http = None
        self.business_code = None
        self.total_count = None
        self.baseline = []
        self.samples = {}

    def key(self, name):
        if name not in self.keys:
            value = (os.getenv(name) or self.file_keys.get(name) or "").strip()
            if not value and not self.no_prompt and sys.stdin.isatty():
                with warnings.catch_warnings():
                    warnings.simplefilter("error", GetPassWarning)
                    try:
                        value = getpass(f"{name} (숨김 입력, Enter로 건너뛰기): ").strip()
                    except (GetPassWarning, EOFError):
                        value = ""
            self.keys[name] = value
        return self.keys[name]

    def record(self, api, check, status, **details):
        row = {"API": api, "테스트": check, "상태": status, **details}
        self.results.append(row)
        report = json.dumps(self.results, ensure_ascii=False, indent=2)
        line = json.dumps(row, ensure_ascii=False)
        for key in self.keys.values():
            if key:
                for variant in {key, unquote(key), urlencode({"key": key})[4:]}:
                    if variant:
                        report = report.replace(variant, "[숨김]")
                        line = line.replace(variant, "[숨김]")
        self.report.write_text(report + "\n", encoding="utf-8")
        print(line, flush=True)

    def check(self, api, name, action):
        self.http = None
        try:
            data = action()
        except TestIssue as issue:
            self.record(api, name, issue.status, HTTP=self.http, 코드=issue.code, 설명=issue.detail)
            return None
        except (KeyError, IndexError, TypeError, ValueError, AttributeError):
            self.record(api, name, "응답 필드 확인 필요", HTTP=self.http)
            return None
        self.record(api, name, "통과", HTTP=self.http, 확인=data)
        return data

    def request(self, url, params=None, headers=None, body=None):
        request_headers = {"Accept": "application/json", **(headers or {})}
        data = None
        if body is not None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            request_headers["Content-Type"] = "application/json; charset=UTF-8"
        request = Request(f"{url}?{urlencode(params)}" if params else url,
                          headers=request_headers, data=data)
        try:
            with OPENER.open(request, timeout=10) as response:
                self.http = response.status
                payload = decode_response(response.read())
        except HTTPError as response:
            with response:
                self.http = response.code
                code, message = inspect_error(decode_response(response.read()))
                self.business_code = code
            fail(error_status(self.http, message), "공급원이 HTTP 오류를 반환했어요.", code)
        except (OSError, URLError) as error:
            reason = getattr(error, "reason", error)
            status = "타임아웃" if isinstance(reason, TimeoutError) else "연결 실패"
            fail(status, type(reason).__name__)
        if not payload:
            fail("응답 형식 확인 필요", "JSON 객체를 받지 못했어요.")
        return payload

    def public(self, base, operation, key, **params):
        query = {"serviceKey": unquote(key), "_type": "json", "pageNo": 1, "numOfRows": 10}
        if base == TOUR:
            query.update(MobileOS="ETC", MobileApp="Pdaero")
        payload = self.request(f"{base}/{operation}", {**query, **params})
        code, message = inspect_error(payload)
        self.business_code = code
        if code not in ("00", "0", "0000"):
            status = {"20": "인증·권한 오류", "21": "인증·권한 오류", "22": "호출 한도",
                      "30": "인증·권한 오류", "31": "인증·권한 오류", "32": "인증·권한 오류"}
            fail(status.get(code, error_status(self.http, message)), "공공데이터포털 결과 코드", code)
        body = payload["response"]["body"]
        self.total_count = body.get("totalCount")
        items = body.get("items") or {}
        rows = items.get("item", [])
        return [rows] if isinstance(rows, dict) else rows


def first(rows):
    if not rows:
        fail("빈 응답", "조건에 맞는 결과가 없어요.")
    return rows[0]


def number(value):
    if value is None or value == "":
        return None
    return float(value) if "." in str(value) else int(value)


def fields(row, selected):
    return {field: row[field] for field in selected.split()}


def tago(run, key, *, api, base, lookup_op, trip_op, lookup_cases, id_field, name_field,
         origin_field, destination_field, fare_field, class_field):
    travel_day = (datetime.now(KST) + timedelta(days=1)).strftime("%Y%m%d")

    def lookup(name, query):
        rows = run.public(base, lookup_op, key, **query, numOfRows=100)
        for row in rows:
            if row[name_field] == name or row[name_field] == name + "역":
                return fields(row, f"{id_field} {name_field}")
        fail("빈 응답", f"{name}의 ID를 찾지 못했어요.")

    origin, destination = [run.check(api, name + " ID", lambda: lookup(name, query))
                           for name, query in lookup_cases]
    if not origin or not destination:
        run.record(api, "시간표·운임", "건너뜀", 설명="출발·도착 ID 필요")
        return

    def schedule():
        rows = run.public(base, trip_op, key, depPlandTime=travel_day,
                          **{origin_field: origin[id_field], destination_field: destination[id_field]})
        row = {field.lower(): value for field, value in first(rows).items()}
        fare = number(row.get(fare_field))
        return {"조회일": travel_day, "반환 편수": len(rows), "출발": row["depplandtime"],
                "도착": row["arrplandtime"], "등급": row.get(class_field.lower()), "운임(원)": fare}

    run.check(api, "시간표·운임", schedule)


def cli(services, *, allow_missing=()):
    parser = argparse.ArgumentParser(description="P대로 국내 API 테스트")
    parser.add_argument("--only", nargs="+", choices=services, help="지정한 API만 실행")
    parser.add_argument("--no-prompt", action="store_true", help="키 미설정 시 입력을 생략")
    suffix = f"_{next(iter(services))}" if len(services) == 1 else ""
    report = Path(__file__).with_name(f"api_test_results{suffix}.json")
    parser.add_argument("--report", type=Path, default=report)
    parser.add_argument("--env-file", action="store_true", help="프로젝트 .env에서 API 키 불러오기")
    parser.add_argument("--baseline-report", type=Path, help="연료비 계산에 재사용할 기존 실호출 결과 JSON")
    args = parser.parse_args()
    file_keys = {}
    if args.env_file:
        try:
            from dotenv import dotenv_values
        except ImportError:
            parser.error("--env-file 옵션에는 python-dotenv가 필요해요. 프로젝트 가상환경을 사용해 주세요.")
        path = Path(__file__).with_name(".env")
        if not path.is_file():
            parser.error("프로젝트 폴더에 .env 파일이 없어요.")
        values = dotenv_values(path, encoding="utf-8-sig", interpolate=False)
        file_keys = {key_name: values.get(key_name) for _, key_name, _ in services.values() if key_name is not None}
    run = Run(args.no_prompt, args.report.resolve(), file_keys)
    if args.baseline_report:
        if args.baseline_report.resolve() == run.report:
            parser.error("기존 결과와 새 결과에 서로 다른 파일 경로를 지정해 주세요.")
        try:
            run.baseline = json.loads(args.baseline_report.read_text(encoding="utf-8-sig"))
            if not isinstance(run.baseline, list) or any(not isinstance(row, dict) for row in run.baseline):
                raise ValueError
        except (OSError, ValueError):
            parser.error("기존 실호출 결과 JSON을 읽을 수 없어요.")
    for service in args.only or services:
        name, key_name, test = services[service]
        key = run.key(key_name) if key_name is not None else None
        if key_name is not None and not key and service not in allow_missing:
            run.record(name, "실호출", "키 미제공", 설명=key_name)
        else:
            test(run, key)
    print(f"결과 파일 · {run.report}", flush=True)
    acceptable = {"통과", "PASS", "PARTIAL", "UNSUPPORTED", "MOCK_ONLY"}
    return int(any(row["상태"] not in acceptable for row in run.results))
