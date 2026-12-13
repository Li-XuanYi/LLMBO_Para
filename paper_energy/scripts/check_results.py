"""Validate the figures and reported results against the actual paired evaluations."""
from pathlib import Path
import re, hashlib, json, fitz, sys
import numpy as np
import pandas as pd
from plot_style import ROOT, FIGURES
from paired_records import *
import plot_backend as pb, thermal_records as phys
def digest(b):return hashlib.sha256(b).hexdigest()
def readtext(f):return f.read_text(encoding='utf-8-sig')
def check():
    a,h=optimizers()
    b,pf=ablations()
    archive=read('candidate_trajectories')
    def scaled(q):
        return q[['candidate_U_RMSE_V','candidate_T_RMSE_K']].to_numpy()/[.1,1.]
    reference=front(scaled(archive[archive.valid]))
    recorded=read('per_seed_metrics').set_index(['arm','seed'])
    igds=[]
    for ix,group in archive.groupby(['arm','seed']):
        arr=front(scaled(group[group.valid]))
        igd=np.linalg.norm(np.maximum(arr[None,:,:]-reference[:,None,:],0),axis=2).min(axis=1).mean()
        igds.append(abs(igd-recorded.loc[ix,'IGD_plus']))
    assert len(igds)==120 and max(igds)<1e-12
    print('Reconstructed IGD+ for 120 archives, max absolute difference',max(igds))
    sections=ROOT/'sections'
    ms=readtext(sections/'04_experiments.tex')
    tab={f.stem:readtext(f) for f in (sections/'generated').glob('*.tex')}
    assert 'TODO(fig-sync)' not in ms and 'selected_results' not in ms
    for name in tab:assert ('generated/'+name+'.tex') in ms
    def present(text,values):
        for v in values:
            assert v in text,('missing value',v)
    def formatted_table(label,rows,fields):
        data=[r for r in tab[label].splitlines() if r.startswith(tuple(rows.keys()))]
        assert len(data)==len(rows)
        for name,group in rows.items():
            row=next(r for r in data if r.startswith(name+' &'))
            for col,nd in fields:
                present(row,[f'{group[col].mean():.{nd}f}',f'{group[col].std(ddof=1):.{nd}f}'])
    formatted_table('optimizer_summary',{m:a.loc[m] for m in METHODS},
        [('early10_hv_auc',4),('full_budget_hv_auc',4),('final_hv',4),
         ('voltage_rmse_mV',3),('temperature_rmse_K',5)])
    var={m:b.loc[r] for r,m in ARMS.items()}
    formatted_table('ablation_summary',var,[('HV_at_198_DFN_calls',4),('IGD_plus',4)])
    formatted_table('ablation_additional_summary',var,
        [('representative_'+sig+'_'+kind+'_'+unit,nd) for kind in ['RMSE','MAE']
         for sig,unit,nd in [('voltage','mV',3),('temperature','K',5)]])
    out,held,pred,ids=phys.prediction()
    recovery,rsd=phys.recovery(ids)
    for j in phys.PARAMETERS:
        precision=3 if j.startswith('D_s') else 2
        for stat in [recovery,rsd]:
            present(tab['parameter_recovery_summary'],[f'{v:.{precision}f}' for v in stat[j]])
    vals=[f'{x:.3f}' for x in phys.thermal_sensitivities().loc[[.5,2]].values.ravel()]
    changes=[f'{-phys.change(recovery[j]):.1f}' for j in phys.THERMAL]
    long_vals=[f'{v:.3f}' for v in out.mean()]+[f'{-phys.change(out.mean()):.1f}']
    held_vals=[f'{-phys.change(x.mean()):.1f}' for x in held.values()]
    present(ms,vals+changes+long_vals+held_vals)
    present(ms,[f'{x:.2f}' for x in pred[(pred.rate==2)&(pred.time_s==600)].residual_K])
    for kind,places in [('K',5),('mV',3)]:present(ms,[f'{x:.{places}f}' for x in held[kind].mean()])
    for f in ('abstract','05_conclusion'):
        content=readtext(sections/(f+'.tex'))
        present(content,long_vals[:2]+[f'{recovery.loc["LLMBO-MO",j]:.2f}' for j in phys.THERMAL])
    for method in ('LLMBO-MO','BO'):
        present(ms,[f'{a.loc[method,k].mean():.4f}' for k in ('early10_hv_auc','full_budget_hv_auc','final_hv')])
        present(ms,[f'{a.loc[method,k].mean():.{n}f}' for k,n in [('voltage_rmse_mV',3),('temperature_rmse_K',5)]])
    for k in ['temperature_rmse_K','voltage_rmse_mV']:
        ch=f"{100*(1-a.loc['LLMBO-MO',k].mean()/a.loc['BO',k].mean()):.1f}"
        for content in [ms,readtext(sections/'abstract.tex'),readtext(sections/'05_conclusion.tex')]:
            present(content,[ch])
    assert (b.loc['A11'].min_voltage_RMSE_mV < b.loc['A10'].min_voltage_RMSE_mV).sum()==9
    assert (b.loc['A11'].HV_at_198_DFN_calls > b.loc['A10'].HV_at_198_DFN_calls).sum()==6
    for k in ['A10','A11']:
        present(ms,[f'{pf[k][:,0].min():.3f}',f'{b.loc[k].min_voltage_RMSE_mV.mean():.3f}',
                    f'{b.loc[k].IGD_plus.mean():.4f}',f'{b.loc[k].representative_temperature_RMSE_K.mean():.5f}'])
    count=lambda name:int((a.loc['LLMBO-MO',name]>a.loc['BO',name]).sum())
    assert (count('full_budget_hv_auc'),count('final_hv'))==(12,11)
    assert (out['LLMBO-MO']<out['BO']).sum()==9
    print('Verified 5 result tables, objective means, paired counts, local sensitivities and representative traces')
    from rebuild import verify
    verify()
    bases=['framework','optimizer_comparison','ablation_six_metrics','A11_radar','A11_route_comparison_heatmap']
    sheets={}
    with fitz.open(FIGURES/'framework.pdf') as doc:
        assert len(doc)==1 and len(doc[0].get_images(full=True))==1
    for nm in bases[1:]:
        f=FIGURES/(nm+'.pdf')
        svg=readtext(f.with_suffix('.svg'))
        assert '<image' not in svg and '<text' in svg
        with fitz.open(f) as doc:
            page=doc[0]
            assert len(doc)==1 and not page.get_images(full=True)
            fonts=page.get_fonts()
            assert all(z[2]=='Type0' and doc.extract_font(z[0])[3] for z in fonts)
            boxes=[span['bbox'] for block in page.get_text('dict')['blocks']
                    for line in block.get('lines',[]) for span in line['spans']]
            clearance=min(min(x,y,page.rect.width-x2,page.rect.height-y2) for x,y,x2,y2 in boxes)
            assert clearance>0
            sheets[nm]=page.get_text()
            print(nm,'all-vector, embedded fonts',len(fonts),'text clearance (pt)',round(clearance,2))
    present(sheets[bases[1]],['Final HV','Cumulative HV','DFN evaluations',*METHODS])
    present(sheets[bases[2]],[f'{b.loc[arm,k].mean():.{n}f}' for arm in ARMS for k,n in [
        ('HV_at_198_DFN_calls',4),('representative_voltage_RMSE_mV',3),('representative_temperature_RMSE_K',5)]])
    scores=pb.scale_scores(pb.cohort_means())
    assert scores.shape==(6,5) and scores.max().eq(1).all() and scores.min().eq(0).all()
    heat=[]
    for k,row in pb.read_means().loc[list(pb.NAMES)].iterrows():
        name=pb.NAMES[k]
        present(sheets[bases[3]],[name])
        present(sheets[bases[4]],[name])
        heat.extend(f'{v:.{n}f}' for v,n in zip(row.values[1:4],[4,3,5]))
        present(tab['llm_cost_summary'],[name,f'{row.latency:.1f}'])
    assert '\n'.join(heat) in sheets[bases[4]]
    build = ROOT / 'tmp' / 'build'
    # TeX can wrap long paths in the middle of a multibyte character.
    log = (build / 'main.log').read_text(encoding='utf-8', errors='replace')
    aux = readtext(build / 'main.aux')
    assert not re.search(r'Overfull|Missing character:|undefined references|Citation .+ undefined|Label\(s\) may have changed|multiply defined',log)
    assert aux.count(r'\bibcite{')==35
    with fitz.open(ROOT/'main.pdf') as doc:
        full='\n'.join(page.get_text() for page in doc)
        assert 'Appendix' not in full and '??' not in full and '\ufffd' not in full
        assert sum(len(p.get_images(full=True)) for p in doc) == 1
        printed=[(i+1,q) for i,p in enumerate(doc) for q in p.get_xobjects() if q[2]==0]
        assert len(printed)==5
        for nm,(no,q) in zip(bases,printed):
            with fitz.open(FIGURES/(nm+'.pdf')) as f:
                assert doc.xref_stream(q[0])==f[0].read_contents()
        print('Manuscript:',len(doc),'pages, exact figure streams on pages',[p for p,q in printed])
    print('PASS')
if __name__=='__main__': check()
