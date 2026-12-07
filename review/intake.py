from dataclasses import dataclass

from listener.journal import PlaybackReceipt, read_play_sequence
from listener.session import read_session
from service import atomic, json_text, require


@dataclass(frozen=True)
class HandoffSnapshot:
    session: str
    edition: str
    plays: tuple[PlaybackReceipt, ...]


def read_handoff_snapshot(db, name):
    with atomic(db, write=False):
        state = read_session(db, name)
        plays = read_play_sequence(db, name)
    return HandoffSnapshot(name, state.edition, plays)


def match_play_sequence(snapshot, submitted):
    require(type(submitted) is list and len(submitted) == len(snapshot.plays), 'sequence_conflict', 409)
    matches = []
    for actual, claimed in zip(snapshot.plays, submitted, strict=True):
        body = actual.to_dict()
        require(type(claimed) is dict and claimed.keys() == body.keys(), 'sequence_conflict', 409)
        body.pop('origin')
        observed = {key: claimed[key] for key in body}
        require(json_text(observed) == json_text(body), 'sequence_conflict', 409)
        matches.append((actual, claimed['origin']))
    return matches
