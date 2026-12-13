"""Verify sensitivity, recovery and extrapolation results in the article."""
from plot_style import data_file
import numpy as np
import pandas as pd

METHODS = ['BO', 'LLMBO-MO']
THERMAL = ['C_th', 'G_th']
PARAMETERS = ['eps_s_n', 'eps_s_p', *THERMAL, 'D_s_n_ref', 'D_s_p_ref']
LABELS = [r'$\varepsilon_{s,n}$', r'$\varepsilon_{s,p}$', r'$C_{\mathrm{th}}$',
          r'$G_{\mathrm{th}}$', r'$D_{s,n}^{\mathrm{ref}}$', r'$D_{s,p}^{\mathrm{ref}}$']
RATES = [0.5, 1., 2.]
T_FIT, T_END = 60, 600


def thermal_sensitivities():
    """RMS of the central difference w.r.t. log parameter, including t=0."""
    raw = pd.read_csv(data_file('sensitivity.csv'))
    grid = raw[raw.time_s <= T_FIT].pivot(index=['rate','parameter','time_s'],
                                           columns='factor',values='predicted_T')
    assert len(grid.columns) == 2 and grid.notna().all().all()
    low, high = grid.columns
    np.testing.assert_allclose([low,high], [0.99,1.01])
    assert set(grid.index) == {(r,p,t) for r in RATES for p in THERMAL
                              for t in range(0,T_FIT+1,10)}
    diff = (grid[high]-grid[low])/(high-low)
    return np.sqrt(diff.pow(2).groupby(level=['rate','parameter']).mean()).unstack()


def recovery(ids):
    """Absolute fractional errors in percent; absolute log-ratios in decades."""
    p = pd.read_csv(data_file('parameter_recovery_per_run.csv'))
    p = p[p.method.isin(METHODS)].copy()
    assert p.groupby(['method','seed']).size().eq(len(PARAMETERS)).all()
    assert p[['method','seed','representative_id']].drop_duplicates().set_index(
        ['method','seed']).sort_index().equals(ids)
    ratio = p.estimate/p.reference
    np.testing.assert_allclose(np.abs(ratio-1)*100,p.absolute_relative_error_pct,atol=1e-10)
    np.testing.assert_allclose(np.abs(np.log10(ratio)),p.absolute_log10_error,atol=1e-10)
    p['error'] = np.where(p.parameter.isin(PARAMETERS[-2:]),np.abs(np.log10(ratio)),
                          np.abs(ratio-1)*100)
    e = p.pivot(index='seed',columns=['method','parameter'],values='error')
    assert e.shape == (12,12) and e.notna().all().all()
    return e.mean().unstack().loc[METHODS,PARAMETERS],e.std(ddof=1).unstack().loc[METHODS,PARAMETERS]


def prediction():
    """Use all matched runs. Compute RMSE within rate before averaging rates."""
    d = pd.read_csv(data_file('trajectories.csv'))
    d = d[d.method.isin(METHODS)].copy()
    ids = d[['method','seed','representative_id']].drop_duplicates().set_index(
        ['method','seed']).sort_index()
    assert len(ids) == 24 and ids.index.is_unique
    assert d.groupby('method').seed.nunique().eq(12).all() and d.seed.nunique()==12
    assert set(d.rate)==set([*RATES,1.5])
    grid=d.pivot(index=['method','seed','rate'],columns='time_s',values='predicted_T')
    assert grid.shape[0] == 2*12*4 and grid.notna().all().all()
    assert set(grid.columns)==set(range(0,T_END+1,10))
    d['K'] = d.predicted_T-d.reference_T
    d['mV'] = (d.predicted_V-d.reference_V)*1000
    np.testing.assert_allclose(d.K,d.residual_K,atol=1e-10)
    np.testing.assert_allclose(d.mV,d.residual_mV,atol=1e-9)
    archived = pd.read_csv(data_file('by_seed.csv'))
    summaries = pd.read_csv(data_file('paired_vs_BO.csv'))

    def paired(mask,scope,unit):
        squared=d[mask].assign(sq=lambda x:x[unit]**2)
        per_rate = np.sqrt(squared.groupby(['seed','method','rate']).sq.mean())
        e = per_rate.groupby(level=['seed','method']).mean().unstack()[METHODS]
        assert e.shape == (12,2) and e.notna().all().all()
        check = archived[archived.scope==scope].pivot(
            index='seed',columns='method',values='rmse_'+unit)
        np.testing.assert_allclose(e,check.loc[e.index,METHODS],rtol=1e-8,atol=1e-9)
        summary = summaries[(summaries.scope==scope)&(summaries.unit==unit)].iloc[0]
        np.testing.assert_allclose(e.mean(),[summary.BO_mean,summary.LLMBO_MO_mean])
        assert (e[METHODS[1]] < e[METHODS[0]]).sum() == summary.wins
        return e

    long = paired(d.rate.isin(RATES)&(d.time_s>T_FIT),'time_60_600','K')
    held = {u: paired((d.rate==1.5)&(d.time_s<=T_FIT),'rate_0_60',u) for u in ['K','mV']}
    # Select one matched pair symmetrically, before looking at any rate-specific trace.
    index = long.sub(long.mean()).pow(2).sum(axis=1).idxmin()
    print('Nearest paired observation',index,'paired RMSEs',long.loc[index].to_dict())
    return long,held,d[d.seed==index].sort_values('time_s'),ids


def change(series):
    return 100*(series[METHODS[1]]/series[METHODS[0]]-1)
