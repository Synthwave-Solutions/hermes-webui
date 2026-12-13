import os,sys,tempfile,json,copy
from pathlib import Path
from unittest.mock import patch
root=tempfile.TemporaryDirectory()
os.environ.update(HERMES_HOME=root.name,HERMES_WEBUI_STATE_DIR=root.name,HERMES_WEBUI_DISABLE_PROFILE_SYNC="1")
os.environ.pop("HERMES_WEBUI_GOVERNANCE_POLICY",None)
sys.path.insert(0,str(Path.cwd()))
from tests.test_governance_api import _call, _identity, POLICY,BOOTSTRAP
from api import governance_api
from api.governance.loader import save_governance_policy
raw=copy.deepcopy(POLICY);raw['mode']='enforce'
raw['roles']['viewer']['grants']['mcp']={'servers':['agenda'],'tools':{'agenda':['read','write']}}
raw['users'].pop("viewer@example.test")
raw['users']['noor@example.test']={'roles':['viewer'],'access_mode':'whitelist'}
save_governance_policy(raw)
from api.governance import changes
changes._projects=lambda target:{'p1':{'name':'Atlas','bots':['blue']}}
governance_api._caller_identity=lambda h:_identity(BOOTSTRAP)
for line in sys.stdin:
 d=json.loads(line)
 _,r=_call('/api/governance/changes','POST',d['body'],{'If-Match':d['match'],'X-Governance-Intent':'interactive'})
 print(json.dumps({'status':r.status,'data':r.body}),flush=True)
