"""Independent arithmetic gate for the sealed inverse-calibration experiment.

Consumes raw measurements, never calls a proposal, changes ancestry or releases
a production phase. Trusted inputs are the pre-opening manifest and the task log.
"""
from math import isfinite, isclose, fsum

def require(ok, message):
    if not ok:
        raise ValueError(message)

def number(x):
    require(type(x) in (float, int) and isfinite(x), 'non-finite measurement')
    return x

def metrics(group, arm):
    rows=group['scores'][arm]['trials']
    tasks=group['tasks']
    require(len(rows)==len(tasks)==16, 'unequal budget')
    errors=[]
    for task,v in zip(tasks,rows):
        require(8 <= number(v['proposal_kn']) <= 28, 'outside bracket')
        e=abs(number(v['measured_mm'])-number(task['public'][4]))
        require(isclose(e,number(v['error']),abs_tol=1e-10,rel_tol=0), 'invalid error')
        errors.append(e)
    result=dict(mean=fsum(errors)/len(errors),worst=max(errors),hits=sum(e<=1 for e in errors))
    for key,value in result.items():
        require(isclose(value,number(group['scores'][arm][key]),abs_tol=1e-10,rel_tol=0),'bad aggregate')
    return result

def regressions(scores, lineage):
    reasons=[]
    if len(set(lineage))!=len(lineage) or len(lineage)<3:
        reasons.append('insufficient_lineage')
    for old,new in zip(lineage,lineage[1:]):
        a,b=scores[old],scores[new]
        if a['mean']<=0 or b['mean']>.98*a['mean']:reasons.append(new+'.mean')
        if b['worst']>a['worst']:reasons.append(new+'.worst')
        if b['hits']<a['hits']:reasons.append(new+'.hits')
    return reasons

def audit(development, test):
    for tag in ('recursive','reset'):
        branch=development[tag]
        chain=['linear']
        for h in branch['history']:
            require(chain[-1]==h['parent'],'invalid parent')
            a,b=h['before'],h['after']
            passes=a['mean']>0 and b['mean']<=.98*a['mean'] and b['worst']<=a['worst']
            require(h['accepted'] is passes,'invalid development handoff')
            if passes:chain.append(h['candidate'])
        require(chain==branch['chain'],'invalid ancestry')
    chain=development['recursive']['chain']
    controls=['linear','fixed',development['reset']['chain'][-1]]
    names=set(chain+controls+['ancestor','old1','old2','transplant1','transplant2'])
    require(set(test['groups'])=={'same','shift'},'missing split')
    require(test['queries']==32*(len(names)+3),'query count')
    report={}
    seen={tuple(t['public']) for t in development['train']+development['aux']+sum(development['checks'],[])}
    for split,g in test['groups'].items():
        require(set(g['scores'])==names,'arm set')
        for t in g['tasks']:
            pub=tuple(t['public'])
            require(len(pub)==5 and pub not in seen,'duplicate or contaminated task')
            seen.add(pub)
            require(t['hz']==(4800 if split=='same' else 9600),'incorrect clock')
        scores={n:metrics(g,n) for n in sorted(names)}
        last=scores[chain[-1]]
        reasons=regressions(scores,chain)
        for k in controls:
            if last['mean']>=scores[k]['mean']:reasons.append('control.'+k)
        reasons+=regressions(scores,['ancestor','transplant1','transplant2'])
        if scores['transplant2']['mean']>.98*scores['old2']['mean']:
            reasons.append('transfer.vs_old')
        report[split]=dict(scores=scores,failed=reasons)
    passed=all(not v['failed'] for v in report.values())
    return dict(proposal_evidence=passed,groups=report,phase_release=False)
