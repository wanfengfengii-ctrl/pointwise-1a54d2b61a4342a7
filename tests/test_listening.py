from http.client import RemoteDisconnected

from tests.support import Workshop


class TestListening(Workshop):
    def test_duck_and_recover(self):
        self.install(self.publish())
        self.source.stop()
        state = self.start()
        self.assertEqual((state['chapter'], state['frame'], state['gain'], state['narration_enabled']),
                         ('A', 0, 4, True))
        self.spoken_prefix()
        state = self.control('narration', enabled=False)
        self.assertEqual(state['gain'], 1)
        played = self.play('A', 3)
        self.assertEqual((played['sample'], played['sequence'], self.position()['gain']), (50, 4, 2))
        self.assertEqual(self.play_read('A-3'), played)
        self.play('A', 4, status=409, error='chapter_end')
        self.assertEqual(self.position()['gain'], 2)

    def test_silent_narration(self):
        self.replace_b_voice(0, None)
        self.install(self.publish('silent', ['B', 'A']))
        self.source.stop()
        self.start()
        present = self.play('B', 0)
        absent = self.play('B', 1)
        self.assertEqual([present['sample'], absent['sample']], [75, 100])
        self.assertEqual(present['origin']['narration'], {'track': 'voice-B', 'revision': '2', 'frame': 0})
        self.assertIsNone(absent['origin']['narration'])

    def test_stale_position(self):
        self.install(self.publish())
        self.start()
        state = self.control('select', chapter='B')
        self.play('A', 0, 'bad', status=409, error='stale_position')
        self.play_read('bad', status=404, error='play_receipt_not_found')
        self.assertEqual(self.position(), state)
        played = self.play('B', 0)
        self.assertEqual((played['chapter'], played['frame'], played['sequence'], played['sample']),
                         ('B', 0, 1, 127))

    def test_unknown_chapter_keeps_state(self):
        self.install(self.publish())
        self.start()
        before = self.position()
        self.api(self.listener, 'control', {'action': 'select', 'session': 'visit', 'chapter': 'Z'},
                 status=404, error='chapter_not_found')
        self.api(self.listener, 'control', {'action': 'narration', 'session': 'visit', 'enabled': 1},
                 status=400, error='invalid_narration_control')
        self.api(self.listener, 'control', {'action': 'select', 'session': 'missing', 'chapter': 'A'},
                 status=404, error='session_not_found')
        self.assertEqual(self.position(), before)

    def test_offline_cross_chapter(self):
        old = self.publish()
        self.replace_b_voice()
        new = self.publish('new')
        self.source.stop()
        for issue, wanted, revision in ((old, 95, '1'), (new, 115, '2')):
            with self.subTest(edition=issue['edition']):
                edition = issue['edition']
                self.install(issue)
                ordinary = f'{edition}-direct'
                self.start(ordinary)
                self.control('select', ordinary, chapter='B')
                self.assertEqual(self.play('B', 0, session=ordinary)['sample'], 127)
                for enabled, expected in [(True, wanted), (False, 50)]:
                    name = f'{edition}-{enabled}'
                    self.start(name)
                    plays = self.spoken_prefix(name)
                    self.control('select', name, chapter='B')
                    self.control('select', name, chapter='B')
                    self.control('narration', name, enabled=enabled)
                    self.play('A', 3, 'unplayed', session=name, status=409, error='stale_position')
                    self.play_read('unplayed', session=name, status=404, error='play_receipt_not_found')
                    played = self.play('B', 0, 'jump', session=name)
                    self.assertEqual(played['sample'], expected, 'OFFLINE_CHAPTER_SAMPLE')
                    self.assertEqual(played['sequence'], 4)
                    self.assertEqual(self.play_read('jump', session=name), played)
                    expected_origin = {
                        'edition': edition, 'chapter': 'B', 'frame': 0,
                        'bed': {'track': 'music', 'revision': '1', 'frame': 4},
                        'narration': {'track': 'voice-B', 'revision': revision, 'frame': 0},
                    }
                    self.assertEqual(played['origin'], expected_origin)
                    report = self.closeout([*plays, played], closeout=name, session=name)
                    self.assertEqual(report['edition'], edition)
                    self.assertEqual(report['plays'], [*plays, played])
                    self.assertEqual(self.close_read(name), report)

    def test_retry_after_restart(self):
        self.install(self.publish())
        self.source.stop()
        self.start()
        prefix = self.spoken_prefix()
        self.control('select', chapter='B')
        self.reopen_listener(loss=('visit', 'b-first'))
        with self.assertRaises(RemoteDisconnected):
            self.play('B', 0, 'b-first')
        self.reopen_listener()
        first = self.play_read('b-first')
        self.assertEqual((first['sample'], first['sequence']), (95, 4), 'OFFLINE_CHAPTER_SAMPLE')
        self.assertEqual(first['origin']['edition'], 'old')
        self.assertEqual(self.play('B', 0, 'b-first'), first)
        self.play('B', 1, 'b-first', status=409, error='play_request_conflict')
        self.control('narration', enabled=False)
        second = self.play('B', 1, 'b-second')
        self.assertEqual((second['sample'], second['sequence']), (50, 5))
        self.assertEqual(self.closeout([*prefix, first, second])['plays'], [*prefix, first, second])

    def test_muted_replay(self):
        self.install(self.publish())
        self.source.stop()
        self.start()
        self.spoken_prefix()
        self.control('select', chapter='B')
        self.control('narration', enabled=False)
        self.reopen_listener(loss=('visit', 'muted'))
        with self.assertRaises(RemoteDisconnected):
            self.play('B', 0, 'muted')
        self.reopen_listener()
        original = self.play_read('muted')
        self.assertEqual((original['sample'], original['sequence']), (50, 4))
        self.assertEqual(self.play('B', 0, 'muted'), original)
        self.assertEqual(self.position()['gain'], 2)
        self.play('B', 1, 'muted', status=409, error='play_request_conflict')
        following = self.play('B', 1, 'another')
        self.assertEqual((following['sample'], following['sequence']), (75, 5))

    def test_reinitialize_existing(self):
        self.install(self.publish())
        self.start()
        original = self.play('A', 0)
        self.control('narration', enabled=False)
        before = self.position()
        self.reopen_listener()
        self.assertEqual(self.position(), before)
        self.assertEqual(self.play_read('A-0'), original)
        self.assertEqual(self.start('new-visitor')['edition'], 'old')
        self.assertEqual(self.play('A', 1)['sample'], 100)
