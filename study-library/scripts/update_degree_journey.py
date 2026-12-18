#!/usr/bin/env python3
"""Apply David's explicitly requested BSAIIO planning revision after a verified online backup."""
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from lib import db,education_journey
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--database',required=True);args=p.parse_args()
    conn=db.connect(args.database)
    try:
        db.init_db(conn)
        print(json.dumps(education_journey.apply_bsaiio_plan(conn)))
    finally:conn.close()
