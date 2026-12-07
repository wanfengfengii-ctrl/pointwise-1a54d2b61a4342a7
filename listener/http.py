from listener.controls import apply_control
from listener.install import initialize_installations, install_edition
from listener.journal import initialize_journal
from listener.playback import play_frame, read_playback_receipt
from listener.session import initialize_sessions, read_session
from service import JsonHandler, JsonServer, Problem, fields, initialize, run_server


class ListenerHandler(JsonHandler):
    def route(self, db, method, path, data):
        if method == 'POST':
            if path == '/install':
                fields(data, 'package')
                return install_edition(db, data['package'])
            if path == '/control':
                return apply_control(db, data).to_dict()
            if path == '/play':
                return play_frame(db, data).to_dict()
        else:
            if path == '/session':
                fields(data, 'session')
                return read_session(db, data['session']).to_dict()
            if path == '/play_read':
                fields(data, 'session', 'request')
                return read_playback_receipt(db, data['session'], data['request']).to_dict()
        raise Problem(404, 'route_not_found')


def serve_listener(db_path, port=0, *, handler=ListenerHandler):
    initialize(db_path, initialize_installations, initialize_sessions, initialize_journal)
    return JsonServer(db_path, port, handler)


if __name__ == '__main__':
    run_server(serve_listener, 8102)
