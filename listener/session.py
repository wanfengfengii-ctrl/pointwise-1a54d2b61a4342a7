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
    offload: bool = False
    settings_epoch: int = 0

    def to_dict(self):
        # The wire contract keeps the original seven session fields; the
        # clearance mode and settings epoch are internal bookkeeping.
        return {
            'session': self.session,
            'edition': self.edition,
            'chapter': self.chapter,
            'frame': self.frame,
            'gain': self.gain,
            'narration_enabled': self.narration_enabled,
            'next_sequence': self.next_sequence,
        }


def _ensure_column(db, table, column, declaration):
    columns = {row[1] for row in db.execute(f'PRAGMA table_info({table})')}
    if column not in columns:
        db.execute(f'ALTER TABLE {table} ADD COLUMN {column} {declaration}')


def initialize_sessions(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS listening_sessions (
            session TEXT PRIMARY KEY, edition TEXT NOT NULL REFERENCES installed_editions(edition),
            chapter TEXT NOT NULL, frame INTEGER NOT NULL CHECK(frame >= 0),
            gain INTEGER NOT NULL CHECK(gain BETWEEN 1 AND 4),
            narration_enabled INTEGER NOT NULL CHECK(narration_enabled IN (0, 1)),
            next_sequence INTEGER NOT NULL CHECK(next_sequence >= 1),
            offload INTEGER NOT NULL DEFAULT 0 CHECK(offload IN (0, 1)),
            settings_epoch INTEGER NOT NULL DEFAULT 0
        )
    ''')
    _ensure_column(db, 'listening_sessions', 'offload',
                   'INTEGER NOT NULL DEFAULT 0 CHECK(offload IN (0, 1))')
    _ensure_column(db, 'listening_sessions', 'settings_epoch',
                   'INTEGER NOT NULL DEFAULT 0')


def create_session(db, name, offload=False):
    name = identifier(name)
    require(type(offload) is bool, 'invalid_offload_control')
    row = db.execute('SELECT 1 FROM listening_sessions WHERE session = ?', (name,)).fetchone()
    require(row is None, 'session_exists', 409)
    manifest = read_active_edition(db)['manifest']
    session = ListeningSession(name, manifest['edition'], manifest['order'][0], 0,
                               INITIAL_GAIN_STEP, True, 1, offload, 0)
    db.execute('''
        INSERT INTO listening_sessions
            (session, edition, chapter, frame, gain, narration_enabled, next_sequence,
             offload, settings_epoch)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (name, session.edition, session.chapter, session.frame, session.gain,
          int(session.narration_enabled), session.next_sequence,
          int(session.offload), session.settings_epoch))
    return session


def read_session(db, name):
    name = identifier(name)
    row = db.execute('''
        SELECT edition, chapter, frame, gain, narration_enabled, next_sequence,
               offload, settings_epoch
        FROM listening_sessions WHERE session = ?
    ''', (name,)).fetchone()
    require(row is not None, 'session_not_found', 404)
    edition, chapter, frame, gain, enabled, sequence, offload, epoch = row
    return ListeningSession(name, edition, chapter, frame, gain, bool(enabled), sequence,
                            bool(offload), epoch)


def save_session(db, state):
    db.execute('''
        UPDATE listening_sessions SET chapter = ?, frame = ?, gain = ?,
        narration_enabled = ?, next_sequence = ?, settings_epoch = ?
        WHERE session = ?
    ''', (state.chapter, state.frame, state.gain,
          int(state.narration_enabled), state.next_sequence, state.settings_epoch,
          state.session))
