from dataclasses import replace

from editor.mixing import mix_frame
from listener.credentials import (find_intent, mark_intent_played,
                                 mark_intent_disqualified)
from listener.install import read_installed_frame
from listener.journal import PlaybackReceipt, append_play_receipt, find_play_receipt
from listener.review_link import ReviewLink, ReviewUnavailable
from listener.session import read_session, save_session
from service import Problem, atomic, frame_number, identifier, require

BASE_FIELDS = {'session', 'request', 'chapter', 'frame'}
ALLOWED_FIELDS = BASE_FIELDS | {'intent'}


def _ordinary_play(db, name, request, chapter, frame):
    """The original identity-checked playback path for ordinary sessions."""
    parameters = {'chapter': chapter, 'frame': frame}
    with atomic(db):
        existing = find_play_receipt(db, name, request)
        if existing is not None:
            stored_parameters, original_receipt = existing
            require(stored_parameters == parameters, 'play_request_conflict', 409)
            return original_receipt
        state = read_session(db, name)
        require((chapter, frame) == (state.chapter, state.frame), 'stale_position', 409)
        frozen = read_installed_frame(db, state.edition, chapter, frame)
        sample, gain = mix_frame(frozen['bed'], frozen['narration'],
                                 state.narration_enabled, state.gain)
        receipt = PlaybackReceipt(name, request, chapter, frame, state.next_sequence,
                                  sample, frozen['origin'])
        updated = replace(state, frame=state.frame + 1, gain=gain,
                         next_sequence=state.next_sequence + 1)
        save_session(db, updated)
        append_play_receipt(db, parameters, receipt)
        return receipt


def claim_cleared_receipt(review_url, session, intent_value):
    """Fetch the original receipt of a credential whose segment was cleared."""
    link = ReviewLink(review_url) if review_url else None
    if link is None:
        raise Problem(202, 'review_unavailable')
    try:
        status, payload = link.claim_receipt(session, intent_value)
    except ReviewUnavailable as exc:
        raise Problem(202, 'review_unavailable') from exc
    if status == 404:
        raise Problem(409, 'intent_not_recognized')
    require(status == 200 and type(payload) is dict, 'review_claim_failed', 409)
    try:
        receipt = PlaybackReceipt(**payload)
    except TypeError as exc:
        raise Problem(409, 'review_claim_failed') from exc
    require(receipt.session == session, 'intent_session_conflict', 409)
    return receipt


def _offload_play(db, state, name, request, chapter, frame, intent_value, review_url):
    require(type(intent_value) is str and bool(intent_value), 'intent_required', 409)
    record = find_intent(db, intent_value)
    if record is None:
        # The credential row was erased with its cleared segment; the review
        # office is the only authority that still holds the original receipt.
        claimed = claim_cleared_receipt(review_url, name, intent_value)
        require((claimed.request, claimed.chapter, claimed.frame)
                == (request, chapter, frame), 'play_request_conflict', 409)
        return claimed

    with atomic(db):
        record = find_intent(db, intent_value)
        require(record is not None, 'intent_not_recognized', 409)
        require(record.session == name, 'intent_session_conflict', 409)
        submitted = (request, chapter, frame)
        bound = (record.request, record.chapter, record.frame)
        require(bound == submitted, 'intent_parameter_conflict', 409)

        if record.status == 'played':
            existing = find_play_receipt(db, name, request)
            require(existing is not None, 'intent_receipt_unavailable', 202)
            stored_parameters, original_receipt = existing
            require(stored_parameters == {'chapter': chapter, 'frame': frame},
                    'play_request_conflict', 409)
            return original_receipt

        state = read_session(db, name)
        if record.status == 'disqualified' or record.epoch != state.settings_epoch:
            # A head or narration change actually happened after issuance;
            # returning to the same settings never revives the credential.
            mark_intent_disqualified(db, intent_value)
            raise Problem(409, 'intent_disqualified')

        require((chapter, frame) == (state.chapter, state.frame), 'stale_position', 409)
        # The request identity still guards against a reused request number.
        existing = find_play_receipt(db, name, request)
        if existing is not None:
            stored_parameters, original_receipt = existing
            require(stored_parameters == {'chapter': chapter, 'frame': frame},
                    'play_request_conflict', 409)
            return original_receipt

        frozen = read_installed_frame(db, state.edition, chapter, frame)
        sample, gain = mix_frame(frozen['bed'], frozen['narration'],
                                 state.narration_enabled, state.gain)
        receipt = PlaybackReceipt(name, request, chapter, frame, state.next_sequence,
                                  sample, frozen['origin'])
        # The playback itself moves the read head, but credential validity is
        # judged against control epochs; the advance is committed here.
        updated = replace(state, frame=state.frame + 1, gain=gain,
                          next_sequence=state.next_sequence + 1)
        save_session(db, updated)
        append_play_receipt(db, {'chapter': chapter, 'frame': frame}, receipt,
                            intent=intent_value)
        mark_intent_played(db, intent_value, receipt.sequence)
        return receipt


def play_frame(db, data, review_url=None):
    require(type(data) is dict, 'invalid_fields')
    keys = set(data)
    require(BASE_FIELDS <= keys <= ALLOWED_FIELDS, 'invalid_fields')
    session = identifier(data['session'])
    request = identifier(data['request'])
    chapter = identifier(data['chapter'])
    frame = frame_number(data['frame'])
    intent_value = data.get('intent')
    if 'intent' in data:
        require(type(intent_value) is str and bool(intent_value), 'invalid_identifier')

    state = read_session(db, session)
    if not state.offload:
        # Ordinary sessions keep the exact four-field interface.
        require('intent' not in data, 'invalid_fields')
        return _ordinary_play(db, session, request, chapter, frame)
    return _offload_play(db, state, session, request, chapter, frame,
                         intent_value, review_url)


def read_playback_receipt(db, session, request):
    existing = find_play_receipt(db, identifier(session), identifier(request))
    require(existing is not None, 'play_receipt_not_found', 404)
    return existing[1]


def read_play_intent(db, review_url, session, intent_value):
    name = identifier(session)
    credential = identifier(intent_value)
    state = read_session(db, name)
    require(state.offload, 'offload_mode_required', 409)
    record = find_intent(db, credential)
    if record is not None:
        require(record.session == name, 'intent_session_conflict', 409)
        if record.status == 'played':
            existing = find_play_receipt(db, name, record.request)
            if existing is not None:
                return existing[1]
        # A pending or disqualified credential has no original first receipt.
        raise Problem(404, 'play_receipt_not_found')
    return claim_cleared_receipt(review_url, name, credential)
