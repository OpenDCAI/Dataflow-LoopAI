from pathlib import Path
import hashlib,json,os,tempfile,time
ROOT=Path(__file__).resolve().parent;PROJECT=Path(os.environ.get('LOOPAI_JUDGER_PROJECT_ROOT') or json.loads((ROOT/'runtime_paths.json').read_text())['project_root'])
def read(p):
 try:return json.loads(Path(p).read_text())
 except FileNotFoundError:return {}
def write(p,value):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);fd,n=tempfile.mkstemp(prefix=p.name+'.',suffix='.tmp',dir=p.parent)
 with os.fdopen(fd,'w') as f:json.dump(value,f,ensure_ascii=False,indent=2);f.write('\n');f.flush();os.fsync(f.fileno())
 Path(n).replace(p)
def sha(p):
 h=hashlib.sha256()
 with Path(p).open('rb') as f:
  for b in iter(lambda:f.read(8*1024*1024),b''):h.update(b)
 return h.hexdigest()
def rows(p):
 result=[]
 if not Path(p).exists():return result
 for l in Path(p).read_text().splitlines():
  try:result.append(json.loads(l))
  except ValueError:pass
 return result
def identity(pid):
 try:
  a=Path(f'/proc/{pid}/stat').read_text().rsplit(')',1)[1].split();return dict(pid=pid,start_ticks=a[19],state=a[0])
 except FileNotFoundError:return {}
def live(job):
 p=identity(job.get('pid',-1));return bool(p) and p['state']!='Z' and p['start_ticks']==job.get('start_ticks')
