from pathlib import Path
import os,sys,types,json
ROOT=Path(__file__).resolve().parent
PROJECT=Path(os.environ.get('LOOPAI_JUDGER_PROJECT_ROOT') or json.loads((ROOT/'runtime_paths.json').read_text())['project_root'])
VENDOR=ROOT/'vendor/LiveCodeBench'
sys.path[:0]=[str(ROOT),str(ROOT/'deps'),str(VENDOR),str(PROJECT)]
# Official package __init__ imports unrelated prompts with cwd-relative assets.
# Namespace packages allow importing the unchanged task modules directly.
for name in ['lcb_runner','lcb_runner.prompts','lcb_runner.evaluation','lcb_runner.utils']:
 if name not in sys.modules:
  module=types.ModuleType(name);module.__path__=[str(VENDOR/Path(*name.split('.')))];sys.modules[name]=module
os.environ['OMP_NUM_THREADS']=os.environ['OPENBLAS_NUM_THREADS']=os.environ['MKL_NUM_THREADS']='1'
