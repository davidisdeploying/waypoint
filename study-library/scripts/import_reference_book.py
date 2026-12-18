#!/usr/bin/env python3
"""Import a private reference EPUB without publishing curriculum or learning evidence.

Run only after both supported DB backups and rehearsal. The source/converted files
must already exist under waypoint-vault/files with a provenance manifest.
"""
import argparse,hashlib,json,re,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from lib import db,parsing
from ingest.ingest import ingest_book,seed_certification_and_exams

def import_reference(conn, record):
    root=(Path.home()/'Vaults/waypoint-vault/files').resolve()
    epub=Path(record['sourcePath']).resolve();converted=Path(record['convertedDir']).resolve()
    if root not in epub.parents or root not in converted.parents:raise ValueError('Reference inputs must be under waypoint-vault/files')
    if epub.suffix.lower()!='.epub' or not epub.is_file():raise ValueError('Missing EPUB')
    digest=hashlib.sha256(epub.read_bytes()).hexdigest()
    if digest!=record['sourceSha256']:raise ValueError('EPUB hash mismatch')
    slug=record['slug']
    if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*',slug):raise ValueError('Invalid book slug')
    report=json.loads((converted/'conversion-report.json').read_text())
    meta,_=parsing.parse_frontmatter((converted/'INDEX.md').read_text())
    if report.get('status')!='success' or report['source_sha256']!=digest or meta.get('source_epub_sha256')!=digest:raise ValueError('Conversion identity mismatch')
    for section in report['sections']:
        path=(converted/section['file']).resolve()
        if converted not in path.parents or hashlib.sha256(path.read_bytes()).hexdigest()!=section['sha256']:raise ValueError('Converted section path/hash mismatch')
    registry=json.loads((Path(__file__).resolve().parents[1]/'sources/certifications/certification-spines-v1.json').read_text())
    spec=next((c for c in registry['certifications'] if c['id']==record['certificationCode']),None)
    exam=next((e for e in (spec or {}).get('exams',[]) if e['code']==record['examCode']),None)
    if not spec or not exam:raise ValueError('Exam is absent from the governed registry')
    prior=conn.execute('SELECT id,source_epub_sha256,source_epub_path,section_count,source_dir,corpus_sha256 FROM books WHERE slug=?',(slug,)).fetchone()
    if prior:
        corpus=hashlib.sha256('|'.join(s['sha256'] for s in sorted(report['sections'],key=lambda s:s['position'])).encode()).hexdigest()
        if prior['source_epub_sha256']!=digest or prior['source_epub_path']!=str(epub) or prior['section_count']!=report['section_count'] or prior['source_dir']!=str(converted) or prior['corpus_sha256']!=corpus:raise ValueError('Existing book differs; use a reviewed source revision')
        if [tuple(r) for r in conn.execute('SELECT position,content_sha256 FROM sections WHERE book_id=? ORDER BY position',(prior['id'],))]!=[(s['position'],s['sha256']) for s in sorted(report['sections'],key=lambda s:s['position'])]:raise ValueError('Stored sections differ from verified conversion')
        return {'status':'already_imported','book_id':prior['id'],'slug':slug,'sections':prior['section_count']}
    _cid,exams=seed_certification_and_exams(conn,{'certification_code':spec['id'],'certification_name':spec['name'],'exams':[{'code':exam['code'],'name':exam['name']}]})
    result=ingest_book(conn,{'slug':slug,'title_hint':record['title'],'kind':'review','parser':'none-v1','dir':str(converted)},exams)
    conn.execute('UPDATE books SET source_epub_path=? WHERE id=?',(str(epub),result['book_id']));conn.commit()
    return {'status':'imported',**result,'source_sha256':digest,'total_words':report['total_words'],'curriculum_published':False,'learner_evidence_added':False}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--database',required=True);p.add_argument('--record',required=True);args=p.parse_args()
    c=db.connect(args.database)
    try:
        db.init_db(c);print(json.dumps(import_reference(c,json.loads(Path(args.record).read_text()))))
    finally:c.close()
if __name__=='__main__':main()
