"""Play credentials (intents) and the retained custody boundaries.

A credential is issued by ``POST /play-intent`` against the session's current
settings epoch.  Pending credentials whose epoch has moved are disqualified;
credentials belonging to a cleared prefix are deleted together with the
journal rows so the station keeps no per-entry numbers, parameters or
receipts.  Only the original handoff receipt (the custody boundary) survives
a successful clearance.
"""
from dataclasses import dataclass
import json
import uuid

from service import Problem, fields, frame_number, identifier, json_text


INTENT_PENDING = 'pending'
INTENT_PLAYED = 'played'
INTENT_DISQUALIFIED = 'disqualified'


def initialize_credentials(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS play_intents (
            intent TEXT PRIMARY KEY,
            session TEXT NOT NULL,
            request TEXT NOT NULL,
            chapter TEXT NOT NULL,
            frame INTEGER NOT NULL,
            epoch INTEGER NOT NULL,
            status TEXT NOT NULL,
            sequence INTEGER
        )
    ''')
    db.execute('''
        CREATE TABLE IF NOT EXISTS offload_boundaries (
            session TEXT NOT NULL,
            handoff TEXT NOT NULL,
            edition TEXT NOT NULL,
            through INTEGER NOT NULL CHECK(through >= 1),
            proof TEXT NOT NULL,
            receipt TEXT NOT NULL,
            PRIMARY KEY (session, handoff)
        )
    ''')


@dataclass(frozen=True)
class IntentRecord:
    intent: str
    session: str
    request: str
    chapter: str
    frame: int
    epoch: int
    status: str
    sequence: int | None


def issue_intent(db, data, state):
    fields(data, 'session', 'request', 'chapter', 'frame')
    session = identifier(data['session'])
    request = identifier(data['request'])
    chapter = identifier(data['chapter'])
    frame = frame_number(data['frame'])
    # The endpoint is only meaningful in clearance mode; the session is
    # supplied by the caller after it has been loaded and checked.
    if not state.offload:
        raise Problem(409, 'offload_mode_required')
    value = 'intent-' + uuid.uuid4().hex
    db.execute('''
        INSERT INTO play_intents
            (intent, session, request, chapter, frame, epoch, status, sequence)
        VALUES (?, ?, ?, ?, ?, ?, ?, NULL)
    ''', (value, session, request, chapter, frame, state.settings_epoch, INTENT_PENDING))
    return {'intent': value}


def find_intent(db, intent):
    row = db.execute('''
        SELECT intent, session, request, chapter, frame, epoch, status, sequence
        FROM play_intents WHERE intent = ?
    ''', (identifier(intent),)).fetchone()
    if row is None:
        return None
    return IntentRecord(*row)


def mark_intent_played(db, intent, sequence):
    db.execute('UPDATE play_intents SET status = ?, sequence = ? WHERE intent = ?',
                (INTENT_PLAYED, sequence, intent))


def mark_intent_disqualified(db, intent):
    db.execute("UPDATE play_intents SET status = ? WHERE intent = ?",
               (INTENT_DISQUALIFIED, intent))


def delete_cleared_segment(db, session, through):
    """Erase every per-entry record of the accepted prefix (sequences <= through)."""
    db.execute('DELETE FROM playback_journal WHERE session = ? AND sequence <= ?',
               (session, through))
    db.execute('''
        DELETE FROM play_intents
        WHERE session = ? AND sequence IS NOT NULL AND sequence <= ?
    ''', (session, through))


def store_boundary(db, receipt):
    db.execute('''
        INSERT INTO offload_boundaries
            (session, handoff, edition, through, proof, receipt)
        VALUES (?, ?, ?, ?, ?, ?)
    ''', (receipt['session'], receipt['handoff'], receipt['edition'],
          receipt['through'], receipt['proof'], json_text(receipt)))


def read_boundary(db, session, handoff):
    row = db.execute('''
        SELECT receipt FROM offload_boundaries WHERE session = ? AND handoff = ?
    ''', (identifier(session), identifier(handoff))).fetchone()
    return None if row is None else json.loads(row[0])
