from dataclasses import dataclass
from enum import StrEnum


class DataUse(StrEnum):
    PERSIST = "persist"
    CACHE = "cache"
    DISPLAY = "display"
    CALCULATE = "calculate"
    AI_EXPORT = "ai_export"


@dataclass(frozen=True)
class ProviderPolicy:
    persist_fields: frozenset[str] = frozenset()
    cache_fields: frozenset[str] = frozenset()
    display_fields: frozenset[str] = frozenset()
    calculation_fields: frozenset[str] = frozenset()
    ai_fields: frozenset[str] = frozenset()
    cache_ttl_seconds: int = 0

    def allows(self, field: str, use: DataUse, *, ttl_seconds: int | None = None) -> bool:
        if use == DataUse.CACHE:
            return (
                field in self.cache_fields
                and ttl_seconds is not None
                and 0 < ttl_seconds <= self.cache_ttl_seconds
            )

        fields = {
            DataUse.PERSIST: self.persist_fields,
            DataUse.DISPLAY: self.display_fields,
            DataUse.CALCULATE: self.calculation_fields,
            DataUse.AI_EXPORT: self.ai_fields,
        }
        return field in fields.get(use, frozenset())


DENY_ALL = ProviderPolicy()
