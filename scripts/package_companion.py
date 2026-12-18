#!/usr/bin/env python3
"""Build a deterministic unpacked Chrome package from reviewed local sources."""
import argparse, hashlib, json, os, zipfile
from pathlib import Path
from urllib.parse import urlsplit
ROOT=Path(__file__).resolve().parents[1]
EXCLUDED={'test','tests','fixtures','qa','node_modules','build','dist','.git'}
ALLOWED_SUFFIX={'.js','.mjs','.html','.css','.png','.svg','.woff2'}
HOSTS={'https://skillbuilder.aws/*','https://waypoint.example.com/*','https://www.youtube.com/*'}

def package(source,output):
 source=Path(source).resolve();output=Path(output).resolve()
 manifest_path=source/'manifest.json'
 if not manifest_path.is_file():raise ValueError('Missing extension manifest')
 manifest=json.loads(manifest_path.read_text())
 if manifest.get('manifest_version')!=3:raise ValueError('Manifest V3 is required')
 if not set(manifest.get('host_permissions',[]))<=HOSTS:raise ValueError('Unexpected host permission')
 if manifest.get('optional_host_permissions') or manifest.get('externally_connectable'):raise ValueError('Unexpected external permission surface')
 for script in manifest.get('content_scripts',[]):
  for pattern in script.get('matches',[]):
   parsed=urlsplit(pattern)
   if parsed.scheme!='https' or parsed.netloc not in {'skillbuilder.aws','waypoint.example.com','www.youtube.com'}:
    raise ValueError('Unexpected content-script origin')
 for resource in manifest.get('web_accessible_resources',[]):
  for pattern in resource.get('matches',[]):
   parsed=urlsplit(pattern)
   if parsed.scheme!='https' or parsed.netloc not in {'skillbuilder.aws','waypoint.example.com','www.youtube.com'}:
    raise ValueError('Unexpected exposed resource origin')
 allowed_permissions={'activeTab','tabCapture','offscreen','storage','idle','alarms','scripting','sidePanel'}
 if not set(manifest.get('permissions',[]))<=allowed_permissions:raise ValueError('Unexpected privileged permission')
 if manifest.get('update_url') or manifest.get('chrome_url_overrides'):raise ValueError('Unexpected external update or browser override')
 entrypoints=[]
 background=manifest.get('background',{})
 if 'service_worker' in background:entrypoints.append(background['service_worker'])
 for script in manifest.get('content_scripts',[]):entrypoints+=script.get('js',[])+script.get('css',[])
 for group,field in [('action','default_popup'),('side_panel','default_path'),('options_ui','page')]:
  if field in manifest.get(group,{}):entrypoints.append(manifest[group][field])
 if manifest.get('options_page'):entrypoints.append(manifest['options_page'])
 icons=manifest.get('icons',{});entrypoints+=list(icons.values())
 for entry in entrypoints:
  if not isinstance(entry,str) or not entry or entry.startswith('/') or '..' in Path(entry).parts or ':' in entry or '\\' in entry:
   raise ValueError('Runtime entrypoint must be a relative packaged file')
  target=source/entry
  if not target.is_file() or target.is_symlink() or source not in target.resolve().parents:
   raise ValueError('Missing or escaped runtime entrypoint')
 files=[]
 for p in sorted(source.rglob('*')):
  relative=p.relative_to(source)
  if any(part in EXCLUDED or part.startswith('.') for part in relative.parts):continue
  if p.is_symlink():raise ValueError('Symlink is not package source')
  if not p.is_file():continue
  if '.test.' in p.name or p.name.endswith('.spec.js'):continue
  if p.name not in {'manifest.json','README.md'} and p.suffix not in ALLOWED_SUFFIX:continue
  if p.stat().st_size>2_000_000:raise ValueError('Unexpected large runtime asset')
  files.append((p,relative))
 if not files:raise ValueError('Empty package')
 output.parent.mkdir(parents=True,exist_ok=True);tmp=output.with_suffix(output.suffix+'.tmp')
 try:
  with zipfile.ZipFile(tmp,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
   for p,relative in files:
    entry=zipfile.ZipInfo('waypoint-companion/'+relative.as_posix(),date_time=(1980,1,1,0,0,0))
    entry.external_attr=0o100644<<16;entry.compress_type=zipfile.ZIP_DEFLATED
    z.writestr(entry,p.read_bytes())
  os.replace(tmp,output)
 finally:
  if tmp.exists():tmp.unlink()
 return {'name':manifest['name'],'version':manifest['version'],'fileCount':len(files),'bytes':output.stat().st_size,'sha256':hashlib.sha256(output.read_bytes()).hexdigest(),'archive':str(output)}

def main():
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('--source',type=Path,default=ROOT/'extensions/waypoint-companion')
 parser.add_argument('--output',type=Path,default=ROOT/'downloads/waypoint-companion.zip')
 a=parser.parse_args();print(json.dumps(package(a.source,a.output),sort_keys=True))
if __name__=='__main__':main()
