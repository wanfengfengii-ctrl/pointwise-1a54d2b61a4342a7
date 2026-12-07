import argparse
from contextlib import closing, contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sqlite3
from urllib.parse import parse_qsl, urlsplit


class Problem(Exception):
    def __init__(self, status, code):
        super().__init__(code)
        self.status = status
        self.code = code


def require(condition, code, status=400):
    if not condition:
        raise Problem(status, code)


def fields(value, *names, code='invalid_fields'):
    require(type(value) is dict and value.keys() == set(names), code)
    return value


def identifier(value):
    require(type(value) is str and bool(value), 'invalid_identifier')
    try:
        value.encode('utf-8')
    except UnicodeError as exc:
        raise Problem(400, 'invalid_identifier') from exc
    return value


def frame_number(value, code='invalid_frame'):
    require(type(value) is int and value >= 0, code)
    return value


def json_text(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def connect(path, *, readonly=False):
    if readonly:
        target = Path(path).resolve().as_uri() + '?mode=ro'
    else:
        target = path
    db = sqlite3.connect(target, uri=readonly, isolation_level=None, timeout=5)
    db.execute('PRAGMA foreign_keys = ON')
    return db


@contextmanager
def atomic(db, *, write=True):
    db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
    try:
        yield
        db.commit()
    except BaseException:
        db.rollback()
        raise


def initialize(path, *initializers):
    with closing(connect(path)) as db, atomic(db):
        for initializer in initializers:
            initializer(db)


def _reject_constant(value):
    raise ValueError(value)


def _unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError('duplicate JSON field')
    return result


class JsonHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def _payload(self):
        try:
            length = int(self.headers.get('Content-Length', '-1'))
            require(length >= 0, 'invalid_content_length')
            raw = self.rfile.read(length)
            require(len(raw) == length, 'incomplete_body')
            return json.loads(raw.decode('utf-8'), parse_constant=_reject_constant,
                              object_pairs_hook=_unique_object)
        except (ValueError, UnicodeError, RecursionError) as exc:
            raise Problem(400, 'invalid_json') from exc

    def _target(self):
        try:
            target = urlsplit(self.path)
            pairs = parse_qsl(target.query, keep_blank_values=True, strict_parsing=True,
                              errors='strict')
            query = _unique_object(pairs)
        except (ValueError, UnicodeError) as exc:
            raise Problem(400, 'invalid_query') from exc
        return target.path, query

    def _dispatch(self):
        try:
            path, query = self._target()
            if self.command == 'POST':
                require(not query, 'unexpected_query')
                data = self._payload()
            else:
                data = query
            with closing(connect(self.server.db_path)) as db:
                result = self.route(db, self.command, path, data)
        except Problem as exc:
            self.send_result(exc.status, {'error': exc.code})
        else:
            self.send_result(200, result)

    def do_GET(self):
        self._dispatch()

    def do_POST(self):
        self._dispatch()

    def send_result(self, status, result):
        payload = json_text(result).encode('utf-8')
        try:
            self.send_response(status)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True


class JsonServer(ThreadingHTTPServer):
    def __init__(self, db_path, port, handler):
        self.db_path = db_path
        super().__init__(('127.0.0.1', port), handler)


def run_server(factory, default_port, *, review=False):
    parser = argparse.ArgumentParser()
    parser.add_argument('--db', required=True)
    parser.add_argument('--port', type=int, default=default_port)
    if review:
        parser.add_argument('--source-db', required=True)
        parser.add_argument('--listener-db', required=True)
    args = parser.parse_args()
    options = vars(args)
    db_path = options.pop('db')
    with factory(db_path, **options) as server:
        print(f'Listening at 127.0.0.1:{server.server_port}', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
