"""Effect-specific evidence and interpretation. Inputs already grouped in plan order."""
import numpy as np
from scipy import stats
from collections import Counter

def ranks(a,b,paired,alpha,m,seed):
    if paired:
        d=a-b
        d=d[d!=0]
        if not len(d):return dict(reason='all differences zero',zero_pairs=len(a))
        tied=len(set(abs(d)))<len(d)
        method='exact' if len(d)<=50 and not tied else 'asymptotic'
        try:z=stats.wilcoxon(d,method=method,alternative='two-sided',correction=False)
        except ValueError:
            if method!='asymptotic':raise
            z=stats.wilcoxon(d,method='approx',alternative='two-sided',correction=False)
        if tied and len(d)<=30:
            # Double the midranks to retain half-integers. Enumerate sign sums by convolution.
            weights=np.rint(2*stats.rankdata(abs(d))).astype(int)
            ways=Counter({0:1})
            for w in weights:
                ways.update({v+w:n for v,n in ways.items()})
            observed=abs(int(np.sign(d)@weights))
            exact=sum(n for v,n in ways.items() if abs(2*v-sum(weights))>=observed)/2**len(d)
            method='exact conditional signs with midranks'
        def effect(x,y):
            v=x-y
            w=stats.rankdata(np.where(v==0,np.nan,abs(v)),axis=1,nan_policy='omit')
            return np.nansum(np.sign(v)*w,axis=1)/np.nansum(w,axis=1)
        r=dict(method='Wilcoxon',statistic=z.statistic,zero_pairs=len(a)-len(d),nonzero=len(d))
    else:
        tied=len(set(np.r_[a,b]))<len(a)+len(b)
        method='exact' if min(len(a),len(b))<=8 and not tied else 'asymptotic'
        if np.ptp(np.r_[a,b])==0:return dict(reason='no variation')
        z=stats.mannwhitneyu(a,b,method=method,alternative='two-sided',use_continuity=True)
        def effect(x,y):
            n=x.shape[1]
            u=stats.rankdata(np.hstack((x,y)),axis=1)[:,:n].sum(axis=1)-n*(n+1)/2
            return 2*u/(n*y.shape[1])-1
        r=dict(method='Mann-Whitney',U=z.statistic)
        if tied:
            from math import comb
            from itertools import combinations
            n,m2=len(a),len(b)
            N=n+m2
            count=comb(N,min(n,m2))
            if count<=100000:
                ranks2=np.rint(2*stats.rankdata(np.r_[a,b])).astype(int).tolist()
                observed=abs(sum(ranks2[:n])-n*(N+1))
                k=min(n,m2)
                extreme=sum(abs(sum(sample)-k*(N+1))>=observed for sample in combinations(ranks2,k))
                exact=extreme/count
                method='exact conditional label permutation, absolute centered U'
                r.update(permutations=count,extreme=extreme,assumption='exchangeable observations under identical distributions')

    estimate=effect(a[None,:],b[None,:])[0]
    p=exact if method.startswith('exact conditional') else z.pvalue
    r.update(algorithm=method,ties=tied,p=p,p_bonferroni=min(1.,m*p),
             rank_biserial=estimate,bootstrap_seed=seed,bootstrap_B=4000)
    rng=np.random.default_rng(seed)
    draws=[]
    with np.errstate(invalid='ignore',divide='ignore'):
        for i in range(40):
            ix=rng.integers(len(a),size=(100,len(a)))
            iy=ix if paired else rng.integers(len(b),size=(100,len(b)))
            draws.extend(effect(a[ix],b[iy]))
    valid=np.asarray([v for v in draws if np.isfinite(v)])
    r['undefined_draws']=4000-len(valid)
    if len(valid)>=3800 and np.ptp(valid)>0 and min(len(a),len(b))>=5:
        r['exploratory_percentile_ci']=np.quantile(valid,[alpha/2,1-alpha/2]).tolist()
        r['pointwise_level']=1-alpha
    else:r['ci_warning']='small sample, degenerate or >5% undefined; no reliable bootstrap interval'
    return r

def diagnostics(c,data,audit,result):
    paired=c['design']=='paired'
    alpha=c['alpha']
    flow=[]
    for g,x in zip(c['groups'],data):
        members=[r for r in audit if r['group']==g]
        flow.append(dict(group=g,raw_n=len(members),actions=Counter(t['action'] for t in members),
                         missing_raw=sum(t['raw'] is None or str(t['raw']).strip() in c['missing'] for t in members),
                         included_rows=[t['row'] for t in members if t['action']=='include']))
    result['flow']=flow
    result['design_evidence']=c.get('independence','unconfirmed')
    result['family_size']=len(result['comparisons'])
    result['interpretations']=[]
    for j,r in enumerate(result['comparisons']):
        i,k=[c['groups'].index(r[z]) for z in ('first','second')]
        a,b=data[i],data[k]
        warnings=[]
        if not c.get('independence','').strip():warnings.append('独立性依据未提供，暂停总体推断')
        if any(t['group'] in [r['first'],r['second']] and 'IQR_keep' in t['flags'] for t in audit):
            warnings.append('存在保留的箱线图异常值，需复核来源及敏感性')
        if any(flow[v]['raw_n']!=len(data[v]) for v in (i,k)):warnings.append('存在排除记录，需检查选择偏差')
        samples=[result['difference_diagnostics']] if paired else [result['groups'][v] for v in (i,k)]
        for s in samples:
            if not s.get('shapiro'):warnings.append('正态诊断不可用，检查样本数、常数组或超范围')
            elif s['shapiro']['p']<alpha:warnings.append('正态性诊断提示偏离')
        if min(len(a),len(b))<10:warnings.append('小样本，分布诊断与区间稳定性有限')
        if not paired and result.get('brown_forsythe',{}).get('p',1)<alpha:
            warnings.append('全组方差齐性存疑，不能假定等方差')
        q=r.get('rank',r)
        claim=dict(index=j,order=[r['first'],r['second']],n=[len(a),len(b)],warnings=list(dict.fromkeys(warnings)))
        if 'reason' in q:claim.update(status='unavailable',reason=q['reason'])
        else:
            adjusted=q['p_bonferroni']
            claim.update(status='conditional' if warnings else 'check_design',method=q['method'],
                         p=q['p'],p_adjusted=adjusted,alpha=alpha,
                         decision='达到预设校正阈值' if adjusted<alpha else '未达到校正阈值，不能据此认定等效')
            if 'rank' in r:
                claim.update(estimand='rank-biserial',estimate=q['rank_biserial'],unit='dimensionless',
                             interval=q.get('exploratory_percentile_ci'),scope='exploratory pointwise only',
                             caveat='秩检验与重采样区间不互为反演，不能解释成均值或中位数差')
            else:
                lo,hi=r['ci']
                claim.update(estimand='mean difference',estimate=r['difference'],unit=c['unit'],
                             interval=r['ci'],scope='Bonferroni simultaneous',family_confidence=1-alpha,
                             individual_confidence=r['confidence'],df=r['df'],se=r['se'])
                # Influence on the estimate, not a data-driven exclusion rule.
                if paired:
                    d=a-b
                    loo=(d.sum()-d)/(len(d)-1)
                else:
                    loo=np.r_[(a.sum()-a)/(len(a)-1)-b.mean(),a.mean()-(b.sum()-b)/(len(b)-1)]
                claim['leave_one_out']=dict(minimum=loo.min(),maximum=loo.max(),
                    unit='complete pair' if paired else 'observation',
                    sign_unstable=bool(np.any(np.sign(loo)!=np.sign(r['difference']))))
                if claim['leave_one_out']['sign_unstable']:claim['warnings'].append('逐一留出后方向不稳定')
                bound=c.get('important')
                claim['practical']='阈值未预设，实际意义未确定'
                if bound is not None:
                    claim['threshold_source']=c['important_ref']
                    claim['threshold']=bound
                    claim['practical']=('区间整体高于正阈值' if lo>bound else '区间整体低于负阈值' if hi<-bound else
                        '区间落在预设小差异带内，未执行等效性检验' if -bound<lo and hi<bound else '区间与阈值相交，实际意义不确定')
        if claim['warnings'] and claim['status']!='unavailable':claim['status']='conditional'
        result['interpretations'].append(claim)
