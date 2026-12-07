"""Review-office acceptance of one non-empty play prefix per listening
session, plus credential claims for receipts later cleared on the listener.
"""
from contextlib import closing
from dataclasses import dataclass
import json
import uuid

from listener.journal import PlaybackReceipt, read_play_rows
from listener.session import read_session
from service import Problem, atomic, connect, fields, identifier, json_text, require


def initialize_handoffs(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS handoff_records (
            session TEXT NOT NULL,
            handoff TEXT NOT NULL,
            edition TEXT NOT NULL,
            through INTEGER NOT NULL CHECK(through >= 1),
            proof TEXT NOT NULL,
            parameters TEXT NOT NULL,
            prefix TEXT NOT NULL,
            PRIMARY KEY (session, handoff),
            UNIQUE(session)
        )
    ''')


@dataclass(frozen=True)
class HandoffRecord:
    session: str
    handoff: str
    edition: str
    through: int
    proof: str
    parameters: dict
    prefix: tuple  # ((PlaybackReceipt, intent_or_None), ...)

    def response(self):
        return {'session': self.session, 'handoff': self.handoff,
                'edition': self.edition, 'through': self.through, 'proof': self.proof}


def _load_record(row):
    (session, handoff, edition, through, proof, parameters, prefix) = row
    entries = json.loads(prefix)
    stored = tuple(
        (PlaybackReceipt(**entry['receipt']), entry.get('intent'))
        for entry in entries
    )
    return HandoffRecord(session, handoff, edition, through, proof,
                         json.loads(parameters), stored)


def read_handoff_record(db, session):
    row = db.execute('''
        SELECT session, handoff, edition, through, proof, parameters, prefix
        FROM handoff_records WHERE session = ?
    ''', (identifier(session),)).fetchone()
    return None if row is None else _load_record(row)


def create_handoff(db, listener_path, data):
    fields(data, 'session', 'handoff', 'through')
    session = identifier(data['session'])
    handoff = identifier(data['handoff'])
    through = data['through']
    require(type(through) is int and not isinstance(through, bool) and through >= 1,
            'invalid_through', 400)
    parameters = {'session': session, 'handoff': handoff, 'through': through}

    with atomic(db):
        same_key = db.execute('''
            SELECT session, handoff, edition, through, proof, parameters, prefix
            FROM handoff_records WHERE session = ? AND handoff = ?
        ''', (session, handoff)).fetchone()
        if same_key is not None:
            record = _load_record(same_key)
            require(record.parameters == parameters, 'handoff_request_conflict', 409)
            return record.response()

        other = db.execute('''
            SELECT handoff FROM handoff_records WHERE session = ?
        ''', (session,)).fetchone()
        require(other is None, 'handoff_session_exists', 409)

        with closing(connect(listener_path, readonly=True)) as listener:
            state = read_session(listener, session)
            rows = read_play_rows(listener, session)

        require(state.offload, 'handoff_mode_required', 409)
        require(len(rows) >= through, 'handoff_prefix_out_of_range', 409)
        prefix = rows[:through]
        for index, (receipt, _intent) in enumerate(prefix, start=1):
            require(receipt.sequence == index, 'handoff_prefix_gap', 409)

        proof = 'hproof-' + uuid.uuid4().hex
        stored_prefix = [{'receipt': receipt.to_dict(), 'intent': intent}
                         for receipt, intent in prefix]
        db.execute('''
            INSERT INTO handoff_records
                (session, handoff, edition, through, proof, parameters, prefix)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (session, handoff, state.edition, through, proof,
              json_text(parameters), json_text(stored_prefix)))
        return {'session': session, 'handoff': handoff, 'edition': state.edition,
                'through': through, 'proof': proof}


def claim_handoff_receipt(db, session, intent):
    record = read_handoff_record(db, session)
    require(record is not None, 'claim_receipt_not_found', 404)
    credential = identifier(intent)
    for receipt, stored_intent in record.prefix:
        if stored_intent == credential:
            return receipt.to_dict()
    raise Problem(404, 'claim_receipt_not_found')
