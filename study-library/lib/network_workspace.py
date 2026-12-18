"""Explicit active-workspace policy; a deliberate reset never creates study evidence."""
import sqlite3
from .api_logic import ApiError

def config(conn):
 try:row=conn.execute('SELECT mode,epoch,reset_at FROM learning_workspace WHERE id=1').fetchone()
 except sqlite3.OperationalError:return None
 if not row:return None
 return {'mode':row['mode'],'epoch':row['epoch'],'resetAt':row['reset_at']}

def is_network_only(conn):
 active=config(conn)
 return bool(active and active['mode']=='network-only')

def is_restricted(conn):
 return config(conn) is not None

def lesson_allowed(conn,lesson_id):
 active=config(conn)
 if not active:return True
 if str(lesson_id).startswith('net-n10-009-'):return True
 return active['mode']=='cloud-practitioner' and str(lesson_id).startswith('clf-c02-')

def certification_matches(lesson_id,payload,certification):
 if not certification:return True
 if certification in ('CLF-C02','AWS Certified Cloud Practitioner'):return str(lesson_id).startswith('clf-c02-')
 if certification in ('N10-009','Network+','CompTIA Network+'):return str(lesson_id).startswith('net-n10-009-')
 return payload.get('certification')==certification


def require_epoch(conn,body):
 active=config(conn)
 if active and (not isinstance(body,dict) or body.get('workspaceEpoch')!=active['epoch']):
  raise ApiError(409,'This learning workspace was reset. Refresh Waypoint before saving new activity.')
 return active
