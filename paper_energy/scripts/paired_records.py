"""Read the paired experiment archives and independently reconstruct the scores."""
import numpy as np
import pandas as pd
from plot_style import data_file
METHODS = ['LLMBO-MO','BO','STAGE-BO','qLogEHVI','MOBO-OSD','JES-LB']
ARMS = {'A00':'BO', 'A10':'WarmStart + BO','A01':'BO + Region','A11':'LLMBO-MO'}
def read(name):
    return pd.read_csv(data_file(name + '.csv'),float_precision='round_trip')
def subset(df):
    df=df.copy()
    df['method']=df.method.replace({'Full framework':'LLMBO-MO'})
    return df[df.method.isin(METHODS)].copy()

def optimizers():
    a=subset(read('all12_per_seed_results')).set_index(['method','seed']).sort_index()
    h=subset(read('raw_hv_trajectories_12seeds')).pivot(
        index=['method','seed'], columns='dfn_calls', values='cumulative_hv').sort_index()
    assert a.index.equals(h.index) and h.shape==(72,67)
    assert (h.columns==np.arange(0,199,3)).all()
    assert np.all(np.diff(h.values,axis=1)>=-1e-12)
    assert all(h.loc[m].index.equals(h.loc['BO'].index) for m in METHODS)
    for k,v in [('final_hv',h[198]),('full_budget_hv_auc',h.iloc[:,:-1].mean(axis=1)),
                ('early10_hv_auc',h.loc[:,48:75].mean(axis=1))]:
        np.testing.assert_allclose(v,a[k],rtol=0,atol=5e-12,err_msg=k)
    c=subset(read('mean_hv_trajectories_12seeds')).set_index(['method','dfn_calls']).sort_index()
    for m in METHODS:
        np.testing.assert_allclose(c.loc[m].mean_hv,h.loc[m].mean(),atol=5e-12)
        np.testing.assert_allclose(c.loc[m].sample_sd,h.loc[m].std(),atol=5e-12)
    return a,h

def front(points):
    """Strictly decreasing lower envelope in voltage-temperature error space."""
    xy=np.asarray(points)
    xy=xy[np.lexsort((xy[:,1],xy[:,0]))]
    return xy[np.r_[True,np.diff(np.minimum.accumulate(xy[:,1]))<0]]

def area(xy):
    unit=front(xy)/[100,1]
    u=unit[(unit<1).all(axis=1)]
    return np.sum((1-u[:,0])*(np.r_[1,u[:-1,1]]-u[:,1]))

def best(xy):
    u=xy/[100.,1.]
    score=u.max(axis=1)+.05*u.sum(axis=1)
    return xy[np.argmin(score)]

def ablations():
    a,h=optimizers()
    ids=h.loc['BO'].index
    b=read('per_seed_metrics')
    b=b[b.seed.isin(ids)].set_index(['arm','seed']).sort_index()
    c=read('candidate_trajectories')
    c=c[c.seed.isin(ids)].copy()
    c['mV']=c.candidate_U_RMSE_V*1000
    assert c.valid.all() and len(c)==48*66 and len(b)==48
    check=read('auc_axes_and_recomputed_values').set_index(['arm','seed']).sort_index()
    def pair(q):
        return q[['mV','candidate_T_RMSE_K']].to_numpy()
    for (arm,id_),s in c.groupby(['arm','seed']):
        s=s.sort_values('cumulative_DFN')
        log=b.loc[(arm,id_)]
        assert len(s)==66 and np.all(s.cumulative_DFN==np.arange(3,199,3))
        ref=check.loc[(arm,id_)]
        obs=pair(s)
        expected=np.array([area(obs[:16]),area(obs),*best(obs)])
        np.testing.assert_allclose(expected,[ref.HV_at_init_complete, log.HV_at_198_DFN_calls,
                    log.representative_voltage_RMSE_mV,log.representative_temperature_RMSE_K],
                    rtol=0,atol=1e-11)
        if arm in ['A11','A00']:
            np.testing.assert_allclose(h.loc[(ARMS[arm],id_)].values[1:],s.HV,atol=1.e-12)
    b['initial_hv']=check.HV_at_init_complete
    for x,y in [('A00','A01'),('A10','A11')]:
        np.testing.assert_allclose(b.loc[x,'initial_hv'],b.loc[y,'initial_hv'],atol=1e-12)
    fronts={arm:front(pair(c[c.arm==arm])) for arm in ARMS}
    return b,fronts

if __name__=='__main__':
    b,f=ablations()
    for k,v in f.items(): print(k,len(v),best(v),area(v))
