#!/usr/bin/env python3
"""Validate and register all private hosted MP4s after backups and rehearsal."""
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from lib import db,network_media
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--database',required=True);p.add_argument('--input-root',required=True);a=p.parse_args();c=db.connect(a.database)
 try:
  db.init_db(c);manifest=json.loads((Path(a.input_root)/'slides-import.json').read_text());count=network_media.import_assets(c,manifest);c.commit();print(json.dumps({'hostedVideoCount':count}))
 except Exception:c.rollback();raise
 finally:c.close()
