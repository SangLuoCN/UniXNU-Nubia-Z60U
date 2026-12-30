import gpu_preflight26 as g
nodes={p:{} for p in g.REQUIRED};nodes['/firmware/qcom_scm']={'compatible':g.SCM}
assert g.topology(nodes)['ready']
for p in g.REQUIRED:
 bad=dict(nodes);del bad[p];r=g.topology(bad)
 assert not r['ready'] and r['missing_nodes']==[p]
for value in [b'',b'qcom,scm\0',b'qcom,scm-v1.1\0',b'qcom,scm-v1.1\0qcom,scm']:
 bad=dict(nodes);bad['/firmware/qcom_scm']={'compatible':value}
 assert not g.topology(bad)['ready']
print('PASS complete GPU topology; each missing dependency and incomplete SCM metadata rejected')
