from tools.tread.guard import verdict


def test_guard_never_grants_release():
    base = dict(scale=.24, speed=12, tilt=179, end_deg=-179, events=[112,182,300],
                slide_m=23, margin=.22, gain=.38, curb=True, substeps=4)
    rates = [dict(base, substeps=i) for i in (8,16)]
    trials = rates+[dict(base,gain=g) for g in (.36,.37,.39,.40)]
    trials.append(dict(base,curb=False,end_deg=0,events=[112,None,None]))
    corrected = [dict(row,coupled=True) for row in [base]+rates]
    clean = {'wheels':{k:{'barrier_inside_point_samples':0} for k in ('FL','FR','RL','RR')}}
    assert verdict(trials,base,corrected,clean,True)['decision']=='independent_review_required'
    rates[1]['tilt']=92
    check = verdict(trials,base,corrected,clean,False)
    assert check['decision']=='reject'
    assert set(check['reasons'])=={'integration_not_stable','visual_veto'}
    assert verdict([],base,[],clean,True)['decision']=='reject'
