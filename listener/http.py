from listener.controls import apply_control
from listener.credentials import initialize_credentials, issue_intent
from listener.install import initialize_installations, install_edition
from listener.journal import initialize_journal
from listener.offload import offload_segment
from listener.playback import play_frame, read_play_intent, read_playback_receipt
from listener.session import initialize_sessions, read_session
from service import JsonHandler, JsonServer, Problem, fields, initialize


class ListenerHandler(JsonHandler):
    def route(self, db, method, path, data):
        review_url = getattr(self.server, 'review_url', None)
        if method == 'POST':
            if path == '/install':
                fields(data, 'package')
                return install_edition(db, data['package'])
            if path == '/control':
                return apply_control(db, data).to_dict()
            if path == '/play-intent':
                fields(data, 'session', 'request', 'chapter', 'frame')
                state = read_session(db, data['session'])
                return issue_intent(db, data, state)
            if path == '/play':
                return play_frame(db, data, review_url).to_dict()
            if path == '/offload':
                return offload_segment(db, review_url, data)
        else:
            if path == '/session':
                fields(data, 'session')
                return read_session(db, data['session']).to_dict()
            if path == '/play_read':
                if 'intent' in data:
                    fields(data, 'session', 'intent')
                    return read_play_intent(db, review_url,
                                            data['session'], data['intent']).to_dict()
                fields(data, 'session', 'request')
                return read_playback_receipt(db, data['session'], data['request']).to_dict()
        raise Problem(404, 'route_not_found')


def serve_listener(db_path, port=0, *, handler=ListenerHandler, review_url=None):
    initialize(db_path, initialize_installations, initialize_sessions, initialize_journal,
               initialize_credentials)
    server = JsonServer(db_path, port, handler)
    server.review_url = review_url
    return server


if __name__ == '__main__':
    import argparse

    parser = argparse.ArgumentParser(description='Tour listener service')
    parser.add_argument('--db', required=True)
    parser.add_argument('--port', type=int, default=8102)
    parser.add_argument('--review-url', default=None,
                        help='review office root URL for clearance-mode verification')
    args = parser.parse_args()
    with serve_listener(args.db, args.port, review_url=args.review_url) as server:
        print(f'Listening at 127.0.0.1:{server.server_port}', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
