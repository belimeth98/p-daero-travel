"""Record the evidence produced by the additional domestic API checks."""

from dataclasses import dataclass, field
from datetime import datetime
from time import perf_counter

from api_test_support import KST, TestIssue


@dataclass
class Outcome:
    status: str = "PASS"
    data: dict = field(default_factory=dict)
    missing: tuple[str, ...] = ()
    note: str | None = None
    error: str | None = None


def check(run, test_id, provider, name, conditions, action, *, evidence="live"):
    run.http = run.business_code = None
    started = datetime.now(KST)
    start_time = perf_counter()
    try:
        result = action()
    except TestIssue as exc:
        run.business_code = exc.code or run.business_code
        status = "BLOCKED" if exc.status in {"키 미제공", "인증·권한 오류", "호출 한도"} else "FAIL"
        result = Outcome(status, error=f"{exc.status}: {exc.detail}")
    except (ValueError, TypeError, KeyError, IndexError, AttributeError, ArithmeticError, AssertionError) as exc:
        # Provider errors can include a request URL or input values. Log the type only.
        result = Outcome("FAIL", error=type(exc).__name__)
    run.record(provider, name, result.status, test_id=test_id, provider=provider,
               executed_at=started.isoformat(timespec="seconds"), request=conditions,
               http_status=run.http, provider_code=run.business_code, response=result.data,
               missing_fields=list(result.missing), elapsed_ms=round((perf_counter() - start_time) * 1000),
               evidence=evidence, error=result.error, note=result.note)
    return result
