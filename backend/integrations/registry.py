from typing import Generic

from .base import Adapter, QueryT, ResultT
from .policies import DENY_ALL, ProviderPolicy


class AdapterRegistry(Generic[QueryT, ResultT]):
    """A registry for one adapter operation and its input/output types."""

    def __init__(self):
        self._adapters: dict[str, tuple[Adapter[QueryT, ResultT], ProviderPolicy]] = {}

    def register(
        self,
        provider: str,
        adapter: Adapter[QueryT, ResultT],
        policy: ProviderPolicy = DENY_ALL,
    ) -> None:
        if provider in self._adapters:
            raise ValueError(f"Adapter already registered for {provider}")
        self._adapters[provider] = adapter, policy

    def resolve(self, provider: str) -> tuple[Adapter[QueryT, ResultT], ProviderPolicy]:
        return self._adapters[provider]
