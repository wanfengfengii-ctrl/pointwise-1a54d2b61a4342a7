from assets.access import initialize_assets, read_revision, register_track
from editor.chapters import initialize_chapters, read_chapter_draft, save_chapter_draft
from editor.preview import preview_chapter
from release.catalog import initialize_catalog, read_edition
from release.edition import publish_edition
from release.receipts import initialize_publish_receipts
from service import JsonHandler, JsonServer, Problem, fields, initialize, run_server


class SourceHandler(JsonHandler):
    def route(self, db, method, path, data):
        if method == 'POST':
            if path == '/track':
                return register_track(db, data).to_dict()
            if path == '/chapter':
                return save_chapter_draft(db, data).to_dict()
            if path == '/publish':
                return publish_edition(db, data).to_dict()
        else:
            if path == '/track':
                fields(data, 'track', 'revision')
                return read_revision(db, data['track'], data['revision']).to_dict()
            if path == '/chapter':
                fields(data, 'draft')
                return read_chapter_draft(db, data['draft']).to_dict()
            if path == '/preview':
                fields(data, 'draft', 'chapter')
                return preview_chapter(db, data['draft'], data['chapter'])
            if path == '/edition':
                fields(data, 'edition')
                return read_edition(db, data['edition'])
        raise Problem(404, 'route_not_found')


def serve_source(db_path, port=0):
    initialize(db_path, initialize_assets, initialize_chapters, initialize_catalog,
               initialize_publish_receipts)
    return JsonServer(db_path, port, SourceHandler)


if __name__ == '__main__':
    run_server(serve_source, 8101)
