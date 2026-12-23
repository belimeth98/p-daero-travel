"""Rank local candidates by the owner's preference tier and diversify equal ranks.

Names, source ordering, unverified popularity and missing rating data are not
ranking signals. This module performs no external requests or database writes.
"""
from collections import Counter, defaultdict, deque
from random import Random

from accounts.models import TravelProfile
from destinations.catalog import CATEGORIES, catalog_queryset, counts_by_category
from destinations.models import Favorite
from records.models import VisitRecord

from .models import AIProposal
from .place_matching import distinct_places


# Lower is wanted more: matches this consultation, own favorite, preferred type, type seen in favorites or visits, rest.
WANTED, FAVORITE, PREFERRED, HISTORY, OTHER = range(5)


def ranked_candidates(trip, constraints, items, rows, wanted=frozenset()):
    favorites = set(Favorite.objects.filter(user_id=trip.user_id).values_list('destination_id', flat=True))
    visited = set(VisitRecord.objects.filter(trip__user_id=trip.user_id, destination_id__isnull=False)
                  .values_list('destination_id', flat=True))
    scheduled = {item.destination_id for item in items if item.destination_id and item.status != 'CANCELLED'}
    used = scheduled | set(constraints.required_destination_ids)
    pool = list(rows.exclude(pk__in=visited | used).order_by('pk'))
    catalog = catalog_queryset()
    favorite_counts = counts_by_category(catalog.filter(pk__in=favorites))
    visit_counts = counts_by_category(catalog.filter(pk__in=visited))
    preferred = constraints.preferred_categories or TravelProfile.objects.filter(user_id=trip.user_id).values_list(
        'preferred_categories', flat=True).first() or []
    scores = {category: (3 if category in preferred else 0) + favorite_counts.get(category, 0)
              + min(visit_counts.get(category, 0), 3) for category in CATEGORIES}

    previous = list(AIProposal.objects.filter(trip_id=trip.pk).order_by('-pk').only('pk', 'candidates')[:3])
    recent = Counter()
    for proposal in previous:
        shown = {change['destination_id'] for candidate in proposal.candidates
                 for change in candidate.get('changes', [])
                 if change.get('action') == 'ADD' and change.get('destination_id')}
        recent.update(shown)
    # Stable retries for the same saved state; a new saved proposal rotates ties.
    # Random is only for equal scores, not a replacement for preference ranking.
    nonce = previous[0].pk if previous else 0
    Random(f'{trip.user_id}:{trip.pk}:{trip.plan_version}:{nonce}').shuffle(pool)

    for place in pool:
        place.preference_tier = (WANTED if place.pk in wanted
                                 else FAVORITE if place.pk in favorites
                                 else PREFERRED if place.category_code in preferred
                                 else HISTORY if scores.get(place.category_code, 0)
                                 else OTHER)

    # Repetition only rotates places inside a tier; it never outranks what the user asked for.
    pool.sort(key=lambda place: (place.preference_tier, recent[place.pk], -scores.get(place.category_code, 0)))
    # After ranking, so the more wanted row of a twice-listed sight is the one kept.
    return distinct_places(pool, catalog.filter(pk__in=used))


def balanced_queue(places):
    """Round robin cities/types inside each preference tier, higher tiers first."""
    tiers = defaultdict(lambda: defaultdict(deque))
    for place in places:
        tiers[place.preference_tier][(place.city_id, place.category_code)].append(place)
    result = deque()
    for tier in sorted(tiers):
        groups = tiers[tier]
        while any(groups.values()):
            for queue in groups.values():
                if queue:
                    result.append(queue.popleft())
    return result
