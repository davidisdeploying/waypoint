"""Versioned original lesson questions; private random review, never compiler/mastery input."""
import hashlib,json,secrets
from datetime import datetime,timezone
from pathlib import Path
from .api_logic import ApiError
from . import network_workspace
CATALOGS=Path(__file__).resolve().parents[1]/'sources/lesson_checks'
def encode(value):return json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':'))

def sync_catalogs(conn,catalog_dir=None):
    """Idempotent startup/intake sync. No learner attempts are created or rewritten."""
    admitted=[]
    for path in sorted((Path(catalog_dir) if catalog_dir else CATALOGS).glob('*.json')):
        catalog=json.loads(path.read_text());lesson_id=catalog['lesson_id']
        if not network_workspace.lesson_allowed(conn,lesson_id):continue
        if not conn.execute('SELECT 1 FROM transcript_lessons WHERE id=?',(lesson_id,)).fetchone():continue
        seen=set()
        for q in catalog['questions']:
            assert q['id'] not in seen and len(q['options'])>=2 and type(q['correct']) is int and 0<=q['correct']<len(q['options']) and q['explanation']
            seen.add(q['id']);key=lesson_id+'/'+q['id']
            payload=encode(q);sha=hashlib.sha256(encode({'question':q,'catalog_id':catalog['id'],'version':catalog['version']}).encode()).hexdigest()
            identity=hashlib.sha256((key+'/'+sha).encode()).hexdigest()
            admitted.append((identity,key,lesson_id,q['id'],catalog['id'],catalog['version'],payload,sha))
    # Validate everything before changing any head. Old versions remain addressable forever.
    with conn:
        for row in admitted:
            current=conn.execute('SELECT q.catalog_version,q.content_sha256 FROM lesson_review_heads h JOIN lesson_review_questions q ON q.bank_id=h.bank_id WHERE h.question_key=?',(row[1],)).fetchone()
            if current and current['catalog_version']>row[5]:continue
            if current and current['catalog_version']==row[5] and current['content_sha256']!=row[7]:
                raise ValueError('A changed question requires a higher catalog version: '+row[1])
            conn.execute('INSERT OR IGNORE INTO lesson_review_questions VALUES (?,?,?,?,?,?,?,?,?)',(*row,datetime.now(timezone.utc).isoformat()))
            conn.execute('INSERT INTO lesson_review_heads VALUES (?,?) ON CONFLICT(question_key) DO UPDATE SET bank_id=excluded.bank_id WHERE bank_id<>excluded.bank_id',(row[1],row[0]))
    return {'questions':len(admitted),'added_versions':conn.execute('SELECT count(*) FROM lesson_review_questions').fetchone()[0]}

def candidates(conn,lesson_id=None,certification=None):
    rows=conn.execute('SELECT q.*,l.payload_json AS lesson_json FROM lesson_review_heads h JOIN lesson_review_questions q ON q.bank_id=h.bank_id JOIN transcript_lessons l ON l.id=q.lesson_id').fetchall()
    return [r for r in rows if network_workspace.lesson_allowed(conn,r['lesson_id']) and (not lesson_id or r['lesson_id']==lesson_id) and network_workspace.certification_matches(r['lesson_id'],json.loads(r['lesson_json']),certification)]

def describe(conn,certification=None):
    rows=candidates(conn,certification=certification);lessons={}
    for r in rows:
        p=json.loads(r['lesson_json']);item=lessons.setdefault(r['lesson_id'],{'id':r['lesson_id'],'title':p['title'],'certification':p.get('certification',''),'question_count':0});item['question_count']+=1
    return {'question_count':len(rows),'lessons':sorted(lessons.values(),key=lambda l:l['id']),
            'certifications':sorted({l['certification'] for l in lessons.values()})}

def draw(conn,count,lesson_id=None,certification=None):
    if type(count) is not int or not 1<=count<=20:raise ApiError(400,'Choose between 1 and 20 questions')
    if lesson_id is not None and not isinstance(lesson_id,str):raise ApiError(400,'Invalid lesson filter')
    if certification is not None and not isinstance(certification,str):raise ApiError(400,'Invalid certification filter')
    available=candidates(conn,lesson_id,certification)
    if not available:raise ApiError(400,'No saved questions match these filters yet')
    selected=secrets.SystemRandom().sample(available,min(count,len(available)));questions=[]
    for r in selected:
        q=json.loads(r['payload_json']);order=list(range(len(q['options'])));secrets.SystemRandom().shuffle(order)
        q={**q,'id':r['bank_id'],'bank_id':r['bank_id'],'source_question_id':q['id'],'lesson_id':r['lesson_id'],'lesson_title':json.loads(r['lesson_json'])['title'],
           'options':[q['options'][i] for i in order],'correct':order.index(q['correct'])}
        questions.append(q)
    return {'id':'mixed-review','version':1,'mode':'mixed','title':'Mixed lesson review','scope':'Original questions from your saved lessons; not an official certification exam',
            'certification_filter':certification,'questions':questions,'lesson_ids':list(dict.fromkeys(q['lesson_id'] for q in questions))}
