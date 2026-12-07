from demo import sample_data, scenario
from tests.support import Workshop


class TestEditorial(Workshop):
    def test_preview(self):
        expected = {'frame': 0, 'sample': 127,
                    'bed_origin': {'track': 'music', 'revision': '1', 'frame': 4},
                    'narration_origin': {'track': 'voice-B', 'revision': '1', 'frame': 0}}
        actual = self.preview('B')['frames'][0]
        self.assertEqual(actual, expected)
        self.assertEqual(self.preview('B')['frames'][0], expected)
        issue = self.publish()
        frozen = issue['package']['chapters']['B'][0]
        self.assertEqual(frozen['preview'], 127)
        self.assertEqual(frozen['origin']['bed'], expected['bed_origin'])
        self.assertEqual(frozen['origin']['narration'], expected['narration_origin'])
        scenario('N1', {'bed': 100, 'narration': 70, 'entry_gain': 4}, expected, actual,
                 127, frozen['preview'], ['editor/preview.py', 'editor/mixing.py', 'release/package.py'],
                 'Three quarters of 100 plus 70 is 145 and clamps to 127.')

    def _sample_chapter(self, draft, bed, voice):
        length = len(bed)
        for kind, values in [('bed', bed), ('narration', voice)]:
            self.api(self.source, 'track', {'track': f'{draft}-{kind}', 'revision': '1',
                                           'kind': kind, 'samples': values})
        self.api(self.source, 'chapter', {'draft': draft, 'chapters': [
            {'chapter': 'X',
             'bed': {'track': f'{draft}-bed', 'revision': '1', 'start': 0, 'stop': length},
             'narration': {'track': f'{draft}-narration', 'revision': '1', 'start': 0, 'stop': length}}
        ]})
        return self.preview('X', draft)['frames']

    def test_zero_narration(self):
        frames = self._sample_chapter('zero', [100, 100, 100], [0, None, 0])
        self.assertEqual([frame['sample'] for frame in frames], [75, 100, 75])
        self.assertEqual(frames[0]['narration_origin'], {'track': 'zero-narration', 'revision': '1', 'frame': 0})
        self.assertIsNone(frames[1]['narration_origin'])
        self.assertEqual(frames[2]['narration_origin']['frame'], 2)

    def test_revision_replay(self):
        original = sample_data()['tracks'][0]
        stored = self.api(self.source, 'track', original)
        self.assertEqual(self.api(self.source, 'track', original), stored)
        changed = {**original, 'samples': [99]}
        self.api(self.source, 'track', changed, status=409, error='revision_conflict')
        wrong_kind = {**original, 'kind': 'narration', 'revision': '2'}
        self.api(self.source, 'track', wrong_kind, status=409, error='track_kind_conflict')
        self.assertEqual(self.api(self.source, 'track', track='music', revision='1'), stored)
        self.api(self.source, 'track', track='music', revision='2', status=404, error='revision_not_found')

    def test_arithmetic_edges(self):
        frames = self._sample_chapter('edges', [-101, -128, 127, 0, -1], [0, -128, 127, None, 0])
        self.assertEqual([frame['sample'] for frame in frames], [-75, -128, 127, 0, 0])

    def test_invalid_span(self):
        original = self.preview()
        draft = sample_data()['draft']
        draft['chapters'][0]['bed']['stop'] = 7
        self.api(self.source, 'chapter', draft, status=400, error='span_out_of_range')
        self.assertEqual(self.preview(), original)
        self.api(self.source, 'preview', draft='tour', chapter='Z', status=404, error='chapter_not_found')
        self.api(self.source, 'preview', draft='missing', chapter='A', status=404, error='draft_not_found')

    def test_invalid_samples_and_kind_mismatch(self):
        for invalid in (True, 128, -129, None, 3.5):
            with self.subTest(sample=invalid):
                self.api(self.source, 'track', {'track': 'bad', 'revision': '1', 'kind': 'bed',
                                               'samples': [invalid]}, status=400, error='invalid_sample')
        self.api(self.source, 'track', track='bad', revision='1', status=404, error='revision_not_found')
        draft = sample_data()['draft']
        draft['chapters'][0]['bed']['track'] = 'voice-A'
        self.api(self.source, 'chapter', draft, status=400, error='span_kind_mismatch')
        draft['chapters'][0]['bed']['track'] = 'missing'
        self.api(self.source, 'chapter', draft, status=404, error='revision_not_found')
        draft['chapters'][0]['bed'].update(track='music', stop=3)
        self.api(self.source, 'chapter', draft, status=400, error='unaligned_spans')

    def test_atomic_replacement_and_reinitialize_draft(self):
        original = [self.preview('A'), self.preview('B')]
        original_draft = self.api(self.source, 'chapter', draft='tour')
        draft = sample_data()['draft']
        draft['chapters'][0]['narration'] = None
        draft['chapters'][1]['bed']['stop'] = 8
        self.api(self.source, 'chapter', draft, status=400, error='span_out_of_range')
        self.assertEqual([self.preview('A'), self.preview('B')], original)
        self.assertEqual(self.api(self.source, 'chapter', draft='tour'), original_draft)
        draft['chapters'][1]['bed']['stop'] = 6
        draft['chapters'].reverse()
        changed = self.api(self.source, 'chapter', draft)
        self.assertEqual(changed['order'], ['B', 'A'])
        self.reopen_source()
        self.assertEqual(self.api(self.source, 'chapter', draft='tour'), changed)
        self.assertEqual([frame['sample'] for frame in self.preview('A')['frames']], [100] * 4)
        self.assertEqual(self.preview('B'), original[1])
