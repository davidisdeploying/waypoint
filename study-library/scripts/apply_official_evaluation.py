#!/usr/bin/env python3
"""Apply a verified official evaluation after both online backups and disposable rehearsal."""
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from lib import db,official_evaluation
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--database',required=True);p.add_argument('--record',required=True,type=Path);p.add_argument('--pdf',required=True,type=Path);a=p.parse_args()
 c=db.connect(a.database)
 try:
  db.init_db(c);print(json.dumps(official_evaluation.apply(c,json.loads(a.record.read_text()),a.pdf.read_bytes())))
 finally:c.close()
