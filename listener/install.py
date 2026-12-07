import json

from release.package import read_edition_package
from service import atomic, json_text, require


def initialize_installations(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS installed_editions (edition TEXT PRIMARY KEY, package TEXT NOT NULL)
    ''')
    db.execute('''
        CREATE TABLE IF NOT EXISTS active_edition (
            slot INTEGER PRIMARY KEY CHECK(slot = 1),
            edition TEXT NOT NULL REFERENCES installed_editions(edition)
        )
    ''')


def install_edition(db, value):
    package = read_edition_package(value)
    edition = package.manifest.edition
    body = json_text(package.to_dict())
    with atomic(db):
        row = db.execute('SELECT package FROM installed_editions WHERE edition = ?', (edition,)).fetchone()
        if row is None:
            db.execute('INSERT INTO installed_editions VALUES (?, ?)', (edition, body))
        else:
            require(row[0] == body, 'installed_edition_conflict', 409)
        db.execute('''
            INSERT INTO active_edition VALUES (1, ?)
            ON CONFLICT(slot) DO UPDATE SET edition = excluded.edition
        ''', (edition,))
    return {'edition': edition, 'order': list(package.manifest.order)}


def read_active_edition(db):
    row = db.execute('''
        SELECT i.package FROM active_edition a JOIN installed_editions i ON i.edition = a.edition
        WHERE a.slot = 1
    ''').fetchone()
    require(row is not None, 'no_active_edition', 409)
    return json.loads(row[0])


def read_installed_chapter(db, edition, chapter):
    row = db.execute('SELECT package FROM installed_editions WHERE edition = ?', (edition,)).fetchone()
    require(row is not None, 'installed_edition_missing', 409)
    frames = json.loads(row[0])['chapters'].get(chapter)
    require(frames is not None, 'chapter_not_found', 404)
    return frames


def read_installed_frame(db, edition, chapter, frame):
    frames = read_installed_chapter(db, edition, chapter)
    require(0 <= frame < len(frames), 'chapter_end', 409)
    return frames[frame]
