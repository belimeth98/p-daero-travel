"""Editable planning assumptions, not verified airport/ground transport durations."""
ARRIVAL_BUFFER_MINUTES = 120
DEPARTURE_BUFFER_MINUTES = 180
MAX_BUFFER_MINUTES = 720


def buffer_values(source):
    defaults = {'arrival_buffer_minutes': ARRIVAL_BUFFER_MINUTES,
                'departure_buffer_minutes': DEPARTURE_BUFFER_MINUTES}
    for field, default in defaults.items():
        value = source.get(field, default) if isinstance(source, dict) else getattr(source, field, default)
        defaults[field] = value if type(value) is int and 0 <= value <= MAX_BUFFER_MINUTES else default
    return defaults


def saved_airport_buffers(trip):
    """Reports/direct arrangement use the policy approved with the saved plan."""
    constraints = trip.ai_proposals.filter(status='APPROVED').order_by(
        '-applied_plan_version', '-pk').values_list('constraints', flat=True).first()
    if constraints is None:
        return buffer_values(None)
    # Plans approved before this feature must not acquire a new policy retroactively.
    return buffer_values({'arrival_buffer_minutes': 0, 'departure_buffer_minutes': 0, **constraints})
