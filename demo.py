from contextlib import ExitStack
from http.client import HTTPConnection
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.parse import urlencode

from listener.http import serve_listener
from release.http import serve_source
from review.http import serve_review


class RunningServer:
    def __init__(self, server):
        self.server = server
        self.port = server.server_port
        self.thread = Thread(target=server.serve_forever, kwargs={'poll_interval': 0.02})
        self.thread.start()

    def stop(self):
        if self.thread.is_alive():
            self.server.shutdown()
            self.thread.join()
        self.server.server_close()


def exchange(server, route, body=None, **query):
    path = '/' + route
    if query:
        path += '?' + urlencode(query)
    client = HTTPConnection('127.0.0.1', server.port, timeout=5)
    try:
        if body is None:
            client.request('GET', path)
        else:
            payload = json.dumps(body, allow_nan=False).encode('utf-8')
            client.request('POST', path, payload, {'Content-Type': 'application/json'})
        response = client.getresponse()
        return response.status, json.loads(response.read())
    finally:
        client.close()


def call(server, route, body=None, **query):
    status, result = exchange(server, route, body, **query)
    if status != 200:
        raise RuntimeError(f'{route} returned HTTP {status}: {result}')
    return result


def sample_data():
    return json.loads(Path(__file__).with_name('sample.json').read_text(encoding='utf-8'))


def seed_source(source):
    sample = sample_data()
    for track in sample['tracks']:
        call(source, 'track', track)
    return call(source, 'chapter', sample['draft'])


def scenario(case_id, inputs, expected, actual, downstream_expected, downstream_actual, paths, oracle):
    record = {'case_id': case_id, 'input': inputs, 'expected': expected, 'actual': actual,
              'downstream_expected': downstream_expected, 'downstream_actual': downstream_actual,
              'code_paths': paths, 'oracle': oracle}
    print('POINTWISE_SCENARIO ' + json.dumps(record, ensure_ascii=True, sort_keys=True), flush=True)


def main():
    with TemporaryDirectory(prefix='tour-demo-') as directory, ExitStack() as stack:
        root = Path(directory)
        source_db, listener_db, review_db = (root / name for name in ('source.db', 'listener.db', 'review.db'))
        source = RunningServer(serve_source(source_db))
        stack.callback(source.stop)
        listener = RunningServer(serve_listener(listener_db))
        stack.callback(listener.stop)
        review = RunningServer(serve_review(review_db, source_db, listener_db))
        stack.callback(review.stop)

        draft = seed_source(source)
        preview = call(source, 'preview', draft=draft['draft'], chapter='B')['frames'][0]
        assert preview == {'frame': 0, 'sample': 127,
                           'bed_origin': {'track': 'music', 'revision': '1', 'frame': 4},
                           'narration_origin': {'track': 'voice-B', 'revision': '1', 'frame': 0}}
        issue = call(source, 'publish', {'request': 'demo-edition', 'draft': draft['draft'],
                                         'order': draft['order']})
        assert call(listener, 'install', {'package': issue['package']}) == {
            'edition': 'demo-edition', 'order': ['A', 'B']}
        source.stop()
        name = 'visitor'
        call(listener, 'control', {'action': 'start', 'session': name})
        plays = [call(listener, 'play', {'session': name, 'request': f'a{index}',
                                         'chapter': 'A', 'frame': index}) for index in range(3)]
        call(listener, 'control', {'action': 'select', 'session': name, 'chapter': 'B'})
        call(listener, 'control', {'action': 'narration', 'session': name, 'enabled': False})
        plays.append(call(listener, 'play', {'session': name, 'request': 'b0', 'chapter': 'B', 'frame': 0}))
        expected = [127, 120, 95, 50]
        observed = [entry['sample'] for entry in plays]
        assert observed == expected
        assert call(listener, 'play_read', session=name, request='b0') == plays[-1]
        report = call(review, 'closeout', {'closeout': 'shift-1', 'session': name, 'plays': plays})
        historical = call(review, 'close_read', closeout='shift-1')
        assert historical == report == {'closeout': 'shift-1', 'session': name,
                                        'edition': 'demo-edition', 'plays': plays}
        expected_origin = {'edition': 'demo-edition', 'chapter': 'B', 'frame': 0,
                           'bed': {'track': 'music', 'revision': '1', 'frame': 4},
                           'narration': {'track': 'voice-B', 'revision': '1', 'frame': 0}}
        assert historical['plays'][-1]['origin'] == expected_origin
        assert [entry['sequence'] for entry in historical['plays']] == [1, 2, 3, 4]
        scenario('N5', {'bed': 100, 'spoken_prefix': [70, 70, 70], 'muted_at': 'B/0'},
                 expected, observed, {'samples': expected, 'origin': expected_origin},
                 {'samples': [play['sample'] for play in historical['plays']],
                  'origin': historical['plays'][-1]['origin']},
                 ['editor/mixing.py', 'release/package.py', 'listener/playback.py', 'review/closeout.py'],
                 'Three spoken frames use bed contributions 75, 50 and 25. The muted frame recovers to 50.')


if __name__ == '__main__':
    main()
