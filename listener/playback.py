from dataclasses import replace

from editor.mixing import mix_frame
from listener.install import read_installed_frame
from listener.journal import PlaybackReceipt, append_play_receipt, find_play_receipt
from listener.session import read_session, save_session
from service import atomic, fields, frame_number, identifier, require


def play_frame(db, data):
    fields(data, 'session', 'request', 'chapter', 'frame')
    name = identifier(data['session'])
    request = identifier(data['request'])
    chapter = identifier(data['chapter'])
    frame = frame_number(data['frame'])
    parameters = {'chapter': chapter, 'frame': frame}
    with atomic(db):
        existing = find_play_receipt(db, name, request)
        if existing is not None:
            original, receipt = existing
            require(original == parameters, 'play_request_conflict', 409)
            return receipt
        state = read_session(db, name)
        require((chapter, frame) == (state.chapter, state.frame), 'stale_position', 409)
        frozen = read_installed_frame(db, state.edition, chapter, frame)
        sample, gain = mix_frame(frozen['bed'], frozen['narration'], state.narration_enabled, state.gain)
        receipt = PlaybackReceipt(name, request, chapter, frame, state.next_sequence, sample, frozen['origin'])
        updated = replace(state, frame=state.frame + 1, gain=gain,
                          next_sequence=state.next_sequence + 1)
        save_session(db, updated)
        append_play_receipt(db, parameters, receipt)
        return receipt


def read_playback_receipt(db, session, request):
    existing = find_play_receipt(db, identifier(session), identifier(request))
    require(existing is not None, 'play_receipt_not_found', 404)
    return existing[1]
