import json

from service import identifier, json_text, require


def initialize_history(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS closed_reports (
            closeout TEXT PRIMARY KEY, parameters TEXT NOT NULL, report TEXT NOT NULL
        )
    ''')


def store_closed_report(db, closeout, parameters, report):
    db.execute('INSERT INTO closed_reports VALUES (?, ?, ?)',
               (closeout, json_text(parameters), json_text(report)))


def read_closed_report(db, closeout):
    row = db.execute('SELECT report FROM closed_reports WHERE closeout = ?',
                     (identifier(closeout),)).fetchone()
    require(row is not None, 'closed_report_not_found', 404)
    return json.loads(row[0])


def read_closeout_request(db, closeout):
    row = db.execute('SELECT parameters FROM closed_reports WHERE closeout = ?', (closeout,)).fetchone()
    return None if row is None else json.loads(row[0])
