#!/usr/bin/env python3
"""Apply David's requested reviewed certification plan after both online backups and rehearsal."""
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from lib import db,education_journey
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--database',required=True);a=p.parse_args();c=db.connect(a.database)
 try:db.init_db(c);print(json.dumps(education_journey.apply_certification_study_plan(c)))
 finally:c.close()
