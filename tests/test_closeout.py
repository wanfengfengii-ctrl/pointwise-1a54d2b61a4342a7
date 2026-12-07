from copy import deepcopy

from tests.support import Workshop


class TestCloseout(Workshop):
    def test_readback(self):
        self.install(self.publish())
        self.start()
        plays = [self.play('A', 0), self.play('A', 1)]
        result = self.closeout(plays)
        self.assertEqual(result, {'closeout': 'shift', 'session': 'visit', 'edition': 'old', 'plays': plays})
        self.replace_b_voice()
        self.install(self.publish('new'))
        self.reopen_review()
        self.assertEqual(self.close_read(), result)
        self.assertEqual(self.closeout(plays), result)
        self.closeout(plays[:1], status=409, error='closeout_request_conflict')
        self.assertEqual(self.close_read(), result)
        self.assertEqual([row['sample'] for row in result['plays']], [127, 120])

    def test_play_order_after_jump(self):
        self.install(self.publish())
        self.start()
        plays = []
        for request, chapter in [('first', 'B'), ('second', 'A'), ('third', 'B')]:
            self.control('select', chapter=chapter)
            plays.append(self.play(chapter, 0, request))
        report = self.closeout(plays)
        expected = [('first', 'B', 127, 1, 4), ('second', 'A', 120, 2, 0), ('third', 'B', 95, 3, 4)]
        actual = [(row['request'], row['chapter'], row['sample'], row['sequence'], row['origin']['bed']['frame'])
                  for row in report['plays']]
        self.assertEqual(actual, expected)
        self.replace_b_voice()
        self.publish('new')
        self.assertEqual(self.close_read(), report)

    def test_mixed_edition(self):
        old = self.publish()
        self.install(old)
        self.start()
        self.control('select', chapter='B')
        played = self.play('B', 0)
        self.replace_b_voice()
        new = self.publish('new')
        changed = {**played, 'origin': new['package']['manifest']['origins']['B'][0]}
        self.closeout([changed], status=409, error='origin_conflict')
        self.close_read(status=404, error='closed_report_not_found')
        self.assertEqual(self.closeout([played])['plays'], [played])

    def test_sequence_conflict_and_empty_handoff(self):
        self.install(self.publish())
        self.start()
        self.start('quiet')
        quiet = self.closeout([], closeout='quiet', session='quiet')
        self.assertEqual(quiet, {'closeout': 'quiet', 'session': 'quiet', 'edition': 'old', 'plays': []})
        self.assertEqual(self.close_read('quiet'), quiet)
        plays = [self.play('A', 0), self.play('A', 1)]
        bad_value = deepcopy(plays)
        bad_value[0]['sample'] -= 1
        bad_sequence = deepcopy(plays)
        bad_sequence[0]['sequence'] = True
        for submitted in (plays[::-1], plays[:1], bad_value, bad_sequence):
            self.closeout(submitted, status=409, error='sequence_conflict')
            self.close_read(status=404, error='closed_report_not_found')
        self.assertEqual(self.closeout(plays)['plays'], plays)
