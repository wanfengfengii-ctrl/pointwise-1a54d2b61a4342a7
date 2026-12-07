from dataclasses import asdict, dataclass
import json

from service import json_text


@dataclass(frozen=True)
class PlaybackReceipt:
    session: str
    request: str
    chapter: str
    frame: int
    sequence: int
    sample: int
    origin: dict

    def to_dict(self):
        return asdict(self)


def _ensure_column(db, table, column, declaration):
    columns = {row[1] for row in db.execute(f'PRAGMA table_info({table})')}
    if column not in columns:
        db.execute(f'ALTER TABLE {table} ADD COLUMN {column} {declaration}')


def initialize_journal(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS playback_journal (
            session TEXT NOT NULL REFERENCES listening_sessions(session), request TEXT NOT NULL,
            sequence INTEGER NOT NULL, parameters TEXT NOT NULL, body TEXT NOT NULL,
            intent TEXT,
            PRIMARY KEY(session, request), UNIQUE(session, sequence)
        )
    ''')
    _ensure_column(db, 'playback_journal', 'intent', 'TEXT')


def find_play_receipt(db, session, request):
    row = db.execute('''
        SELECT parameters, body FROM playback_journal WHERE session = ? AND request = ?
    ''', (session, request)).fetchone()
    if row is None:
        return None
    return json.loads(row[0]), PlaybackReceipt(**json.loads(row[1]))


def append_play_receipt(db, parameters, receipt, intent=None):
    db.execute('INSERT INTO playback_journal VALUES (?, ?, ?, ?, ?, ?)',
               (receipt.session, receipt.request, receipt.sequence,
                json_text(parameters), json_text(receipt.to_dict()), intent))


def read_play_rows(db, session):
    """Return the ordered actual-play rows as (receipt, credential intent)."""
    rows = db.execute('''
        SELECT body, intent FROM playback_journal WHERE session = ? ORDER BY sequence
    ''', (session,))
    return [(PlaybackReceipt(**json.loads(body)), intent) for body, intent in rows]


def read_play_sequence(db, session):
    return tuple(receipt for receipt, _intent in read_play_rows(db, session))
