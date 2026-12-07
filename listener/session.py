from dataclasses import asdict, dataclass

from editor.mixing import INITIAL_GAIN_STEP
from listener.install import read_active_edition
from service import identifier, require


@dataclass(frozen=True)
class ListeningSession:
    session: str
    edition: str
    chapter: str
    frame: int
    gain: int
    narration_enabled: bool
    next_sequence: int

    def to_dict(self):
        return asdict(self)


def initialize_sessions(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS listening_sessions (
            session TEXT PRIMARY KEY, edition TEXT NOT NULL REFERENCES installed_editions(edition),
            chapter TEXT NOT NULL, frame INTEGER NOT NULL CHECK(frame >= 0),
            gain INTEGER NOT NULL CHECK(gain BETWEEN 1 AND 4),
            narration_enabled INTEGER NOT NULL CHECK(narration_enabled IN (0, 1)),
            next_sequence INTEGER NOT NULL CHECK(next_sequence >= 1)
        )
    ''')


def create_session(db, name):
    name = identifier(name)
    row = db.execute('SELECT 1 FROM listening_sessions WHERE session = ?', (name,)).fetchone()
    require(row is None, 'session_exists', 409)
    manifest = read_active_edition(db)['manifest']
    session = ListeningSession(name, manifest['edition'], manifest['order'][0], 0,
                               INITIAL_GAIN_STEP, True, 1)
    db.execute('INSERT INTO listening_sessions VALUES (?, ?, ?, ?, ?, ?, ?)',
               (name, session.edition, session.chapter, session.frame, session.gain,
                session.narration_enabled, session.next_sequence))
    return session


def read_session(db, name):
    name = identifier(name)
    row = db.execute('''
        SELECT edition, chapter, frame, gain, narration_enabled, next_sequence
        FROM listening_sessions WHERE session = ?
    ''', (name,)).fetchone()
    require(row is not None, 'session_not_found', 404)
    edition, chapter, frame, gain, enabled, sequence = row
    return ListeningSession(name, edition, chapter, frame, gain, bool(enabled), sequence)


def save_session(db, state):
    db.execute('''
        UPDATE listening_sessions SET chapter = ?, frame = ?, gain = ?,
        narration_enabled = ?, next_sequence = ? WHERE session = ?
    ''', (state.chapter, state.frame, state.gain, state.narration_enabled,
          state.next_sequence, state.session))
