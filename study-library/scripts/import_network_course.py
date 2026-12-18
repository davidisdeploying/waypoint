#!/usr/bin/env python3
"""Import the reviewed Network+ course sources after two-store backups and rehearsal."""
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from lib import db,network_course
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--database',required=True);p.add_argument('--input-root',required=True);a=p.parse_args();c=db.connect(a.database)
 try:db.init_db(c);print(json.dumps(network_course.import_sources(c,a.input_root)))
 finally:c.close()
