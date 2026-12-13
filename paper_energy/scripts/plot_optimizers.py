"""Original two-panel optimizer comparison using the complete paired cohort.

The canvas, axes, typography and legend coordinates follow the original artwork.
All statistics, including the distributions and pointwise SEM, are recomputed.
"""
from plot_style import FIGURES, PREVIEW
from paired_records import optimizers
import matplotlib as mpl
import matplotlib.pyplot as plt
from matplotlib.colors import to_rgba
from matplotlib.lines import Line2D
from matplotlib.transforms import ScaledTranslation
import numpy as np

ORDER = [
    ('LLMBO-MO', '#0072B2', '-'),
    ('STAGE-BO', '#AA4499', '-.'),
    ('qLogEHVI', '#E69F00', '--'),
    ('MOBO-OSD', '#009E73', '--'),
    ('JES-LB', '#8C6D31', ':'),
    ('BO', '#4D4D4D', '-'),
]
WIDTH, HEIGHT = 737.28, 273.60
OUTPUT = 'optimizer_comparison'


def axes(fig, left, width):
    ax = fig.add_axes([left / WIDTH, 48.24 / HEIGHT, width / WIDTH, 203.04 / HEIGHT])
    ax.grid(axis='y', color='#CBD0D6', linewidth=.7, alpha=.52, zorder=0)
    ax.set_axisbelow(True)
    for tick in ax.get_yticklabels():
        tick.set_transform(tick.get_transform()+ScaledTranslation(0,.17/72,ax.figure.dpi_scale_trans))
    ax.tick_params(length=3.5, width=.85, pad=3.5, colors='#111111')
    for spine in ax.spines.values():
        spine.set_color('#666B70')
        spine.set_linewidth(.85)
    return ax


def offsets(values, dy):
    """Separate near-identical outcomes horizontally, preserving their exact HV."""
    positions = []
    # The deterministic ordering makes the swarm reproducible across renderers.
    options = np.linspace(-.161, .161, 31)
    for idx, y in enumerate(values):
        sep = np.array([min([((x-x0)*37.38)**2 + ((y-y0)*dy)**2
                             for x0,y0 in positions] or [1e3]) for x in options])
        target = .15*np.sin(2.4*idx + .27)
        eligible = options[sep >= 4.33**2]
        chosen = min(eligible, key=lambda x: abs(x-target)) if eligible.size else options[sep.argmax()]
        positions.append((chosen, y))
    return np.array([p[0] for p in positions])


def distribution(ax, runs):
    groups = [np.sort(runs.loc[name,'final_hv'].to_numpy())[::-1] for name,_,_ in ORDER]
    assert all(len(v) == 12 for v in groups)
    indices = np.arange(len(groups))
    boxes = ax.boxplot(groups, positions=indices, widths=.44, patch_artist=True, showfliers=False,
                       medianprops=dict(color='#1F1F1F', linewidth=1.4),
                       whiskerprops=dict(color='#595959', linewidth=.95),
                       capprops=dict(color='#595959', linewidth=.95))
    ax.set_xlim(-.5,5.5)
    ax.set_ylim(.93753,.99862)
    ax.set_yticks([.99,.98,.97,.96,.95,.94])
    ax.set_xticks(indices,[t[0] for t in ORDER], rotation=32, ha='right', fontsize=10)
    for tick in ax.get_xticklabels():
        tick.set_transform(tick.get_transform()+ScaledTranslation(4.75/72,0,ax.figure.dpi_scale_trans))
    for i, ((name,color,_),values) in enumerate(zip(ORDER, groups)):
        boxes['boxes'][i].set(facecolor=to_rgba(color,.17), edgecolor=to_rgba(color,.16), linewidth=.8)
        dx=offsets(values,203.04 / np.ptp(ax.get_ylim()))
        ax.scatter(i+dx,values,s=18,color=color,alpha=.78,edgecolors='none',zorder=4)
        ax.scatter(i,values.mean(),s=41,marker='D',color='#1F1F1F',edgecolors='white',
                   linewidths=.7,zorder=5)
    ax.set_ylabel('Final HV')
    ax.set_title('(a)',loc='left',pad=6,fontweight='bold')


def convergence(ax, runs, trajectories):
    for rank,(name,color,ls) in enumerate(ORDER[::-1]):
        trace = trajectories.loc[name].loc[:,48:198]
        assert trace.shape == (12,51)
        np.testing.assert_allclose(trace[198],runs.loc[name,'final_hv'],rtol=0,atol=1e-12)
        mu = trace.mean().to_numpy()
        sem = trace.std(ddof=1).to_numpy()/np.sqrt(len(trace))
        x = trace.columns.to_numpy()
        proposed = name == 'LLMBO-MO'
        ax.fill_between(x,mu-sem,mu+sem,step='post',color=color,alpha=.15 if proposed else .08,
                        linewidth=0,zorder=1)
        ax.step(x,mu,where='post',color=color,ls=ls,linewidth=2.6 if proposed else 1.6,
                zorder=rank+2)
    ax.set_xlim(48,198)
    ax.set_ylim(.85483,.99583)
    ax.set_xticks([48,78,108,138,168,198])
    ax.set_yticks([.86,.89,.92,.95,.98])
    ax.tick_params(axis='x',pad=3.16)
    ax.set_xlabel('DFN evaluations',labelpad=3.89)
    ax.set_ylabel('Cumulative HV')
    ax.set_title('(b)',loc='left',pad=6,fontweight='bold')


def legend(fig):
    # Keep the two columns of swatches fixed in physical units across backends.
    for i,(name,color,ls) in enumerate(ORDER):
        x = (518.74,620.03)[i//3]
        y = HEIGHT - (174.28 + (i%3)*13.275)
        fig.add_artist(Line2D([x/WIDTH,(x+22.05)/WIDTH],[y/HEIGHT]*2,
                              transform=fig.transFigure,color=color,ls=ls,
                              linewidth=2.6 if i==0 else 1.6,zorder=9))
        fig.text((x+28.35)/WIDTH,(y-3.675)/HEIGHT,name,fontsize=10.5,ha='left',
                 va='baseline',zorder=10)


def main():
    runs,trajectories = optimizers()
    with mpl.rc_context():
        mpl.rcdefaults()
        mpl.rcParams.update({
            'font.family':'serif', 'font.serif':['Times New Roman','STIXGeneral','DejaVu Serif'],
            'font.size':10.5, 'axes.labelsize':11,'axes.titlesize':12.5,
            'xtick.labelsize':10.5, 'ytick.labelsize':10.5, 'text.color':'#111111',
            'axes.labelcolor':'#111111', 'axes.labelpad':6, 'pdf.fonttype':42,
            'ps.fonttype':42, 'svg.fonttype':'none', 'svg.hashsalt':'paired-optimizer',
        })
        fig = plt.figure(figsize=(WIDTH/72,HEIGHT/72), facecolor='white')
        distribution(axes(fig,49.32,224.28),runs)
        convergence(axes(fig,355.90,363.38),runs,trajectories)
        legend(fig)
        FIGURES.mkdir(exist_ok=True,parents=True)
        PREVIEW.mkdir(exist_ok=True,parents=True)
        fig.savefig(FIGURES/(OUTPUT+'.pdf'),metadata={'CreationDate':None})
        fig.savefig(FIGURES/(OUTPUT+'.svg'),metadata={'Date':None})
        fig.savefig(PREVIEW/(OUTPUT+'.png'),dpi=180)
        plt.close(fig)


if __name__=='__main__':
    main()
