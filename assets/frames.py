from dataclasses import dataclass

from assets.tracks import TrackKind
from service import require


@dataclass(frozen=True)
class SourceFrame:
    frame: int
    sample: int | None


def validate_sample(value):
    require(type(value) is int and -128 <= value <= 127, 'invalid_sample')
    return value


def normalize_source_frames(values, kind):
    require(type(values) is list and bool(values), 'invalid_source_frames')
    frames = []
    for number, value in enumerate(values):
        if value is not None or kind != TrackKind.NARRATION:
            validate_sample(value)
        frames.append(SourceFrame(number, value))
    return tuple(frames)
