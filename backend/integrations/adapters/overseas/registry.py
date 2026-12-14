"""Explicit lookup only. No background requests or automatic city enablement."""
import os

from integrations.registry import AdapterRegistry
from .places import GooglePlacesAdapter, PLACE_POLICY
from .routes import GoogleRoutesAdapter, MODES, ROUTES_POLICY


def build_registry(*, client=None, include_geometry=False):
    key = os.environ.get("GOOGLE_MAPS_SERVER_KEY")
    registry = AdapterRegistry()
    registry.register("GOOGLE_PLACES", GooglePlacesAdapter(key, client=client), PLACE_POLICY)
    for mode in MODES:
        adapter = GoogleRoutesAdapter(key, mode, client=client, include_geometry=include_geometry)
        registry.register(f"GOOGLE_ROUTES:{mode.value}", adapter, ROUTES_POLICY)
    return registry
