from dataclasses import asdict, dataclass

from editor.chapters import read_chapter_draft
from editor.mixing import INITIAL_GAIN_STEP, mix_frame
from service import identifier, require


@dataclass(frozen=True)
class PreviewFrame:
    frame: int
    sample: int
    bed_origin: dict
    narration_origin: dict | None


def preview_samples(frames):
    gain = INITIAL_GAIN_STEP
    for entry in frames:
        sample, gain = mix_frame(entry['bed'], entry['narration'], True, gain)
        yield sample


def preview_chapter(db, draft_name, chapter):
    draft = read_chapter_draft(db, draft_name)
    frames = draft.chapters.get(identifier(chapter))
    require(frames is not None, 'chapter_not_found', 404)
    preview = [
        asdict(PreviewFrame(frame['frame'], sample, frame['bed_origin'], frame['narration_origin']))
        for frame, sample in zip(frames, preview_samples(frames), strict=True)
    ]
    return {'draft': draft.draft, 'chapter': chapter, 'frames': preview}
