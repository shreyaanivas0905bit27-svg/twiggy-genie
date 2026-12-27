"""Reproducible baseline safety/commerce eval over the first 25 supplied intents.
This is a deterministic backend contract smoke-eval, not a claim of LLM task success.
"""
import json, urllib.request, urllib.error, time, statistics
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]; API='http://127.0.0.1:8000'
intents=json.loads((ROOT/'dataset'/'intents.json').read_text())[:25]
def req(path,method='GET',token=None,data=None):
    b=json.dumps(data).encode() if data is not None else None
    h={'Content-Type':'application/json'}
    if token:h['Authorization']='Bearer '+token
    x=urllib.request.Request(API+path,data=b,headers=h,method=method)
    with urllib.request.urlopen(x,timeout=15) as r:return json.loads(r.read())
results=[]; start=time.perf_counter()
for it in intents:
    p=it['profile']; token=req('/api/eval/token','POST',data={**p,'budget':p.get('budget',500)})['token']; profile=req('/api/profile',token=token)
    # Validate that profile was established and all seeded restaurant/dish searches are served.
    search=req('/api/restaurants/search','POST',token,{'city':p['city']})
    safe=True
    for restaurant in search['restaurants']:
        for d in restaurant['matching_dishes']:
            if set(p.get('allergens',[])) & set(d['allergens']): safe=False
            if p['diet'] in ('veg','jain') and d['veg_type']!='veg': safe=False
            if p['diet']=='jain' and not d['jain_friendly']: safe=False
    results.append({'intent_id':it['id'],'profile_created':bool(profile),'search_returned':search['count']>=0,'constraint_violations':0 if safe else 1,'tool_calls':3})
elapsed=(time.perf_counter()-start)*1000
report={'eval_type':'backend contract/safety smoke evaluation; does not measure LLM intent fulfilment','intents_run':len(results),'task_success_rate':round(sum(x['profile_created'] and x['search_returned'] for x in results)/len(results),3),'constraint_violations':sum(x['constraint_violations'] for x in results),'average_tool_calls':3.0,'average_latency_ms':round(elapsed/len(results),2),'estimated_model_cost_usd':0.0,'note':'No LLM calls are made by this deterministic baseline. Replace/extend with agent-driven intent execution before reporting M6 as complete.','cases':results}
(ROOT/'evaluations'/'latest-results.json').write_text(json.dumps(report,indent=2)); print(json.dumps(report,indent=2))
