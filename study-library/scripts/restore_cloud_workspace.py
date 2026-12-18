#!/usr/bin/env python3
"""Recover only verified Cloud Practitioner records; inventory unless confirmed."""
import argparse
import json
import sqlite3
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib import cloud_restore, db


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--database',required=True)
    p.add_argument('--legacy-database',required=True)
    p.add_argument('--source-backup',required=True)
    p.add_argument('--receipt',required=True)
    p.add_argument('--confirm-cloud-restore',action='store_true')
    a=p.parse_args()
    path=Path(a.database).resolve(); receipt=Path(a.receipt).resolve()
    if not path.is_file() or not Path(a.legacy_database).is_file():p.error('Both existing paired stores are required')
    if receipt.exists():p.error('Use a fresh receipt path')
    if a.confirm_cloud_restore:
        # Verify the exact source before allowing any schema update.
        c=cloud_restore._source(a.source_backup);c.close()
        c=db.connect(path);db.init_db(c)
    else:
        c=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True);c.row_factory=sqlite3.Row
        c.execute('PRAGMA query_only=ON')
    try:result=cloud_restore.restore(c,a.source_backup,a.legacy_database,confirmed=a.confirm_cloud_restore)
    finally:c.close()
    receipt.parent.mkdir(parents=True,exist_ok=True)
    receipt.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    print(json.dumps({'status':result['status'],'databaseMutated':result['databaseMutated'],'receipt':str(receipt)}))

if __name__=='__main__':main()
