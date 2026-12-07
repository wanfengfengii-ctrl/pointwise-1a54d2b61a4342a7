from dataclasses import asdict, dataclass
import json

from editor.alignment import align_chapter
from service import atomic, fields, identifier, json_text, require


@dataclass(frozen=True)
class ChapterDraft:
    draft: str
    order: tuple[str, ...]
    chapters: dict

    def to_dict(self):
        return {'draft': self.draft, 'order': list(self.order), 'chapters': self.chapters}


def initialize_chapters(db):
    db.execute('CREATE TABLE IF NOT EXISTS chapter_drafts (draft TEXT PRIMARY KEY, body TEXT NOT NULL)')


def save_chapter_draft(db, data):
    fields(data, 'draft', 'chapters')
    name = identifier(data['draft'])
    entries = data['chapters']
    require(type(entries) is list and bool(entries), 'invalid_chapters')
    with atomic(db):
        chapters = {}
        for entry in entries:
            fields(entry, 'chapter', 'bed', 'narration')
            chapter = identifier(entry['chapter'])
            require(chapter not in chapters, 'duplicate_chapter')
            frames = align_chapter(db, entry['bed'], entry['narration'])
            chapters[chapter] = [asdict(frame) for frame in frames]
        draft = ChapterDraft(name, tuple(chapters), chapters)
        db.execute('''
            INSERT INTO chapter_drafts VALUES (?, ?)
            ON CONFLICT(draft) DO UPDATE SET body = excluded.body
        ''', (name, json_text(draft.to_dict())))
    return draft


def read_chapter_draft(db, name):
    row = db.execute('SELECT body FROM chapter_drafts WHERE draft = ?', (identifier(name),)).fetchone()
    require(row is not None, 'draft_not_found', 404)
    body = json.loads(row[0])
    return ChapterDraft(body['draft'], tuple(body['order']), body['chapters'])
