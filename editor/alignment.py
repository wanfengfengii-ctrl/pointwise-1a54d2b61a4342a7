from dataclasses import dataclass

from assets.access import read_revision
from assets.tracks import TrackKind
from service import fields, frame_number, identifier, require


@dataclass(frozen=True)
class SourceSpan:
    track: str
    revision: str
    start: int
    stop: int

    @classmethod
    def from_dict(cls, value):
        fields(value, 'track', 'revision', 'start', 'stop')
        start = frame_number(value['start'], 'invalid_span')
        stop = frame_number(value['stop'], 'invalid_span')
        require(start < stop, 'invalid_span')
        return cls(identifier(value['track']), identifier(value['revision']), start, stop)


@dataclass(frozen=True)
class SourceOrigin:
    track: str
    revision: str
    frame: int


@dataclass(frozen=True)
class AlignedFrame:
    frame: int
    bed: int
    narration: int | None
    bed_origin: SourceOrigin
    narration_origin: SourceOrigin | None


def _take(db, raw_span, kind):
    span = SourceSpan.from_dict(raw_span)
    revision = read_revision(db, span.track, span.revision)
    require(revision.track.kind == kind, 'span_kind_mismatch')
    require(span.stop <= len(revision.frames), 'span_out_of_range')
    return [(frame.sample, SourceOrigin(span.track, span.revision, frame.frame))
            for frame in revision.frames[span.start:span.stop]]


def align_chapter(db, bed_span, narration_span):
    bed = _take(db, bed_span, TrackKind.BED)
    if narration_span is None:
        narration = [(None, None)] * len(bed)
    else:
        narration = _take(db, narration_span, TrackKind.NARRATION)
        require(len(bed) == len(narration), 'unaligned_spans')
    return tuple(
        AlignedFrame(index, bed_value, voice, bed_origin,
                     voice_origin if voice is not None else None)
        for index, ((bed_value, bed_origin), (voice, voice_origin))
        in enumerate(zip(bed, narration, strict=True))
    )
