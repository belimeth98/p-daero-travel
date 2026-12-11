from typing import Protocol, TypeVar

from common.dto import ApiResultDTO

QueryT = TypeVar("QueryT", contravariant=True)
ResultT = TypeVar("ResultT")


class Adapter(Protocol[QueryT, ResultT]):
    def fetch(self, query: QueryT) -> ApiResultDTO[ResultT]:
        """Normalize a provider response or error before it leaves the adapter."""
        ...
