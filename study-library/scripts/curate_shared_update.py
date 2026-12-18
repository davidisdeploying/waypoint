#!/usr/bin/env python3
"""Version a shared card's selected crops and explicit user-reported timing after online backups."""
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from lib import db,transcript_notebook
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('--database',required=True);p.add_argument('--update-id',required=True)
 p.add_argument('--presentation',type=Path,required=True);p.add_argument('--expected-revision',type=int,required=True)
 args=p.parse_args();conn=db.connect(args.database)
 try:
  db.init_db(conn)
  print(json.dumps(transcript_notebook.set_shared_presentation(conn,args.update_id,json.loads(args.presentation.read_text()),args.expected_revision)))
 finally:conn.close()
