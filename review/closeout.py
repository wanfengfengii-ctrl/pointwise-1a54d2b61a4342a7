from contextlib import closing
from dataclasses import asdict, dataclass

from review.history import read_closed_report, read_closeout_request, store_closed_report
from review.intake import match_play_sequence, read_handoff_snapshot
from review.provenance import resolve_play_origin, verify_submitted_origin
from service import atomic, connect, fields, identifier, json_text, require


@dataclass(frozen=True)
class ClosedListeningReport:
    closeout: str
    session: str
    edition: str
    plays: list[dict]

    def to_dict(self):
        return asdict(self)


def close_listening_session(db, listener_path, source_path, data):
    fields(data, 'closeout', 'session', 'plays')
    closeout = identifier(data['closeout'])
    session = identifier(data['session'])
    parameters = {'session': session, 'plays': data['plays']}
    with atomic(db):
        original = read_closeout_request(db, closeout)
        if original is not None:
            require(json_text(original) == json_text(parameters), 'closeout_request_conflict', 409)
            return read_closed_report(db, closeout)
        with closing(connect(listener_path, readonly=True)) as listener:
            snapshot = read_handoff_snapshot(listener, session)
        matches = match_play_sequence(snapshot, parameters['plays'])
        verified = []
        if matches:
            with closing(connect(source_path, readonly=True)) as source:
                for actual, claimed_origin in matches:
                    origin = resolve_play_origin(source, snapshot.edition, actual)
                    entry = actual.to_dict()
                    entry['origin'] = verify_submitted_origin(origin, claimed_origin)
                    verified.append(entry)
        report = ClosedListeningReport(closeout, session, snapshot.edition, verified).to_dict()
        store_closed_report(db, closeout, parameters, report)
        return report
