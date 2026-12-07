from dataclasses import dataclass

from assets.frames import validate_sample
from editor.preview import preview_samples
from release.manifest import EditionManifest, build_manifest, validate_manifest
from service import fields, frame_number, require


@dataclass(frozen=True)
class EditionPackage:
    manifest: EditionManifest
    chapters: dict

    def to_dict(self):
        return {'format': 1, 'manifest': self.manifest.to_dict(), 'chapters': self.chapters}


def build_edition_package(edition, order, aligned):
    chapters = {}
    for chapter in order:
        frames = aligned[chapter]
        frozen = []
        for frame, preview in zip(frames, preview_samples(frames), strict=True):
            number = frame['frame']
            frozen.append({
                'frame': number, 'bed': frame['bed'], 'narration': frame['narration'],
                'preview': preview,
                'origin': {
                    'edition': edition, 'chapter': chapter, 'frame': number,
                    'bed': frame['bed_origin'], 'narration': frame['narration_origin'],
                },
            })
        chapters[chapter] = frozen
    return EditionPackage(build_manifest(edition, order, chapters), chapters)


def read_edition_package(value):
    fields(value, 'format', 'manifest', 'chapters', code='invalid_package')
    require(type(value['format']) is int and value['format'] == 1, 'unsupported_package_format')
    chapters = value['chapters']
    require(type(chapters) is dict, 'invalid_package_chapters')
    for frames in chapters.values():
        require(type(frames) is list and bool(frames), 'invalid_package_frames')
        for index, frame in enumerate(frames):
            fields(frame, 'frame', 'bed', 'narration', 'preview', 'origin', code='invalid_package_frame')
            require(frame_number(frame['frame']) == index, 'frame_coverage_mismatch')
            validate_sample(frame['bed'])
            validate_sample(frame['preview'])
            if frame['narration'] is not None:
                validate_sample(frame['narration'])
    manifest = validate_manifest(value['manifest'], chapters)
    for frames in chapters.values():
        for frame, sample in zip(frames, preview_samples(frames), strict=True):
            require(frame['preview'] == sample, 'inconsistent_frozen_preview')
    return EditionPackage(manifest, chapters)
