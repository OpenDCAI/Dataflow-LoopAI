"""Load unmodified official package exports and its relative few-shot assets."""
import boot,os,sys
from boot import VENDOR

def load_exports():
 previous=os.getcwd()
 try:
  os.chdir(VENDOR)
  for name in ['lcb_runner.prompts','lcb_runner.evaluation']:
   module=sys.modules[name]
   file=VENDOR.joinpath(*name.split('.'))/'__init__.py'
   exec(compile(file.read_text(),str(file),'exec'),module.__dict__)
 finally:os.chdir(previous)
