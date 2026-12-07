from release.catalog import read_edition_frame_origin
from service import json_text, require


def resolve_play_origin(source_db, edition, play):
    origin = read_edition_frame_origin(source_db, edition, play.chapter, play.frame)
    require(json_text(play.origin) == json_text(origin), 'journal_origin_conflict', 409)
    return origin


def verify_submitted_origin(expected, submitted):
    require(json_text(submitted) == json_text(expected), 'origin_conflict', 409)
    return expected
