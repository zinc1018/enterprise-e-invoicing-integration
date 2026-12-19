"""Buyer-country routing for synthetic examples. No statutory validators."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Profile:
    revision: str
    mock_delivery: bool = False


PROFILES = {
    "FR": Profile("FR-demo-v1", mock_delivery=True),
    "DE": Profile("DE-preview-v1"),
    "NL": Profile("NL-preview-v1"),
    "BE": Profile("BE-preview-v1"),
}
UNKNOWN = Profile("unsupported")


def profile_for(country):
    return PROFILES.get(country, UNKNOWN)


def routing_hold(country, revision):
    profile = profile_for(country)
    if profile == UNKNOWN:
        return "Unsupported country"
    if profile.revision != revision:
        return "Profile changed"
    if not profile.mock_delivery:
        return "Preview only"
    return None
