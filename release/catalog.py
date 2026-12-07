import json

from service import identifier, json_text, require


def initialize_catalog(db):
    db.execute('CREATE TABLE IF NOT EXISTS editions (edition TEXT PRIMARY KEY, package TEXT NOT NULL)')
    db.execute('''
        CREATE TABLE IF NOT EXISTS edition_origins (
            edition TEXT NOT NULL REFERENCES editions(edition), chapter TEXT NOT NULL,
            frame INTEGER NOT NULL, origin TEXT NOT NULL, PRIMARY KEY(edition, chapter, frame)
        )
    ''')


def store_edition(db, package):
    manifest = package.manifest
    db.execute('INSERT INTO editions VALUES (?, ?)', (manifest.edition, json_text(package.to_dict())))
    db.executemany('INSERT INTO edition_origins VALUES (?, ?, ?, ?)', (
        (manifest.edition, chapter, origin['frame'], json_text(origin))
        for chapter in manifest.order for origin in manifest.origins[chapter]
    ))


def read_edition(db, edition):
    row = db.execute('SELECT package FROM editions WHERE edition = ?', (identifier(edition),)).fetchone()
    require(row is not None, 'edition_not_found', 404)
    return json.loads(row[0])


def read_edition_frame_origin(db, edition, chapter, frame):
    row = db.execute('''
        SELECT origin FROM edition_origins WHERE edition = ? AND chapter = ? AND frame = ?
    ''', (edition, chapter, frame)).fetchone()
    require(row is not None, 'frozen_origin_missing', 409)
    return json.loads(row[0])
