from pathlib import Path
import hashlib,json,os,tempfile,time
ROOT=Path(__file__).resolve().parent
PROJECT=ROOT.parents[1]
def read(p):
 try:return json.loads(Path(p).read_text())
 except FileNotFoundError:return {}
def write(p,d):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);fd,n=tempfile.mkstemp(dir=p.parent,prefix=p.name+'.')
 with os.fdopen(fd,'w') as f:json.dump(d,f,ensure_ascii=True,indent=2);f.write('\n');f.flush();os.fsync(f.fileno())
 Path(n).replace(p)
def sha(p):
 with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def rows(p,repair=False):
 p=Path(p)
 if not p.exists():return []
 b=p.read_bytes();end=b.rfind(b'\n')+1
 if repair and end<len(b):(p.parent/(p.name+f'.fragment-{time.time_ns()}')).write_bytes(b[end:]);p.write_bytes(b[:end])
 a=[json.loads(s) for s in b[:end].split(b'\n') if s.strip()]
 return a
def identity(pid):
 try:
  a=Path(f'/proc/{pid}/stat').read_text().rsplit(')',1)[1].split();return dict(pid=pid,start_ticks=a[19],state=a[0])
 except FileNotFoundError:return {}
def live(d):
 a=identity(d.get('pid',-1));return bool(a) and a['state']!='Z' and a['start_ticks']==d.get('start_ticks')
