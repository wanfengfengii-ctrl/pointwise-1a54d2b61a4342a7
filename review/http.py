from review.closeout import close_listening_session
from review.history import initialize_history, read_closed_report
from review.handoffs import (claim_handoff_receipt, create_handoff,
                             initialize_handoffs)
from service import JsonHandler, JsonServer, Problem, fields, initialize, run_server


class ReviewHandler(JsonHandler):
    def route(self, db, method, path, data):
        if method == 'POST':
            if path == '/closeout':
                return close_listening_session(db, self.server.listener_db,
                                               self.server.source_db, data)
            if path == '/handoff':
                return create_handoff(db, self.server.listener_db, data)
        else:
            if path == '/close_read':
                fields(data, 'closeout')
                return read_closed_report(db, data['closeout'])
            if path == '/play_claim':
                fields(data, 'session', 'intent')
                return claim_handoff_receipt(db, data['session'], data['intent'])
        raise Problem(404, 'route_not_found')


def serve_review(db_path, source_db, listener_db, port=0):
    initialize(db_path, initialize_history, initialize_handoffs)
    server = JsonServer(db_path, port, ReviewHandler)
    server.source_db = source_db
    server.listener_db = listener_db
    return server


if __name__ == '__main__':
    run_server(serve_review, 8103, review=True)
