import json

from assets.revisions import build_revision, compare_revision_body
from service import atomic, fields, identifier, json_text, require


def initialize_assets(db):
    db.execute('CREATE TABLE IF NOT EXISTS tracks (name TEXT PRIMARY KEY, kind TEXT NOT NULL)')
    db.execute('''
        CREATE TABLE IF NOT EXISTS track_revisions (
            track TEXT NOT NULL REFERENCES tracks(name), revision TEXT NOT NULL,
            samples TEXT NOT NULL, PRIMARY KEY(track, revision)
        )
    ''')


def register_track(db, data):
    fields(data, 'track', 'revision', 'kind', 'samples')
    proposed = build_revision(data['track'], data['revision'], data['kind'], data['samples'])
    track = proposed.track
    with atomic(db):
        existing_kind = db.execute('SELECT kind FROM tracks WHERE name = ?', (track.name,)).fetchone()
        if existing_kind is None:
            db.execute('INSERT INTO tracks VALUES (?, ?)', (track.name, track.kind.value))
        else:
            require(existing_kind[0] == track.kind.value, 'track_kind_conflict', 409)
        key = (track.name, proposed.revision)
        row = db.execute('SELECT samples FROM track_revisions WHERE track = ? AND revision = ?',
                         key).fetchone()
        if row is not None:
            original = build_revision(*key, track.kind, json.loads(row[0]))
            require(compare_revision_body(original, proposed), 'revision_conflict', 409)
            return original
        samples = [frame.sample for frame in proposed.frames]
        db.execute('INSERT INTO track_revisions VALUES (?, ?, ?)', (*key, json_text(samples)))
        return proposed


def read_revision(db, track, revision):
    key = (identifier(track), identifier(revision))
    row = db.execute('''
        SELECT t.kind, r.samples FROM track_revisions r JOIN tracks t ON t.name = r.track
        WHERE r.track = ? AND r.revision = ?
    ''', key).fetchone()
    require(row is not None, 'revision_not_found', 404)
    return build_revision(*key, row[0], json.loads(row[1]))
