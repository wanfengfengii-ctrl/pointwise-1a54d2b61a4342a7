from dataclasses import replace

from listener.install import read_installed_chapter
from listener.session import create_session, read_session, save_session
from service import Problem, atomic, fields, identifier, require


def select_chapter(db, state, chapter):
    chapter = identifier(chapter)
    read_installed_chapter(db, state.edition, chapter)
    updated = replace(state, chapter=chapter, frame=0)
    save_session(db, updated)
    return updated


def set_narration_enabled(db, state, enabled):
    require(type(enabled) is bool, 'invalid_narration_control')
    updated = replace(state, narration_enabled=enabled)
    save_session(db, updated)
    return updated


def apply_control(db, data):
    require(type(data) is dict, 'invalid_control')
    action = data.get('action')
    with atomic(db):
        if action == 'start':
            fields(data, 'action', 'session')
            return create_session(db, data['session'])
        if action == 'select':
            fields(data, 'action', 'session', 'chapter')
            return select_chapter(db, read_session(db, data['session']), data['chapter'])
        if action == 'narration':
            fields(data, 'action', 'session', 'enabled')
            return set_narration_enabled(db, read_session(db, data['session']), data['enabled'])
        raise Problem(400, 'invalid_control')
