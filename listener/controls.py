from dataclasses import replace

from listener.install import read_installed_chapter
from listener.session import create_session, read_session, save_session
from service import Problem, atomic, fields, identifier, require


def select_chapter(db, state, chapter):
    chapter = identifier(chapter)
    read_installed_chapter(db, state.edition, chapter)
    # Selecting a chapter always parks the head at its first frame; only an
    # actual head movement invalidates outstanding credentials.
    changed = state.chapter != chapter or state.frame != 0
    updated = replace(state, chapter=chapter, frame=0,
                      settings_epoch=state.settings_epoch + (1 if changed else 0))
    save_session(db, updated)
    return updated


def set_narration_enabled(db, state, enabled):
    require(type(enabled) is bool, 'invalid_narration_control')
    changed = state.narration_enabled != enabled
    updated = replace(state, narration_enabled=enabled,
                      settings_epoch=state.settings_epoch + (1 if changed else 0))
    save_session(db, updated)
    return updated


def apply_control(db, data):
    require(type(data) is dict, 'invalid_control')
    action = data.get('action')
    with atomic(db):
        if action == 'start':
            require('session' in data, 'invalid_fields')
            offload = data.get('offload', False)
            require(type(offload) is bool, 'invalid_offload_control')
            require(set(data) <= {'action', 'session', 'offload'}, 'invalid_fields')
            return create_session(db, data['session'], offload=offload)
        if action == 'select':
            fields(data, 'action', 'session', 'chapter')
            return select_chapter(db, read_session(db, data['session']), data['chapter'])
        if action == 'narration':
            fields(data, 'action', 'session', 'enabled')
            return set_narration_enabled(db, read_session(db, data['session']), data['enabled'])
        raise Problem(400, 'invalid_control')
