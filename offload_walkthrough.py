"""Exercise the receipt transfer over HTTP with separate temporary databases."""
from argparse import ArgumentParser
from contextlib import ExitStack
from http.client import RemoteDisconnected
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from demo import RunningServer, exchange, seed_source
from listener.http import serve_listener
from release.http import serve_source
from review.http import serve_review


def checked(server, route, body=None, *, wanted=200, **query):
    status, result = exchange(server, route, body, **query)
    if status != wanted:
        raise AssertionError(f"/{route} returned {status}, expected {wanted}: {result}")
    return result


def without_reply(server, route):
    handler = server.RequestHandlerClass

    class LostReply(handler):
        def send_result(self, status, result):
            if self.command == "POST" and self.path == "/" + route and status == 200:
                self.close_connection = True
                return
            super().send_result(status, result)

    server.RequestHandlerClass = LostReply
    return server


def lose_reply(server, route, body):
    try:
        exchange(server, route, body)
    except RemoteDisconnected:
        return
    raise AssertionError(f"/{route} should have committed without replying")


def control(listener, action, *, session="visit", **values):
    return checked(listener, "control", {"session": session, "action": action, **values})


def play_request(request, frame):
    return {"session": "visit", "request": request, "chapter": "A", "frame": frame}


def intent(listener, request, frame):
    body = play_request(request, frame)
    value = checked(listener, "play-intent", body)["intent"]
    assert type(value) is str and value
    return dict(body, intent=value)


def original(listener, body, *, wanted=200):
    return checked(listener, "play_read", wanted=wanted, session=body["session"], intent=body["intent"])


def ordinary(listener, review):
    control(listener, "start")
    first = checked(listener, "play", play_request("first", 0))
    second = checked(listener, "play", play_request("second", 1))
    control(listener, "select", chapter="A")
    assert checked(listener, "play", play_request("first", 0)) == first
    assert checked(listener, "session", session="visit")["next_sequence"] == 3
    report = checked(review, "closeout", {"closeout": "shift", "session": "visit", "plays": [first, second]})
    assert report["plays"] == [first, second]
    assert [p["sample"] for p in report["plays"]] == [127, 120]
    return report


def offload(listener, review, open_listener, open_review):
    control(listener, "start", offload=True)
    unused = intent(listener, "unused-first", 0)
    control(listener, "narration", enabled=False)
    control(listener, "narration", enabled=True)
    accepted = intent(listener, "first", 0)
    first = checked(listener, "play", accepted)
    second = checked(listener, "play", intent(listener, "second", 1))
    assert [(p["sequence"], p["sample"]) for p in (first, second)] == [(1, 127), (2, 120)]
    control(listener, "select", chapter="A")
    pending = intent(listener, "return-to-A", 0)
    before = checked(listener, "session", session="visit")
    request = {"session": "visit", "handoff": "desk-1", "through": 1}

    review_port = review.port
    review.stop()
    review = open_review(review_port, lost="handoff")
    lose_reply(review, "handoff", request)
    review.stop()
    assert original(listener, accepted) == first
    review = open_review(review_port)
    receipt = checked(review, "handoff", request)
    assert {key: receipt[key] for key in ("session", "handoff", "through", "edition")} == dict(request, edition="e")
    checked(review, "handoff", dict(request, through=2), wanted=409)
    checked(review, "handoff", dict(request, handoff="desk-2"), wanted=409)

    cleanup = {"session": "visit", "handoff": "desk-1", "receipt": receipt}
    control(listener, "start", session="elsewhere", offload=True)
    checked(listener, "offload", dict(cleanup, session="elsewhere"), wanted=409)
    wrong_receipt = dict(receipt, proof=receipt["proof"] + "-invalid")
    checked(listener, "offload", dict(cleanup, receipt=wrong_receipt), wanted=409)
    listener.stop()
    listener = open_listener(review_port, lost="offload")
    lose_reply(listener, "offload", cleanup)
    listener.stop()
    review.stop()
    listener = open_listener(review_port)
    assert checked(listener, "offload", cleanup) == receipt
    checked(listener, "play", accepted, wanted=202)
    original(listener, accepted, wanted=202)
    checked(listener, "play", play_request("without-intent", 0), wanted=409)
    assert checked(listener, "session", session="visit") == before
    third = checked(listener, "play", pending)
    fourth = checked(listener, "play", intent(listener, "next-A", 1))
    assert [(p["sequence"], p["sample"]) for p in (third, fourth)] == [(3, 95), (4, 95)]

    review = open_review(review_port)
    assert original(listener, accepted) == first == checked(listener, "play", accepted)
    assert checked(review, "handoff", request) == receipt
    checked(listener, "play", unused, wanted=409)
    checked(listener, "play", dict(accepted, frame=1), wanted=409)
    all_plays = [first, second, third, fourth]
    submission = {"closeout": "shift", "session": "visit", "plays": all_plays}
    checked(review, "closeout", dict(submission, plays=all_plays[1:]), wanted=409)
    wrong = [dict(first, sample=95), *all_plays[1:]]
    checked(review, "closeout", dict(submission, plays=wrong), wanted=409)
    report = checked(review, "closeout", submission)
    assert report["plays"] == all_plays and report["edition"] == "e"
    review.stop()
    review = open_review(review_port)
    assert checked(review, "close_read", closeout="shift") == report
    return report


def run(feature):
    with TemporaryDirectory(prefix="tour-offload-") as directory, ExitStack() as stack:
        source_db, listener_db, review_db = (Path(directory) / name for name in ("source.db", "listener.db", "review.db"))

        def running(server, lost=None):
            active = RunningServer(without_reply(server, lost) if lost else server)
            stack.callback(active.stop)
            return active

        def open_review(port=0, *, lost=None):
            return running(serve_review(review_db, source_db, listener_db, port=port), lost)

        def open_listener(review_port, *, lost=None):
            options = {"review_url": f"http://127.0.0.1:{review_port}"} if feature else {}
            return running(serve_listener(listener_db, **options), lost)

        source = running(serve_source(source_db))
        review = open_review()
        listener = open_listener(review.port)
        draft = seed_source(source)
        published = checked(source, "publish", {"request": "e", "draft": draft["draft"], "order": draft["order"]})
        checked(listener, "install", {"package": published["package"]})
        source.stop()
        report = offload(listener, review, open_listener, open_review) if feature else ordinary(listener, review)
        print(json.dumps(report, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--offload", action="store_true", help="exercise prefix transfer and offline playback")
    run(parser.parse_args().offload)
