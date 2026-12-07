from dataclasses import dataclass

from service import json_text, require


@dataclass(frozen=True)
class PublishReceipt:
    request: str
    edition: str

    def to_dict(self):
        return {'request': self.request, 'edition': self.edition}


def initialize_publish_receipts(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS publish_receipts (
            request TEXT PRIMARY KEY, input TEXT NOT NULL,
            edition TEXT NOT NULL REFERENCES editions(edition)
        )
    ''')


def lookup_publish_receipt(db, request, parameters):
    row = db.execute('SELECT input, edition FROM publish_receipts WHERE request = ?', (request,)).fetchone()
    if row is None:
        return None
    require(row[0] == json_text(parameters), 'publish_request_conflict', 409)
    return PublishReceipt(request, row[1])


def record_publish_receipt(db, receipt, parameters):
    db.execute('INSERT INTO publish_receipts VALUES (?, ?, ?)',
               (receipt.request, json_text(parameters), receipt.edition))
