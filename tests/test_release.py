from copy import deepcopy

from demo import scenario
from tests.support import Workshop


class TestRelease(Workshop):
    def test_frozen_edition(self):
        old = self.publish()
        self.install(old)
        self.start('original')
        self.replace_b_voice()
        new = self.publish('new', ['B', 'A'])
        self.install(new)
        self.assertEqual(self.start('latest')['chapter'], 'B')
        self.assertEqual(self.start('next')['edition'], 'new')
        self.assertEqual(self.position('original')['edition'], 'old')
        read = self.api(self.source, 'edition', edition='old')
        self.assertEqual(read, old['package'])
        self.install({'package': read})
        self.assertEqual(self.start()['edition'], 'old')
        self.control('select', chapter='B')
        played = self.play('B', 0)
        self.assertEqual(played['origin']['narration'], {'track': 'voice-B', 'revision': '1', 'frame': 0})
        self.assertEqual(played['sample'], 127)

    def test_publish_retry_and_reinitialize_catalog(self):
        original = self.publish()
        self.replace_b_voice()
        updated = self.publish('new')
        self.reopen_source()
        self.assertEqual(self.publish(), original)
        self.assertEqual(self.api(self.source, 'edition', edition='old'), original['package'])
        self.assertEqual(self.api(self.source, 'edition', edition='new'), updated['package'])
        self.api(self.source, 'publish', {'request': 'old', 'draft': 'tour', 'order': ['B', 'A']},
                 status=409, error='publish_request_conflict')
        self.api(self.source, 'publish', {'request': 'never', 'draft': 'tour', 'order': ['A']},
                 status=400, error='publish_chapter_mismatch')
        self.api(self.source, 'edition', edition='never', status=404, error='edition_not_found')
        self.assertEqual(self.publish('never')['edition'], 'never')

    def test_preview_collision(self):
        old = self.publish()
        self.replace_b_voice()
        new = self.publish('new')
        frames = [issue['package']['chapters']['B'][0] for issue in (old, new)]
        self.assertEqual([frame['preview'] for frame in frames], [127, 127])
        self.assertEqual([(frame['bed'], frame['narration']) for frame in frames], [(100, 70), (100, 90)])
        actual_samples = []
        self.source.stop()
        for issue in (old, new):
            self.install(issue)
            name = issue['edition']
            self.start(name)
            self.spoken_prefix(name)
            self.control('select', name, chapter='B')
            actual_samples.append(self.play('B', 0, session=name)['sample'])
        self.assertEqual(actual_samples, [95, 115], 'OFFLINE_CHAPTER_SAMPLE')
        scenario('N3.preview_collision', {'bed': 100, 'narration': [70, 90]}, [127, 127],
                 [frame['preview'] for frame in frames], [95, 115], actual_samples,
                 ['release/package.py', 'listener/install.py', 'listener/playback.py'],
                 'The three prior spoken frames reach one quarter bed gain. Add each voice to 25.')

    def test_bad_install(self):
        self.install(self.publish())
        candidate = self.publish('candidate')['package']
        del candidate['chapters']['A'][1]
        self.api(self.listener, 'install', {'package': candidate}, status=400, error='frame_coverage_mismatch')
        self.assertEqual(self.start()['edition'], 'old')
        self.assertEqual(self.play('A', 0)['sample'], 127)

    def test_install_origin_mismatch(self):
        self.install(self.publish())
        candidate = self.publish('candidate')['package']
        candidate['chapters']['B'][0]['origin']['bed']['frame'] = 1
        self.api(self.listener, 'install', {'package': candidate}, status=400, error='manifest_coverage_mismatch')
        candidate['manifest']['origins']['B'][0]['bed']['frame'] = 1
        self.api(self.listener, 'install', {'package': candidate}, status=400, error='inconsistent_source_span')
        self.assertEqual(self.start()['edition'], 'old')

    def test_install_edition_body_conflict(self):
        original = self.publish()
        self.assertEqual(self.install(original), self.install(original))
        candidate = deepcopy(original['package'])
        candidate['chapters']['B'][0]['bed'] = 101
        self.api(self.listener, 'install', {'package': candidate}, status=409, error='installed_edition_conflict')
        self.start()
        self.control('select', chapter='B')
        self.control('narration', enabled=False)
        self.assertEqual(self.play('B', 0)['sample'], 100)
