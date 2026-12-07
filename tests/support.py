from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from demo import RunningServer, exchange, sample_data, seed_source
from listener.http import ListenerHandler, serve_listener
from release.http import serve_source
from review.http import serve_review


class Workshop(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory(prefix='tour-tests-')
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.source_db = root / 'source.db'
        self.listener_db = root / 'listener.db'
        self.review_db = root / 'review.db'
        self.source = self._run(serve_source(self.source_db))
        self.listener = self._run(serve_listener(self.listener_db))
        self.review = self._run(serve_review(self.review_db, self.source_db, self.listener_db))
        seed_source(self.source)

    def _run(self, server):
        running = RunningServer(server)
        self.addCleanup(running.stop)
        return running

    def reopen_source(self):
        self.source.stop()
        self.source = self._run(serve_source(self.source_db))

    def reopen_listener(self, *, loss=None, review_url=None):
        self.listener.stop()
        handler = ListenerHandler
        if loss is not None:
            class LostReplyHandler(ListenerHandler):
                def send_result(self, status, result):
                    if (self.command == 'POST' and self.path == '/play' and status == 200
                            and (result['session'], result['request']) == loss):
                        self.close_connection = True
                        return
                    super().send_result(status, result)
            handler = LostReplyHandler
        self.listener = self._run(serve_listener(self.listener_db, handler=handler,
                                                review_url=review_url))

    def reopen_review(self):
        self.review.stop()
        self.review = self._run(serve_review(self.review_db, self.source_db, self.listener_db))

    def reopen_review_on_port(self, port):
        self.review.stop()
        self.review = self._run(serve_review(self.review_db, self.source_db,
                                             self.listener_db, port=port))

    def api(self, server, route, body=None, *, status=200, error=None, **query):
        received, result = exchange(server, route, body, **query)
        self.assertEqual(received, status, f'{route}: {result}')
        if error is not None:
            self.assertEqual(result, {'error': error})
        return result

    def preview(self, chapter='A', draft='tour'):
        return self.api(self.source, 'preview', draft=draft, chapter=chapter)

    def replace_b_voice(self, head=90, tail=90):
        self.api(self.source, 'track', {'track': 'voice-B', 'revision': '2', 'kind': 'narration',
                                        'samples': [head, tail]})
        draft = sample_data()['draft']
        draft['chapters'][1]['narration']['revision'] = '2'
        return self.api(self.source, 'chapter', draft)

    def publish(self, request='old', order=None):
        if order is None:
            order = ['A', 'B']
        return self.api(self.source, 'publish', {'request': request, 'draft': 'tour', 'order': order})

    def install(self, issue):
        return self.api(self.listener, 'install', {'package': issue['package']})

    def control(self, action, session='visit', **values):
        return self.api(self.listener, 'control', {'action': action, 'session': session, **values})

    def start(self, session='visit'):
        return self.control('start', session)

    def position(self, session='visit'):
        return self.api(self.listener, 'session', session=session)

    def play(self, chapter, frame, request=None, session='visit', **check):
        if request is None:
            request = f'{chapter}-{frame}'
        return self.api(self.listener, 'play', {'session': session, 'request': request,
                                               'chapter': chapter, 'frame': frame}, **check)

    def play_read(self, request, session='visit', **check):
        return self.api(self.listener, 'play_read', session=session, request=request, **check)

    def spoken_prefix(self, session='visit'):
        plays = [self.play('A', frame, session=session) for frame in range(3)]
        self.assertEqual([entry['sample'] for entry in plays], [127, 120, 95])
        self.assertEqual(self.position(session)['gain'], 1)
        return plays

    def closeout(self, plays, closeout='shift', session='visit', **check):
        return self.api(self.review, 'closeout', {'closeout': closeout, 'session': session,
                                                 'plays': plays}, **check)

    def close_read(self, closeout='shift', **check):
        return self.api(self.review, 'close_read', closeout=closeout, **check)
