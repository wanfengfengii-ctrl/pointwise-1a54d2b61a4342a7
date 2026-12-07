"""Loopback HTTP client used by a clearance-mode listener to consult the
review office for handoff verification and for receipts already cleared.

The link is best-effort at the transport level: any inability to reach the
review office is reported as ``ReviewUnavailable`` so callers can answer
HTTP 202 while keeping the local originals.
"""
import json
from http.client import HTTPConnection, HTTPException
from urllib.parse import urlencode, urlsplit


class ReviewUnavailable(Exception):
    pass


class ReviewLink:
    def __init__(self, base_url, timeout=5.0):
        parts = urlsplit(base_url)
        self.host = parts.hostname or '127.0.0.1'
        self.port = parts.port or (443 if parts.scheme == 'https' else 80)
        self.prefix = parts.path.rstrip('/')
        self.timeout = timeout

    def _request(self, method, route, body=None, query=None):
        path = self.prefix + '/' + route
        if query:
            path += '?' + urlencode(query)
        connection = HTTPConnection(self.host, self.port, timeout=self.timeout)
        try:
            if body is None:
                connection.request(method, path)
            else:
                payload = json.dumps(body, allow_nan=False).encode('utf-8')
                connection.request(method, path, payload,
                                   {'Content-Type': 'application/json; charset=utf-8'})
            response = connection.getresponse()
            raw = response.read()
            status = response.status
        except (OSError, HTTPException) as exc:
            raise ReviewUnavailable(str(exc)) from exc
        finally:
            connection.close()
        try:
            payload = json.loads(raw.decode('utf-8')) if raw else None
        except (ValueError, UnicodeDecodeError):
            payload = None
        return status, payload

    def handoff_receipt(self, session, handoff, through):
        return self._request('POST', 'handoff', {
            'session': session, 'handoff': handoff, 'through': through,
        })

    def claim_receipt(self, session, intent):
        return self._request('GET', 'play_claim',
                             query={'session': session, 'intent': intent})
