from dataclasses import dataclass

from service import fields, frame_number, identifier, json_text, require


@dataclass(frozen=True)
class EditionManifest:
    edition: str
    order: tuple[str, ...]
    counts: dict
    origins: dict

    def to_dict(self):
        return {'edition': self.edition, 'order': list(self.order),
                'counts': self.counts, 'origins': self.origins}


def chapter_order(order):
    require(type(order) is list and bool(order), 'invalid_chapter_order')
    names = tuple(identifier(name) for name in order)
    require(len(set(names)) == len(names), 'duplicate_chapter')
    return names


def build_manifest(edition, order, chapters):
    return EditionManifest(
        edition, tuple(order),
        {chapter: len(chapters[chapter]) for chapter in order},
        {chapter: [frame['origin'] for frame in chapters[chapter]] for chapter in order},
    )


def _check_layer(origin, index, kind, track_kinds):
    fields(origin, 'track', 'revision', 'frame', code='invalid_source_origin')
    track = identifier(origin['track'])
    revision = identifier(origin['revision'])
    source_frame = frame_number(origin['frame'], 'invalid_source_origin')
    require(track_kinds.setdefault(track, kind) == kind, 'inconsistent_origin_kind')
    require(source_frame >= index, 'inconsistent_source_span')
    return track, revision, source_frame - index


def _verify_origins(edition, chapter, frames, track_kinds):
    spans = {}
    for index, entry in enumerate(frames):
        origin = fields(entry['origin'], 'edition', 'chapter', 'frame', 'bed', 'narration',
                        code='invalid_frame_origin')
        coordinate = (origin['edition'], origin['chapter'], frame_number(origin['frame']))
        require(coordinate == (edition, chapter, index), 'inconsistent_frame_origin')
        require((origin['narration'] is None) == (entry['narration'] is None),
                'inconsistent_narration_origin')
        for kind in ('bed', 'narration'):
            if kind == 'bed' or origin[kind] is not None:
                span = _check_layer(origin[kind], index, kind, track_kinds)
                require(spans.setdefault(kind, span) == span, 'inconsistent_source_span')


def validate_manifest(value, chapters):
    fields(value, 'edition', 'order', 'counts', 'origins', code='invalid_manifest')
    edition = identifier(value['edition'])
    order = chapter_order(value['order'])
    require(chapters.keys() == set(order), 'chapter_coverage_mismatch')
    actual = build_manifest(edition, order, chapters)
    require(json_text(value) == json_text(actual.to_dict()), 'manifest_coverage_mismatch')
    track_kinds = {}
    for chapter in order:
        _verify_origins(edition, chapter, chapters[chapter], track_kinds)
    return actual
