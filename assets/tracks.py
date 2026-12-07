from dataclasses import dataclass
from enum import StrEnum

from service import Problem


class TrackKind(StrEnum):
    BED = 'bed'
    NARRATION = 'narration'


@dataclass(frozen=True)
class Track:
    name: str
    kind: TrackKind


def validate_track_kind(value):
    try:
        return TrackKind(value)
    except (ValueError, TypeError) as exc:
        raise Problem(400, 'invalid_track_kind') from exc
