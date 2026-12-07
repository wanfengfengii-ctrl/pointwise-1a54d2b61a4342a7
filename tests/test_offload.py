"""Regression tests for the optional clearance (offload) mode.

The end-to-end acceptance script ``offload_walkthrough.py --offload`` is run
as one test; the remaining cases pin down credential disqualification,
handoff identity rules, offline 202 behaviour, storage erasure and the
overlap-custody closeout merge.
"""
import contextlib
import io
import sqlite3

from offload_walkthrough import run as run_walkthrough
from tests.support import Workshop


class TestOffload(Workshop):
    def review_url(self):
        return f'http://127.0.0.1:{self.review.port}'

    def enable_offload_listener(self):
        self.reopen_listener(review_url=self.review_url())

    def offload_start(self, session='visit'):
        return self.control('start', session, offload=True)

    def intent(self, session, request, chapter, frame):
        result = self.api(self.listener, 'play-intent', {
            'session': session, 'request': request, 'chapter': chapter, 'frame': frame})
        value = result['intent']
        self.assertIsInstance(value, str)
        self.assertTrue(value)
        return value

    def play_intent(self, session, request, chapter, frame, intent, **check):
        return self.api(self.listener, 'play', {
            'session': session, 'request': request, 'chapter': chapter,
            'frame': frame, 'intent': intent}, **check)

    def read_intent(self, session, intent, **check):
        return self.api(self.listener, 'play_read', session=session, intent=intent, **check)

    def handoff(self, body, **check):
        return self.api(self.review, 'handoff', body, **check)

    def offload(self, body, **check):
        return self.api(self.listener, 'offload', body, **check)

    def test_provided_walkthrough_scenarios(self):
        with contextlib.redirect_stdout(io.StringIO()):
            run_walkthrough(False)
            run_walkthrough(True)

    def test_intent_does_not_move_head_and_full_clearance_flow(self):
        issue = self.publish('e')
        self.install(issue)
        self.source.stop()
        self.enable_offload_listener()

        state = self.offload_start()
        self.assertEqual(state['edition'], 'e')
        self.assertEqual((state['chapter'], state['frame'], state['gain'],
                          state['narration_enabled'], state['next_sequence']),
                         ('A', 0, 4, True, 1))

        ix1 = self.intent('visit', 'first', 'A', 0)
        self.assertEqual(self.position(), state)  # issuance moves nothing

        first = self.play_intent('visit', 'first', 'A', 0, ix1)
        self.assertEqual((first['sequence'], first['sample']), (1, 127))

        ix2 = self.intent('visit', 'second', 'A', 1)
        second = self.play_intent('visit', 'second', 'A', 1, ix2)
        self.assertEqual((second['sequence'], second['sample']), (2, 120))

        self.control('select', 'visit', chapter='A')  # head A/2 -> A/0
        pending_ix = self.intent('visit', 'return-to-A', 'A', 0)
        before = self.position()
        self.assertEqual((before['chapter'], before['frame'], before['gain'],
                          before['next_sequence']), ('A', 0, 2, 3))

        request = {'session': 'visit', 'handoff': 'desk-1', 'through': 1}
        receipt = self.handoff(request)
        self.assertEqual(set(receipt), {'session', 'handoff', 'edition', 'through', 'proof'})
        self.assertEqual({k: receipt[k] for k in ('session', 'handoff', 'edition', 'through')},
                         {'session': 'visit', 'handoff': 'desk-1', 'edition': 'e', 'through': 1})
        self.assertTrue(receipt['proof'])

        self.assertEqual(self.offload(
            {'session': 'visit', 'handoff': 'desk-1', 'receipt': receipt}), receipt)

        # The station keeps only the non-cleared entry and the boundary; the
        # cleared segment's per-entry numbers, parameters and receipts vanish.
        con = sqlite3.connect(self.listener_db)
        try:
            journal = con.execute(
                'SELECT request, sequence, intent FROM playback_journal '
                'WHERE session = ? ORDER BY sequence', ('visit',)).fetchall()
            self.assertEqual(journal, [('second', 2, ix2)])
            intents = con.execute(
                'SELECT intent, status, sequence FROM play_intents WHERE session = ?',
                ('visit',)).fetchall()
            self.assertEqual({row[0] for row in intents}, {ix2, pending_ix})
            self.assertEqual({row[1] for row in intents if row[0] == ix2}, {'played'})
            boundaries = con.execute(
                'SELECT handoff, through, proof FROM offload_boundaries').fetchall()
            self.assertEqual(boundaries, [('desk-1', 1, receipt['proof'])])
            session_row = con.execute(
                'SELECT chapter, frame, gain, narration_enabled, next_sequence, offload '
                'FROM listening_sessions WHERE session = ?', ('visit',)).fetchone()
            self.assertEqual(session_row, ('A', 0, 2, 1, 3, 1))
        finally:
            con.close()
        self.assertEqual(self.position(), before)

        # Review office disconnected: cleared credential re-claims answer 202,
        # while the surviving pending credential and a brand-new play proceed.
        review_port = self.review.port
        self.review.stop()
        cleared_body = {'session': 'visit', 'request': 'first', 'chapter': 'A',
                        'frame': 0, 'intent': ix1}
        self.api(self.listener, 'play', cleared_body, status=202,
                 error='review_unavailable')
        self.read_intent('visit', ix1, status=202, error='review_unavailable')

        third = self.play_intent('visit', 'return-to-A', 'A', 0, pending_ix)
        self.assertEqual((third['sequence'], third['sample']), (3, 95))
        next_ix = self.intent('visit', 'next-A', 'A', 1)
        fourth = self.play_intent('visit', 'next-A', 'A', 1, next_ix)
        self.assertEqual((fourth['sequence'], fourth['sample']), (4, 95))

        # Connection restored: the original receipt is recovered by credential.
        self.reopen_review_on_port(review_port)
        self.assertEqual(self.read_intent('visit', ix1), first)
        self.assertEqual(self.api(self.listener, 'play', cleared_body), first)
        self.play_intent('visit', 'first', 'A', 1, ix1, status=409,
                          error='play_request_conflict')
        self.assertEqual(self.handoff(request), receipt)

        all_plays = [first, second, third, fourth]
        report = self.closeout(all_plays, closeout='shift', session='visit')
        self.assertEqual(report['plays'], all_plays)
        self.assertEqual(report['edition'], 'e')
        self.assertEqual(self.close_read('shift'), report)

        self.closeout(all_plays[1:], closeout='missing-prefix', session='visit',
                      status=409, error='sequence_conflict')
        wrong_sample = [dict(first, sample=95), *all_plays[1:]]
        self.closeout(wrong_sample, closeout='wrong-sample', session='visit',
                      status=409, error='sequence_conflict')
        duplicated = [first, second, second, third, fourth]
        self.closeout(duplicated, closeout='duplicated', session='visit',
                      status=409, error='sequence_conflict')

    def test_disqualified_credential_cannot_play_or_be_claimed(self):
        self.install(self.publish('dq'))
        self.enable_offload_listener()
        self.offload_start('dq')

        stale = self.intent('dq', 'old-req', 'A', 0)
        self.control('narration', 'dq', enabled=False)
        self.control('narration', 'dq', enabled=True)  # settings restored, epoch moved
        self.play_intent('dq', 'old-req', 'A', 0, stale, status=409,
                         error='intent_disqualified')
        self.read_intent('dq', stale, status=404, error='play_receipt_not_found')
        self.assertEqual(self.position('dq'),
                         {'session': 'dq', 'edition': 'dq', 'chapter': 'A', 'frame': 0,
                          'gain': 4, 'narration_enabled': True, 'next_sequence': 1})

        # A fresh credential for the same frame is the genuine first play.
        fresh = self.intent('dq', 'fresh-req', 'A', 0)
        played = self.play_intent('dq', 'fresh-req', 'A', 0, fresh)
        self.assertEqual((played['sequence'], played['sample']), (1, 127))

        # A head movement after issuance disqualifies the pending credential.
        later = self.intent('dq', 'later-req', 'A', 1)
        self.control('select', 'dq', chapter='A')  # head A/1 -> A/0
        self.play_intent('dq', 'later-req', 'A', 1, later, status=409,
                         error='intent_disqualified')

    def test_intent_requires_offload_mode(self):
        self.install(self.publish('plain'))
        self.enable_offload_listener()  # review_url configured but session is ordinary
        self.start('plain')
        self.api(self.listener, 'play-intent',
                 {'session': 'plain', 'request': 'x', 'chapter': 'A', 'frame': 0},
                 status=409, error='offload_mode_required')

    def test_handoff_identity_and_prefix_rules(self):
        self.install(self.publish('h'))
        self.enable_offload_listener()
        self.offload_start('h')
        ix = self.intent('h', 'p1', 'A', 0)
        played = self.play_intent('h', 'p1', 'A', 0, ix)
        self.assertEqual(played['sequence'], 1)

        request = {'session': 'h', 'handoff': 'desk', 'through': 1}
        receipt = self.handoff(request)
        self.assertEqual(self.handoff(request), receipt)  # same number/params re-claim

        self.handoff({**request, 'through': 2}, status=409,
                     error='handoff_request_conflict')
        self.handoff({**request, 'handoff': 'desk2'}, status=409,
                     error='handoff_session_exists')

        self.offload_start('h2')
        ix2 = self.intent('h2', 'q1', 'A', 0)
        self.play_intent('h2', 'q1', 'A', 0, ix2)
        self.handoff({'session': 'h2', 'handoff': 'd2', 'through': 2}, status=409,
                     error='handoff_prefix_out_of_range')
        self.handoff({'session': 'h2', 'handoff': 'd3', 'through': 0}, status=400,
                     error='invalid_through')

    def test_offload_rejects_wrong_receipt_and_cross_session(self):
        self.install(self.publish('x'))
        self.enable_offload_listener()
        self.offload_start('visit')
        ix = self.intent('visit', 'first', 'A', 0)
        self.play_intent('visit', 'first', 'A', 0, ix)
        receipt = self.handoff({'session': 'visit', 'handoff': 'desk-1', 'through': 1})

        self.offload_start('elsewhere')
        cross = {'session': 'elsewhere', 'handoff': 'desk-1', 'receipt': receipt}
        self.offload(cross, status=409, error='offload_receipt_cross_session')

        wrong = dict(receipt, proof=receipt['proof'] + '-invalid')
        self.offload({'session': 'visit', 'handoff': 'desk-1', 'receipt': wrong},
                     status=409, error='offload_receipt_invalid')

        # Nothing was cleared by the rejected calls.
        con = sqlite3.connect(self.listener_db)
        try:
            count = con.execute(
                'SELECT COUNT(*) FROM playback_journal WHERE session = ?',
                ('visit',)).fetchone()[0]
            boundaries = con.execute('SELECT COUNT(*) FROM offload_boundaries').fetchone()[0]
        finally:
            con.close()
        self.assertEqual((count, boundaries), (1, 0))

        # The genuine receipt still clears and is re-claimable.
        self.assertEqual(self.offload(
            {'session': 'visit', 'handoff': 'desk-1', 'receipt': receipt}), receipt)
        self.assertEqual(self.offload(
            {'session': 'visit', 'handoff': 'desk-1', 'receipt': receipt}), receipt)

    def test_closeout_dedupes_overlapping_custody(self):
        self.install(self.publish('ov'))
        self.enable_offload_listener()
        self.offload_start('ov')
        i1 = self.intent('ov', 'a', 'A', 0)
        p1 = self.play_intent('ov', 'a', 'A', 0, i1)
        i2 = self.intent('ov', 'b', 'A', 1)
        p2 = self.play_intent('ov', 'b', 'A', 1, i2)

        receipt = self.handoff({'session': 'ov', 'handoff': 'd', 'through': 1})
        # Handoff accepted but offload not performed: the listener still holds
        # the whole prefix, so closeout must merge without double counting.
        report = self.closeout([p1, p2], closeout='ov-shift', session='ov')
        self.assertEqual(report['plays'], [p1, p2])
        self.assertEqual([p['sequence'] for p in report['plays']], [1, 2])

        # Clear afterwards; the signed report remains unchanged.
        self.assertEqual(self.offload(
            {'session': 'ov', 'handoff': 'd', 'receipt': receipt}), receipt)
        self.assertEqual(self.close_read('ov-shift'), report)
