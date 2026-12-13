from pathlib import Path
import tempfile,sys,os
with tempfile.TemporaryDirectory() as temp:
    root=Path(temp)
    os.environ.update(HOME=temp,HERMES_HOME=str(root/'.hermes'),HERMES_WEBUI_STATE_DIR=str(root/'state'), HERMES_WEBUI_DISABLE_PROFILE_SYNC="1")
    os.environ.pop('HERMES_WEBUI_GOVERNANCE_POLICY',None)
    sys.path[:0]=[str(Path.cwd()),str(Path(sys.argv[1]).resolve()),str(Path(sys.argv[2]).resolve())]
    from api.governance import loader,changes
    from api.governance.agent_context import _translate_context
    from hermes_cli.dashboard_governance import context
    import broker
    who='one@example.test'; other='two@example.test'
    base={"mode":"enforce","roles":{"reader":{"grants":{"permissions":["chat:use"],"profiles":["default"],
        "mcp":{"servers":["agenda"],"tools":{"agenda":["read","write"]}}}}},
        "bootstrap_admins":[who],"users":{who:{"roles":["owner"]},other:{"roles":["reader"],"access_mode":"role_blacklist"},
        "limited@example.test":{"roles":["admin"],"deny":{"permissions":["governance:write"]}}}}
    loader.save_governance_policy(base)
    tools=broker.Tools({},broker.Voornemens(600))
    actor=broker.Identiteit(who,'Test')
    assert tools.zichtbaar(actor)
    assert not tools.zichtbaar(broker.Identiteit('limited@example.test','No'))
    out=tools.roep("toegang_beheren",actor,{'wie':other,'opdracht':'Blokkeer agenda/write'})
    assert 'Nog niets' in out, out
    policy=loader.get_policy()
    assert not policy.users[other].action_rules
    governance=changes.GovernanceSubject(email=who)
    ls=changes.run(policy,governance,{'op':'list'},'')
    assert len(ls["history"])==1
    resp=changes.run(policy,governance,{'op':'confirm','id':ls['history'][0]['id']},ls['etag'])
    assert resp['sync']==other
    policy=loader.get_policy()
    ctx=_translate_context(context,policy,other,(),'default','test','test')
    assert ctx.access.action_rules[0]['tool']=='write'
    from hermes_cli.dashboard_governance.action_rules import decision
    assert decision(ctx.access,"agenda","write")[0]=='deny'
    assert decision(ctx.access,"agenda","read")[0]=='allow'
    print('broker -> WebUI stored proposal -> WebUI confirm -> Hermes roundtrip verified')

    # Exercise the staged profile script without importing a live configuration.
    from hermes_cli.dashboard_governance.loader import load_governance_policy
    sync_path = Path(sys.argv[3]).resolve() / 'governance_profile_sync.py'
    source = sync_path.read_text()
    import re, time
    source, count = re.subn(r'^_GOVERNANCE_ENGINE_ROOT = .*$', '_GOVERNANCE_ENGINE_ROOT = Path(sys.argv[1]).resolve()', source, flags=re.M)
    assert count == 1
    namespace = {"__name__":"sync_fixture","__file__":str(sync_path)}
    exec(compile(source,str(sync_path),'exec'),namespace)
    base['users'][other]['access_mode']='whitelist'
    for scope in ({"until":int(time.time())+600}, {"project":"atlas","bot":"blue"}, {}):
        rule=dict(server="agenda",tool="read",effect="grant",**scope)
        base['users'][other]['action_rules']=[rule]
        loader.save_governance_policy(base)
        test_policy = load_governance_policy(path=loader.resolve_policy_path())
        access = namespace['permanent_profile_access'](test_policy, other)
        assert ('agenda' in access.grants.mcp_servers) == (not scope)
    print("No persistent provisioning from temporary or scoped rules")
