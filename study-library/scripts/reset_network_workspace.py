#!/usr/bin/env python3
"""Inventory by default; reset only after explicit confirmation, backups and rehearsal."""
import argparse
import json
import sqlite3
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib import db, network_reset


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--database', required=True)
    p.add_argument('--legacy-database', required=True)
    p.add_argument('--receipt', required=True)
    p.add_argument('--study-date', help='Central study start date; default is the current America/Chicago date')
    p.add_argument('--confirm-network-only-reset', action='store_true', help='Explicitly erase prior live learning/history after verified backups and rehearsal')
    a = p.parse_args()
    source = Path(a.database).resolve(); legacy = Path(a.legacy_database).resolve(); receipt = Path(a.receipt).resolve()
    if not source.is_file() or not legacy.is_file():
        p.error('Both existing databases are required; this tool never creates an empty workspace')
    if receipt.exists():
        p.error('Use a fresh receipt path; existing receipts cannot be overwritten')
    if a.confirm_network_only_reset:
        c = db.connect(source)
        db.init_db(c)
    else:
        c = sqlite3.connect(source.as_uri() + '?mode=ro', uri=True); c.row_factory = sqlite3.Row
        c.execute('PRAGMA query_only=ON')
    try:
        result = network_reset.reset_workspace(c, legacy, confirmed=a.confirm_network_only_reset, study_date=a.study_date)
    finally:
        c.close()
    receipt.parent.mkdir(parents=True, exist_ok=True)
    temporary = receipt.with_name(receipt.name + '.tmp')
    temporary.write_text(json.dumps(result, indent=2, sort_keys=True) + '\n')
    temporary.replace(receipt)
    print(json.dumps({'status': result['status'], 'databaseMutated': result['databaseMutated'], 'receipt': str(receipt)}))


if __name__ == '__main__':
    main()
