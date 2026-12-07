from dataclasses import dataclass

from listener.journal import PlaybackReceipt, read_play_rows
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
        plays = tuple(receipt for receipt, _intent in read_play_rows(db, name))
    return HandoffSnapshot(name, state.edition, plays)


def match_play_sequence(actual_plays, submitted):
    """Match a submitted receipt array against the authoritative ordered flow."""
    require(type(submitted) is list and len(submitted) == len(actual_plays),
            'sequence_conflict', 409)
    matches = []
    for actual, claimed in zip(actual_plays, submitted, strict=True):
        body = actual.to_dict()
        require(type(claimed) is dict and claimed.keys() == body.keys(),
                'sequence_conflict', 409)
        body.pop('origin')
        observed = {key: claimed[key] for key in body}
        require(json_text(observed) == json_text(body), 'sequence_conflict', 409)
        matches.append((actual, claimed['origin']))
    return matches


def merge_ledger(listener_db, session, handoff_record):
    """Combine the review-office accepted prefix with the listener remainder.

    When the prefix is still held locally (handoff accepted but not yet
    cleared), the overlapping actual plays are compared and deduplicated by
    sequence: the same首播 must count exactly once.
    """
    with atomic(listener_db, write=False):
        state = read_session(listener_db, session)
        local_rows = read_play_rows(listener_db, session)

    if handoff_record is None:
        return state.edition, tuple(receipt for receipt, _intent in local_rows)

    require(handoff_record.edition == state.edition, 'handoff_edition_conflict', 409)
    merged = [receipt for receipt, _intent in handoff_record.prefix]
    prefix_by_sequence = {receipt.sequence: receipt for receipt in merged}
    for receipt, _intent in local_rows:
        if receipt.sequence <= handoff_record.through:
            overlap = prefix_by_sequence.get(receipt.sequence)
            require(overlap is not None
                    and json_text(overlap.to_dict()) == json_text(receipt.to_dict()),
                    'handoff_overlap_conflict', 409)
            continue
        merged.append(receipt)

    sequences = [receipt.sequence for receipt in merged]
    require(sequences == list(range(1, len(sequences) + 1)), 'ledger_sequence_conflict', 409)
    return state.edition, tuple(merged)
