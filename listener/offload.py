"""Clear an accepted prefix on the listener after verifying the review
office's original handoff receipt over HTTP.
"""
from service import Problem, atomic, fields, identifier, json_text, require
from listener.credentials import (delete_cleared_segment, read_boundary,
                                  store_boundary)
from listener.journal import read_play_rows
from listener.review_link import ReviewLink, ReviewUnavailable
from listener.session import read_session

RECEIPT_FIELDS = {'session', 'handoff', 'edition', 'through', 'proof'}


def normalize_receipt(value):
    require(type(value) is dict, 'invalid_handoff_receipt', 400)
    fields(value, *sorted(RECEIPT_FIELDS), code='invalid_handoff_receipt')
    receipt = {
        'session': identifier(value['session']),
        'handoff': identifier(value['handoff']),
        'edition': identifier(value['edition']),
        'proof': identifier(value['proof']),
    }
    through = value['through']
    require(type(through) is int and not isinstance(through, bool) and through >= 1,
            'invalid_handoff_receipt', 400)
    receipt['through'] = through
    return receipt


def verify_with_review(review_url, receipt):
    link = ReviewLink(review_url) if review_url else None
    if link is None:
        raise Problem(202, 'review_unavailable')
    try:
        status, payload = link.handoff_receipt(
            receipt['session'], receipt['handoff'], receipt['through'])
    except ReviewUnavailable as exc:
        raise Problem(202, 'review_unavailable') from exc
    if status != 200:
        code = payload.get('error') if type(payload) is dict else None
        raise Problem(status if type(status) is int and 400 <= status < 600 else 409,
                      code or 'handoff_verification_failed')
    require(type(payload) is dict, 'handoff_verification_failed', 409)
    return payload


def offload_segment(db, review_url, data):
    require(type(data) is dict, 'invalid_fields')
    fields(data, 'session', 'handoff', 'receipt')
    session = identifier(data['session'])
    handoff = identifier(data['handoff'])
    receipt = normalize_receipt(data['receipt'])
    require(receipt['session'] == session and receipt['handoff'] == handoff,
            'offload_receipt_cross_session', 409)

    state = read_session(db, session)
    require(state.offload, 'offload_mode_required', 409)
    require(receipt['edition'] == state.edition, 'offload_edition_conflict', 409)

    # Already cleared (possibly after a lost reply or a restart): the retained
    # boundary is the original handoff receipt and can be re-claimed offline.
    existing = read_boundary(db, session, handoff)
    if existing is not None:
        require(json_text(existing) == json_text(receipt), 'offload_receipt_conflict', 409)
        return existing

    verified = verify_with_review(review_url, receipt)
    require(json_text(verified) == json_text(receipt), 'offload_receipt_invalid', 409)

    with atomic(db):
        rows = read_play_rows(db, session)
        prefix_sequences = [played.sequence for played, _intent in rows
                            if played.sequence <= receipt['through']]
        require(prefix_sequences == list(range(1, receipt['through'] + 1)),
                'offload_prefix_missing', 409)
        delete_cleared_segment(db, session, receipt['through'])
        store_boundary(db, receipt)
    return receipt
