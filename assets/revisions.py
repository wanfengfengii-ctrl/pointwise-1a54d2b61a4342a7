from dataclasses import asdict, dataclass

from assets.frames import SourceFrame, normalize_source_frames
from assets.tracks import Track, validate_track_kind
from service import identifier


@dataclass(frozen=True)
class TrackRevision:
    track: Track
    revision: str
    frames: tuple[SourceFrame, ...]

    def to_dict(self):
        return {
            'track': self.track.name,
            'kind': self.track.kind.value,
            'revision': self.revision,
            'frames': [asdict(frame) for frame in self.frames],
        }


def build_revision(name, revision, kind, values):
    track = Track(identifier(name), validate_track_kind(kind))
    return TrackRevision(track, identifier(revision), normalize_source_frames(values, track.kind))


def compare_revision_body(original, proposed):
    return original == proposed
