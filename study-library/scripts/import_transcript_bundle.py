#!/usr/bin/env python3
"""Import a validated supplemental lesson bundle. Back up both application stores first."""
import argparse
import json
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from lib import db, transcript_notebook, lesson_review_bank

if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--database',required=True)
    p.add_argument('--bundle',required=True,type=Path)
    p.add_argument('--activate-aws-journey',action='store_true')
    p.add_argument('--private-only',action='store_true',help='Explicit exception: omit a shared study update')
    args=p.parse_args()
    source=json.loads((args.bundle/'records.json').read_text())
    if not args.private_only and not source.get('public_updates'):
        p.error('A shared timeline summary is required; use --private-only only for an intentional exception')
    if args.private_only and source.get('public_updates'):
        p.error('A private-only bundle must omit public_updates')
    conn=db.connect(args.database)
    try:
        db.init_db(conn)
        admitted=conn.execute('SELECT 1 FROM transcript_imports WHERE id=?',(source['import_id'],)).fetchone()
        if not admitted and not args.private_only and source.get('media_assets'):
            for update in source['public_updates']:
                if any(a['lesson_id'] in update['lesson_ids'] for a in source['media_assets']) and not update.get('featured_diagrams'):
                    p.error('Choose a few featured diagrams for each shared study card with images')
        result=transcript_notebook.import_bundle(conn,args.bundle)
        result['review_bank']=lesson_review_bank.sync_catalogs(conn)
        if (args.bundle/'lesson_checks').is_dir():
            result['review_bank']=lesson_review_bank.sync_catalogs(conn,args.bundle/'lesson_checks')
        if args.activate_aws_journey:
            result['journey']=transcript_notebook.activate_aws_journey(conn)
        print(json.dumps(result))
    finally:
        conn.close()
