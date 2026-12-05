"""Plot the frozen Experiment 3 report without running simulations or LLM APIs."""

from __future__ import annotations

import argparse
import ast
import csv
from datetime import datetime, timezone
import hashlib
import html
import json
from pathlib import Path
import string

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.lines import Line2D
from matplotlib.ticker import MaxNLocator
import numpy as np
from PIL import Image, ImageOps


MODELS = (
    "deepseek-v4.1-flash", "deepseek-v4-pro", "gpt-6.1-sol",
    "glm-5.3-flash", "gemini-4-hydrogen", "grok-4.7",
    "kimi-k3.1-pro", "claude-opus-5-5",
)
LABELS = {
    "deepseek-v4.1-flash": "DeepSeek Flash", "deepseek-v4-pro": "DeepSeek Pro",
    "gpt-6.1-sol": "GPT Sol", "glm-5.3-flash": "GLM Flash",
    "gemini-4-hydrogen": "Gemini Hydrogen", "grok-4.7": "Grok",
    "kimi-k3.1-pro": "Kimi Pro", "claude-opus-5-5": "Claude Opus",
}
STABLE = tuple(m for m in MODELS if m not in ("gpt-6.1-sol", "glm-5.3-flash"))
SEEDS = (192583, 446704, 993676, 713332, 211290)
ARMS = ("A10", "A11")
ARM_LABELS = {"A10": "WarmStart + BO", "A11": "Full framework"}
COLORS = {"A10": "#0072B2", "A11": "#009E73"}
MARKERS = {"A10": "s", "A11": "D"}
WIDTH = 180 / 25.4
BOOTSTRAP_SEED = 20261121
N_BOOTSTRAP = 20000
METRICS = (
    ("HV_at_198_DFN_calls", "Final HV", 1, 6),
    ("HV_AUC_0_198_DFN_calls", "End-to-End HV-AUC", 1, 6),
    ("HV_AUC_rounds_0_10", "Post-Init Early10 HV-AUC", 1, 6),
    ("IGD_plus", "IGD+", -1, 6),
    ("representative_voltage_RMSE_mV", "Voltage RMSE (mV)", -1, 3),
    ("representative_temperature_RMSE_K", "Temperature RMSE (K)", -1, 5),
    ("representative_voltage_MAE_mV", "Voltage MAE (mV)", -1, 3),
    ("representative_temperature_MAE_K", "Temperature MAE (K)", -1, 5),
)
AUC_NOTE = (
    "The common HV reference is (100 mV, 1 K). End-to-End HV-AUC is the "
    "interval-normalized area on DFN calls [0,198], including initialization. "
    "Post-Init Early10 HV-AUC is the interval-normalized area on post-initialization "
    "BO rounds [0,10]. These have different integration origins and are not early "
    "and full prefix means on one axis."
)
SCOPE_NOTE = (
    "Five previously selected seeds, one synthetic noise-free DFN dataset, "
    "0.5C/1C/2C discharges, 60 s observation window, six fitted parameters, "
    "50 BO rounds and 198 attributed DFN solves per arm. Results are descriptive "
    "and conditional on this selected seed panel and the recorded gateway routes. "
    "A requested model ID or response label does not independently verify upstream identity."
)


def load_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def save_csv(path, rows):
    rows = list(rows)
    fields = list(dict.fromkeys(k for r in rows for k in r))
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def number(row, key):
    return float(row[key])


def mixed(row):
    return str(row["mixed_provider"]).lower() == "true"


def provider_key(row):
    return row["model"], row["warmstart_provider"], row["region_provider"], mixed(row)


def configure():
    plt.rcParams.update({
        "font.family": "sans-serif", "font.sans-serif": ["Arial", "DejaVu Sans"],
        "font.size": 8, "axes.labelsize": 8, "axes.titlesize": 8.5,
        "xtick.labelsize": 7, "ytick.labelsize": 7, "legend.fontsize": 8,
        "axes.linewidth": .65, "axes.spines.top": False,
        "axes.spines.right": False, "axes.grid": False,
        "xtick.direction": "out", "ytick.direction": "out",
        "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none",
        "figure.facecolor": "white", "savefig.facecolor": "white",
    })


def legend(fig):
    handles = [Line2D([], [], color=COLORS[a], marker=MARKERS[a], ls="none",
                      markersize=4, label=ARM_LABELS[a]) for a in ARMS]
    fig.legend(handles=handles, loc="upper center", bbox_to_anchor=(.58, .995),
               ncol=2, frameon=False)


def panels(titles, height=6.3):
    fig, axes = plt.subplots(2, 2, figsize=(WIDTH, height))
    fig.subplots_adjust(left=.20, right=.98, top=.91, bottom=.15, hspace=.42, wspace=.82)
    for i, (ax, title) in enumerate(zip(axes.flat, titles)):
        ax.set_title(f"({string.ascii_lowercase[i]})  {title}", loc="left", pad=8)
    return fig, axes.ravel()


def format_axis(ax, metric, include_zero=False):
    ax.xaxis.set_major_locator(MaxNLocator(4, prune="both"))
    ax.tick_params(axis="y", length=0)
    ax.grid(axis="x", color="#dedede", lw=.45, zorder=0)
    ax.spines["left"].set_visible(False)
    ax.set_axisbelow(True)
    if include_zero:
        ax.set_xlim(left=0)
    if "HV" in metric:
        lo, hi = ax.get_xlim()
        ax.set_xlim(max(0, lo), min(1, hi))


def distribution(rows, metric_indices, stable=True):
    chosen = STABLE if stable else MODELS
    fig, axes = panels([METRICS[i][1] for i in metric_indices])
    legend(fig)
    for ax, index in zip(axes, metric_indices):
        key, label, direction, _ = METRICS[index]
        for j, model in enumerate(chosen):
            for arm, offset in zip(ARMS, (-.17, .17)):
                group = [r for r in rows if r["model"] == model and r["arm"] == arm]
                values = np.array([number(r, key) for r in group])
                y = j + offset
                ax.scatter(values, y + np.linspace(-.055, .055, len(values)),
                           s=12, color=COLORS[arm], marker=MARKERS[arm], alpha=.35, zorder=3)
                ax.errorbar(values.mean(), y, xerr=values.std(ddof=1), fmt=MARKERS[arm],
                            color=COLORS[arm], ms=4, capsize=2, lw=1.0,
                            markeredgecolor="black", markeredgewidth=.45, zorder=4)
        ax.set_yticks(range(len(chosen)), [LABELS[m] for m in chosen])
        ax.set_ylim(len(chosen)-.5, -.5)
        ax.set_xlabel("Higher is better" if direction == 1 else "Lower is better")
        format_axis(ax, key, direction == -1)
    fig.text(.58, .018, "Six supplier-consistent routes; n = 5 per arm; points and mean +/- SD",
             ha="center", fontsize=7)
    return fig


def strata(rows):
    output = []
    for model in ("gpt-6.1-sol", "glm-5.3-flash"):
        groups = {}
        for row in rows:
            if row["model"] == model:
                groups.setdefault(provider_key(row), []).append(row)
        for (_, wp, rp, is_mixed), group in groups.items():
            arm = group[0]["arm"]
            route = wp if not rp or wp == rp else f"{wp} -> {rp}"
            output.append((f"{LABELS[model]} / {arm}\n{route}  (n={len(group)})", group))
    return output


def provider_figure(rows, indices):
    groups = strata(rows)
    fig, axes = plt.subplots(1, 2, figsize=(WIDTH, 5.8))
    fig.subplots_adjust(left=.38, right=.985, top=.94, bottom=.16, wspace=.30)
    for i, (ax, index) in enumerate(zip(axes, indices)):
        key, label, direction, _ = METRICS[index]
        ax.set_title(f"({string.ascii_lowercase[i]})  {label}", loc="left")
        for y, (_, group) in enumerate(groups):
            arm = group[0]["arm"]
            values = np.array([number(r, key) for r in group])
            ax.scatter(values, y + np.linspace(-.07, .07, len(values)), s=14,
                       color=COLORS[arm], marker=MARKERS[arm], alpha=.45)
            if len(values) > 1:
                ax.errorbar(values.mean(), y, xerr=values.std(ddof=1), color=COLORS[arm],
                            fmt=MARKERS[arm], ms=4, capsize=2, lw=1)
        ax.set_yticks(range(len(groups)), [x[0] for x in groups] if i == 0 else [])
        ax.set_ylim(len(groups)-.5, -.5)
        ax.set_xlabel("Higher is better" if direction == 1 else "Lower is better")
        format_axis(ax, key, direction == -1)
    fig.text(.62, .02, "Arrow = mixed WarmStart / Region providers; singletons have no SD",
             ha="center", fontsize=7)
    return fig


def bootstrap(values):
    values = np.asarray(values)
    if len(values) < 2:
        return None
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    ix = rng.integers(len(values), size=(N_BOOTSTRAP, len(values)))
    return np.quantile(values[ix].mean(axis=1), [.025, .975])


def region_groups(rows):
    by_key = {(r["model"], r["seed"], r["arm"]): r for r in rows}
    groups = []
    for model in MODELS:
        suppliers = {}
        for seed in SEEDS:
            a = by_key[model, str(seed), "A10"]
            b = by_key[model, str(seed), "A11"]
            if not mixed(b) and a["warmstart_provider"] == b["warmstart_provider"]:
                suppliers.setdefault(b["warmstart_provider"], []).append((a,b))
        for provider, pairs in suppliers.items():
            suffix = f"\n{provider}" if model not in STABLE else ""
            groups.append((f"{LABELS[model]}{suffix} (n={len(pairs)})", model, provider, pairs))
    return groups


def paired_rows(rows):
    result = []
    for label, model, provider, pairs in region_groups(rows):
        for key, metric, direction, _ in METRICS:
            delta = np.array([direction*(number(b,key)-number(a,key)) for a,b in pairs])
            ci = bootstrap(delta)
            result.append({"model": model, "provider": provider, "metric": metric,
                           "n": len(pairs), "positive_favors": "A11", "mean_improvement": delta.mean(),
                           "CI95_lower": ci[0] if ci is not None else "",
                           "CI95_upper": ci[1] if ci is not None else "",
                           "wins": int((delta > 1e-12).sum()),
                           "ties": int((abs(delta) <= 1e-12).sum()),
                           "losses": int((delta < -1e-12).sum())})
    return result


def paired_figure(rows):
    groups = region_groups(rows)
    fig, axes = panels([m[1] for m in METRICS[:4]], height=7.3)
    for ax, (key,label,direction,_) in zip(axes,METRICS):
        ax.axvline(0, color="#777777", ls="--", lw=.7)
        for y, (_,model,provider,pairs) in enumerate(groups):
            delta = np.array([direction*(number(b,key)-number(a,key)) for a,b in pairs])
            ax.scatter(delta, y + np.linspace(-.08,.08,len(delta)), s=12, color="#009E73", alpha=.55)
            ci = bootstrap(delta)
            if ci is not None:
                ax.plot(ci, [y,y], color="black", lw=1.2)
            ax.scatter(delta.mean(), y, color="white", edgecolor="black", marker="D", s=23, zorder=5)
        ax.set_yticks(range(len(groups)), [g[0] for g in groups], fontsize=6.5)
        ax.set_ylim(len(groups)-.5,-.5)
        ax.set_xlabel("Improvement from adding Region")
        format_axis(ax, "difference")
    fig.text(.58,.018,"Positive favors full framework; paired mean and descriptive 95% bootstrap CI",
             ha="center",fontsize=7)
    return fig


def backend_figure(paired):
    selected = [r for r in paired if r["kind"] == "backend"]
    groups = list(dict.fromkeys((r["left"],r["left_providers"]) for r in selected))
    fig, axes = plt.subplots(1,2,figsize=(WIDTH,7.2))
    fig.subplots_adjust(left=.35,right=.985,top=.93,bottom=.15,wspace=.32)
    for i,(ax,metric) in enumerate(zip(axes,[m[0] for m in METRICS[:2]])):
        ax.set_title(f"({string.ascii_lowercase[i]})  {METRICS[i][1]}",loc="left")
        labels=[]
        for y,(left,provider_text) in enumerate(groups):
            r=next(r for r in selected if r["left"]==left and r["left_providers"]==provider_text and r["metric"]==metric)
            model,arm=json.loads(left)
            provider=ast.literal_eval(provider_text)[0]
            extra=f" / {provider}" if model not in STABLE else ""
            labels.append(f"{LABELS[model]} / {arm}{extra}\nn={r['n']}; W/T/L={r['wins'] or '?'}/{r['ties'] or '?'}/{r['losses'] or '?'}")
            if r["mean_difference_left_minus_right"]:
                mean=float(r["mean_difference_left_minus_right"])
                ci=json.loads(r["paired_CI95"])
                ax.plot(ci,[y,y],color=COLORS[arm],lw=1)
                ax.scatter(mean,y,s=20,color=COLORS[arm],marker=MARKERS[arm],zorder=3)
        ax.axvline(0,color="#777777",ls="--",lw=.7)
        ax.set_yticks(range(len(groups)), labels if i==0 else [],fontsize=6.2)
        ax.set_ylim(len(groups)-.5,-.5)
        ax.set_xlabel("Difference vs DeepSeek Flash")
        format_axis(ax,"difference")
    fig.text(.66,.018,"Mean paired difference and 95% CI; single-pair contrasts have no interval",
             ha="center",fontsize=6.7)
    return fig


def target_figure(targets):
    fig,axes=panels(["HV >= 0.97","Joint RMSE <= 3 mV / 0.03 K",
                    "DFN calls to HV target","DFN calls to joint RMSE target"],height=6.4)
    legend(fig)
    for i,ax in enumerate(axes):
        hv=i%2==0
        for y,model in enumerate(STABLE):
            for arm,offset in zip(ARMS,(-.17,.17)):
                group=[r for r in targets if r["model"]==model and r["arm"]==arm
                       and r["target_kind"]==("HV" if hv else "joint_RMSE_mV_K")
                       and r["threshold_U_or_HV"]==("0.97" if hv else "3")]
                assert len(group)==5
                if i<2:
                    hits=sum(r["hit"]=="True" for r in group)
                    ax.scatter(hits/5,y+offset,color=COLORS[arm],marker=MARKERS[arm],s=24)
                    ax.annotate(f"{hits}/5",(hits/5,y+offset),xytext=(4,0),textcoords="offset points",va="center",fontsize=6.5)
                else:
                    values=np.array([number(r,"capped_calls") for r in group])
                    ax.scatter(values,y+offset+np.linspace(-.05,.05,5),s=10,color=COLORS[arm],alpha=.4,marker=MARKERS[arm])
                    ax.scatter(values.mean(),y+offset,color=COLORS[arm],marker=MARKERS[arm],s=24,edgecolor="black",linewidth=.4)
        ax.set_yticks(range(6),[LABELS[m] for m in STABLE])
        ax.set_ylim(5.5,-.5)
        ax.set_xlim((-.03,1.2) if i<2 else (0,210))
        ax.set_xlabel("Hit rate" if i<2 else "Capped effort (DFN solves)")
        format_axis(ax,"target")
    fig.text(.58,.018,"n = 5 per arm; misses assigned 198 solves in capped effort; no synthetic hits",
             ha="center",fontsize=7)
    return fig


def resource_figure(rows):
    specs=[("LLM_request_s","LLM request time (min)",1/60),
           ("DFN_simulation_s","DFN simulation time (min)",1/60),
           ("total_tokens_attributed","Reported tokens",1),
           ("wall_clock_compute_attributed_s","Attributed compute time (min)",1/60)]
    fig,axes=panels([s[1] for s in specs],height=6.4)
    legend(fig)
    for ax,(key,label,scale) in zip(axes,specs):
        for y,model in enumerate(STABLE):
            for arm,offset in zip(ARMS,(-.17,.17)):
                values=np.array([number(r,key)*scale for r in rows if r["model"]==model and r["arm"]==arm and r[key]!=""])
                if len(values):
                    ax.scatter(values,y+offset+np.linspace(-.055,.055,len(values)),color=COLORS[arm],marker=MARKERS[arm],s=12,alpha=.35)
                    ax.errorbar(values.mean(),y+offset,xerr=values.std(ddof=1) if len(values)>1 else None,fmt=MARKERS[arm],color=COLORS[arm],ms=4,capsize=2,lw=1)
        ax.set_yticks(range(6),[LABELS[m] for m in STABLE])
        ax.set_ylim(5.5,-.5)
        ax.set_xlabel(label + (" (log scale)" if key=="total_tokens_attributed" else ""))
        if key=="total_tokens_attributed":
            ax.set_xscale("log")
            ax.xaxis.set_major_locator(matplotlib.ticker.LogLocator(base=10,numticks=5))
            ax.xaxis.set_major_formatter(matplotlib.ticker.LogFormatterMathtext(base=10))
        else:
            format_axis(ax,"resource",include_zero=True)
    fig.text(.58,.018,"Independent-arm attribution; token n = runs with available totals; parallel scheduling",
             ha="center",fontsize=7)
    return fig


def mechanism_figure(rows):
    specs=[("region_invalid","Invalid / 50 Region calls",1),
           ("region_selection_changes","Changed selection / 50 Region calls",1),
           ("GP_fit_s","GP fit time (s)",1),
           ("actual_HTTP_attempts_attributed","HTTP attempts (attributed)",1)]
    fig,axes=panels([s[1] for s in specs],height=6.4)
    legend(fig)
    for i,(ax,(key,label,scale)) in enumerate(zip(axes,specs)):
        for y,model in enumerate(STABLE):
            for arm,offset in zip(ARMS,(-.17,.17)):
                if i<2 and arm=="A10":
                    continue
                values=np.array([number(r,key) for r in rows if r["model"]==model and r["arm"]==arm])
                ax.scatter(values,y+offset+np.linspace(-.05,.05,5),color=COLORS[arm],marker=MARKERS[arm],s=12,alpha=.4)
                ax.errorbar(values.mean(),y+offset,xerr=values.std(ddof=1),fmt=MARKERS[arm],color=COLORS[arm],ms=4,capsize=2,lw=1)
        ax.set_yticks(range(6),[LABELS[m] for m in STABLE]); ax.set_ylim(5.5,-.5)
        ax.set_xlabel(label); format_axis(ax,"mechanism",include_zero=True)
    fig.text(.58,.018,"A11 uses 50 Region requests; selection change does not prove objective improvement",
             ha="center",fontsize=7)
    return fig


def by_seed_figure(rows,seed,indices):
    fig,axes=panels([METRICS[i][1] for i in indices],height=7.0)
    legend(fig)
    for ax,index in zip(axes,indices):
        key,label,direction,_=METRICS[index]
        for y,model in enumerate(MODELS):
            group=[next(r for r in rows if r["seed"]==str(seed) and r["model"]==model and r["arm"]==arm) for arm in ARMS]
            ax.plot([number(r,key) for r in group],[y-.15,y+.15],color="#b7b7b7",lw=.65,zorder=1)
            for arm,offset,row in zip(ARMS,(-.15,.15),group):
                ax.scatter(number(row,key),y+offset,s=21,color=COLORS[arm],marker=MARKERS[arm])
        ax.set_yticks(range(8),[LABELS[m]+(" *" if m not in STABLE else "") for m in MODELS])
        ax.set_ylim(7.5,-.5); ax.set_xlabel("Higher is better" if direction==1 else "Lower is better")
        format_axis(ax,key,include_zero=direction==-1)
    fig.text(.58,.018,f"Seed {seed}; * provider-changing route: interpret with provider-stratified tables",ha="center",fontsize=7)
    return fig


def target_curves(targets):
    fig,axes=plt.subplots(2,2,figsize=(WIDTH,5.2))
    fig.subplots_adjust(left=.10,right=.98,top=.90,bottom=.15,hspace=.38,wspace=.30)
    palette=["#0072B2","#D55E00","#CC79A7","#222222","#009E73","#E69F00"]
    for i,ax in enumerate(axes.flat):
        arm=ARMS[i%2]; hv=i<2
        for model,color,marker in zip(STABLE,palette,["o","s","^","D","v","P"]):
            group=[r for r in targets if r["model"]==model and r["arm"]==arm
                   and r["target_kind"]==("HV" if hv else "joint_RMSE_mV_K")
                   and r["threshold_U_or_HV"]==("0.97" if hv else "3")]
            hits=sorted(number(r,"calls_among_hits") for r in group if r["hit"]=="True")
            x=[0]+hits+[198]; y=[0]+[(j+1)/5 for j in range(len(hits))]+[len(hits)/5]
            ax.step(x,y,where="post",color=color,lw=1.2,label=LABELS[model])
            if hits: ax.scatter(hits,np.arange(1,len(hits)+1)/5,s=12,color=color,marker=marker)
        target="HV >= 0.97" if hv else "RMSE <= 3 mV / 0.03 K"
        ax.set_title(f"({string.ascii_lowercase[i]}) {arm}: {target}",loc="left",fontsize=8)
        ax.set_xlim(0,198); ax.set_ylim(-.025,1.05)
        ax.set_xticks([0,48,98,148,198]); ax.set_yticks([0,.4,.8,1])
        ax.set_xlabel("Cumulative DFN solves"); ax.set_ylabel("Fraction reaching target")
        ax.grid(color="#dedede",lw=.4)
    handles,labels=axes[0,0].get_legend_handles_labels()
    fig.legend(handles,labels,ncol=3,loc="upper center",frameon=False,fontsize=7,bbox_to_anchor=(.55,1.0))
    return fig


def export_figure(fig,name,out,book):
    fig.canvas.draw(); renderer=fig.canvas.get_renderer(); canvas=fig.bbox
    outside=[]
    for artist in fig.findobj(matplotlib.text.Text):
        if artist.get_visible() and artist.get_text().strip():
            bounds=artist.get_window_extent(renderer)
            if bounds.x0<canvas.x0-2 or bounds.y0<canvas.y0-2 or bounds.x1>canvas.x1+2 or bounds.y1>canvas.y1+2:
                outside.append(artist.get_text())
    if outside: raise ValueError(f"Text outside {name}: {outside}")
    files=[]
    for ext in ("png","pdf","svg"):
        path=out/f"{name}.{ext}"; fig.savefig(path,dpi=600); files.append(path.name)
    with Image.open(out/f"{name}.png") as image:
        rgb=image.convert("RGB")
        if abs(image.width-WIDTH*600)>1 or np.asarray(rgb).std()<3:
            raise ValueError(f"Blank or incorrectly sized image: {name}")
        rgb.save(out/f"{name}.tiff",compression="tiff_lzw",dpi=(600,600))
        files.append(f"{name}.tiff")
        rgb.thumbnail((1450,1450)); rgb.save(out/"qa"/f"{name}_preview.png")
        ImageOps.grayscale(rgb).save(out/"qa"/f"{name}_grayscale.png")
    book.savefig(fig); plt.close(fig)
    return {"name":name,"files":files,"text_inside_canvas":True}


def summary_rows(rows):
    result=[]
    for model in MODELS:
        for arm in ARMS:
            groups={}
            for r in rows:
                if (r["model"],r["arm"])==(model,arm): groups.setdefault(provider_key(r),[]).append(r)
            for (_,wp,rp,is_mixed),group in groups.items():
                record={"model":model,"arm":arm,"n":len(group),"warmstart_provider":wp,
                        "region_provider":rp,"mixed_provider":is_mixed}
                for key,label,direction,digits in METRICS:
                    values=np.array([number(r,key) for r in group]); record[label+" mean"]=values.mean()
                    record[label+" SD"]=values.std(ddof=1) if len(values)>1 else ""
                result.append(record)
    return result


def validate(source,rows,manifest):
    expected={(m,str(s),a) for m in MODELS for s in SEEDS for a in ARMS}
    actual={(r["model"],r["seed"],r["arm"]) for r in rows}
    if len(rows)!=80 or actual!=expected: raise ValueError("Expected exactly 80 unique active arms")
    if manifest["completed_arms"]!=80: raise ValueError("Frozen report is incomplete")
    coverage=load_csv(source/"coverage.csv")
    if len(coverage)!=80 or any(r["status"]!="completed" for r in coverage):
        raise ValueError("Coverage has missing or incomplete arms")
    for r in rows:
        values=[number(r,m[0]) for m in METRICS]
        if not np.isfinite(values).all() or min(values)<0: raise ValueError("Invalid metric")
        if not all(0<=number(r,k)<=1 for k in [METRICS[i][0] for i in range(3)]):
            raise ValueError("HV metric outside [0,1]")
        for response in ("voltage","temperature"):
            unit="mV" if response=="voltage" else "K"
            if number(r,f"representative_{response}_MAE_{unit}")>number(r,f"representative_{response}_RMSE_{unit}")+1e-12:
                raise ValueError("MAE greater than RMSE")
        if int(r["DFN_attributed"])!=198: raise ValueError("Wrong evaluation budget")
        if abs(number(r,"HV_at_198_DFN_calls")-number(r,"HV_after_50_rounds"))>1e-12:
            raise ValueError("Final-budget and final-round HV differ")
        if number(r,"initial_HV")>number(r,"HV_at_198_DFN_calls")+1e-12:
            raise ValueError("Initialization exceeds final cumulative HV")
    for s in load_csv(source/"summary.csv"):
        if s["metric"] not in {m[0] for m in METRICS}: continue
        group=[r for r in rows if all(r[k]==s[k] for k in ("model","arm","warmstart_provider","region_provider","mixed_provider"))]
        if int(s["n"])!=len(group): raise ValueError("Summary n mismatch")
        values=np.array([number(r,s["metric"]) for r in group])
        if abs(values.mean()-number(s,"mean"))>1e-12: raise ValueError("Summary mean mismatch")
        if len(group)>1 and abs(values.std(ddof=1)-number(s,"SD"))>1e-12: raise ValueError("Summary SD mismatch")


def fmt(value,digits=6):
    return f"{float(value):.{digits}f}" if value!="" and value is not None else "NA"


def table(headers,body):
    return "<div class='table-scroll'><table><thead><tr>"+"".join(f"<th>{html.escape(str(h))}</th>" for h in headers)+"</tr></thead><tbody>"+"".join("<tr>"+"".join(f"<td>{html.escape(str(v))}</td>" for v in row)+"</tr>" for row in body)+"</tbody></table></div>"


def create_report(out,rows,summaries,paired,figures,manifest,resources,targets):
    parts=["<!doctype html><html lang='en'><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><title>Experiment 3 | LLM comparison</title><style>body{font:15px Arial,sans-serif;color:#222;margin:32px auto;max-width:1200px;padding:0 20px;line-height:1.5}h1{font-size:26px}h2{font-size:21px;border-top:1px solid #ccc;padding-top:20px}h3{font-size:17px}.note{border-left:4px solid #0072b2;background:#f3f7fa;padding:12px 16px}table{border-collapse:collapse;font-size:12px;width:100%;font-variant-numeric:tabular-nums}td,th{padding:8px;border-bottom:1px solid #ddd;text-align:right;white-space:nowrap}td:first-child,th:first-child{text-align:left}th{background:#f1f2f3;position:sticky;top:0}.table-scroll{overflow-x:auto;margin:14px 0}figure{margin:24px 0}img{width:100%;max-width:950px;height:auto}figcaption{font-size:13px;color:#555}a{color:#00669e}small{color:#555}code{font-size:13px}</style><body>",
           "<h1>Experiment 3: LLM backend comparison</h1>",
           "<p>80 completed arms | 8 requested routes | 5 paired seeds | A10 and A11</p>",
           f"<p>{SCOPE_NOTE}</p>",
           "<div class='note'><b>Interpretation:</b> A10 = WarmStart + BO; A11 = WarmStart + BO + original GitHub Region. The main six-route figures use the same recorded provider across all five seeds. GPT and GLM provider strata and mixed-provider runs remain visible separately. No weighted composite ranking is used. No additional LLM requests or DFN simulations were performed for this report.</div>",
           "<p><a href='experiment3_all_figures.pdf'>All figures (PDF)</a> | <a href='tables/summary_metrics.csv'>Provider-stratified summary CSV</a> | <a href='tables/per_seed_metrics.csv'>All 80 seed-arm rows</a> | <a href='figure_captions.txt'>Figure captions</a> | <a href='manifest.json'>Provenance and validation</a></p>",
           "<h2>Metric definitions</h2>",f"<p>{AUC_NOTE}</p>",
           "<p>IGD+ uses the fixed pooled empirical nondominated reference in the frozen analysis report, not a known true Pareto front. RMSE and MAE are from the same balanced representative candidate. All error units are mV and K. Error bars in distribution plots denote sample SD; paired intervals are descriptive percentile bootstrap intervals, conditional on these selected seeds.</p>",
           "<h2>Pooled descriptive summary</h2>",
           "<p>Descriptive arithmetic means over the six provider-consistent requested routes and five seeds (n = 30 route-seed observations per arm). This averages across heterogeneous backends and is not a substitute for paired model-specific inference.</p>"]
    pooled_headers=["Arm","n"]+[m[1] for m in METRICS]
    pooled_body=[]
    pooled_csv=[]
    for arm in ARMS:
        group=[r for r in rows if r["model"] in STABLE and r["arm"]==arm]
        record={"arm":arm,"n":len(group)}
        values=[]
        for key,label,direction,digits in METRICS:
            x=np.array([number(r,key) for r in group])
            record[label+" mean"]=x.mean()
            record[label+" SD"]=x.std(ddof=1)
            values.append(fmt(x.mean(),digits)+" +/- "+fmt(x.std(ddof=1),digits))
        pooled_csv.append(record)
        pooled_body.append([arm,len(group)]+values)
    parts.append(table(pooled_headers,pooled_body))
    target_body=[]; target_csv=[]
    for arm in ARMS:
        for kind,threshold,threshold_t,label in [
            ("HV","0.97","","HV >= 0.97"),
            ("joint_RMSE_mV_K","3","0.03","Joint RMSE <= 3 mV / 0.03 K"),
        ]:
            group=[r for r in targets if r["model"] in STABLE and r["arm"]==arm
                   and r["target_kind"]==kind and r["threshold_U_or_HV"]==threshold
                   and r["threshold_T"]==threshold_t]
            hits=[number(r,"calls_among_hits") for r in group if r["hit"]=="True"]
            row={"arm":arm,"target":label,"route_seed_cases":len(group),"hits":len(hits),
                 "hit_rate":len(hits)/len(group),"mean_calls_among_hits":np.mean(hits) if hits else "",
                 "mean_capped_calls":np.mean([number(r,"capped_calls") for r in group])}
            target_csv.append(row)
            target_body.append([arm,label,f"{len(hits)}/{len(group)}",f"{len(hits)/len(group):.1%}",
                                fmt(np.mean(hits),1) if hits else "NA",fmt(row["mean_capped_calls"],1)])
    parts.extend(["<h3>Fixed-target outcomes</h3>",
                  "<p>Rates below pool six supplier-consistent routes by five seeds (30 route-seed cases per arm). Calls among hits are conditional on success; capped calls assign the 198-solve budget to misses.</p>",
                  table(["Arm","Target","Hits / cases","Hit rate","Mean DFN calls among hits","Mean capped DFN calls"],target_body),
                  "<h2>Mean and SD by provider stratum</h2>"])
    headers=["Requested route","Arm","n","WarmStart / Region provider"]+[m[1] for m in METRICS]
    body=[]
    for r in summaries:
        provider=r["warmstart_provider"]+(" / "+r["region_provider"] if r["region_provider"] else " / --")
        body.append([r["model"],r["arm"],r["n"],provider]+[
            fmt(r[m[1]+" mean"],m[3])+(" +/- "+fmt(r[m[1]+" SD"],m[3]) if r[m[1]+" SD"]!="" else " (single)") for m in METRICS])
    parts.append(table(headers,body))
    parts.extend(["<h2>Key observations</h2>","<ul>"])
    for key,label,_,digits in METRICS[:2]:
        groups=[(m,np.mean([number(r,key) for r in rows if r["model"]==m and r["arm"]=="A11"])) for m in STABLE]
        m,value=max(groups,key=lambda item:item[1])
        parts.append(f"<li>Among the six supplier-consistent full-framework routes, the largest mean {label} is {fmt(value,digits)} ({html.escape(m)}). This is a metric-specific descriptive comparison, not a universal or statistically confirmed ranking.</li>")
    parts.append("<li>Adding Region is not uniformly beneficial across routes or metrics. Inspect paired seed differences, front-quality metrics and representative fitting errors together.</li></ul>")
    parts.append("<h2>Figures</h2>")
    for f in figures:
        name=f["name"]
        parts.append(f"<figure><a href='{name}.png'><img src='qa/{name}_preview.png' alt='{html.escape(name)}' loading='lazy'></a><figcaption>{html.escape(f['caption'])} <a href='{name}.pdf'>PDF</a> | <a href='{name}.svg'>SVG</a> | <a href='{name}.tiff'>TIFF</a></figcaption></figure>")
    parts.append("<h2>Each seed, complete metric table</h2>")
    for seed in SEEDS:
        parts.append(f"<h3>Seed {seed}</h3>")
        body=[]
        for model in MODELS:
            for arm in ARMS:
                r=next(r for r in rows if (r["model"],r["seed"],r["arm"])==(model,str(seed),arm))
                p=r["warmstart_provider"]+(" -> "+r["region_provider"] if mixed(r) else "")
                body.append([model,arm,p]+[fmt(number(r,m[0]),m[3]) for m in METRICS])
        parts.append(table(["Requested route","Arm","Provider"]+[m[1] for m in METRICS],body))
    parts.append("<h2>Within-route paired Region comparisons</h2>")
    parts.append(table(["Route","Provider","Metric","n","Mean improvement","95% CI","W/T/L"],[
        [r["model"],r["provider"],r["metric"],r["n"],fmt(r["mean_improvement"]),
         f"[{fmt(r['CI95_lower'])}, {fmt(r['CI95_upper'])}]" if r["CI95_lower"]!="" else "NA (n=1)",
         f"{r['wins']}/{r['ties']}/{r['losses']}"] for r in paired]))
    parts.append("<h2>Resource accounting</h2><p>Completed-arm metrics attribute the shared WarmStart cost independently to both arms. Campaign totals below count actual completed phases once. Failed/archived phases, superseded models and out-of-panel work remain separate and must not be presented as zero-cost. Monetary costs are unavailable because a verified tariff is absent. Reported token counts are observed lower bounds where provider usage is missing. Parallel execution and provider changes confound wall-time comparisons.</p>")
    parts.append(table(["Ledger category","DFN attempts","Physical HTTP attempts"],[
        [k,v["DFN"],v["API"]] for k,v in manifest.items() if k.endswith("charges")]))
    parts.append(table(["Requested route","Arm","n","WarmStart / Region provider","Logical calls mean","HTTP attempts mean","Reported tokens mean (available)","Runs with token totals","Usage-field responses","DFN min","GP s","LLM min","Compute min"],[
        [r["model"],r["arm"],r["n"],r["warmstart_provider"]+(" / "+r["region_provider"] if r["region_provider"] else " / --"),fmt(r["logical_calls_mean"],2),fmt(r["HTTP_attempts_mean"],2),fmt(r["reported_tokens_mean"],0),
         f"{r['token_total_available_runs']}/{r['n']}",f"{r['reported_usage_responses']}/{r['logical_calls_sum']}",fmt(r["DFN_minutes_mean"],2),fmt(r["GP_seconds_mean"],2),fmt(r["LLM_minutes_mean"],2),fmt(r["compute_minutes_mean"],2)] for r in resources]))
    parts.append("<p>Source CSV hashes and generation details are archived in manifest.json. Original analysis files and Experiment 1 are unchanged. This is a figure/report generation pass, not an independent raw-trajectory re-audit. No convergence trajectories have been reconstructed from endpoint summaries.</p></body></html>")
    (out/"index.html").write_text("\n".join(parts),encoding="utf-8")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    root=Path(__file__).resolve().parents[1]
    parser.add_argument("--source",type=Path,default=root/"analysis/formal-v1-final-20261122")
    parser.add_argument("--output",type=Path,default=root/"figures/formal-v1-final-20261122")
    args=parser.parse_args(); source=args.source.resolve(); out=args.output.resolve()
    rows=load_csv(source/"per_seed_metrics.csv"); manifest=json.loads((source/"report_manifest.json").read_text(encoding="utf-8"))
    hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in source.iterdir() if p.is_file()}
    validate(source,rows,manifest)
    out.mkdir(parents=True,exist_ok=True)
    for folder in ("qa","tables"): (out/folder).mkdir(exist_ok=True)
    summaries=summary_rows(rows); pairs=paired_rows(rows)
    save_csv(out/"tables/summary_metrics.csv",summaries)
    save_csv(out/"tables/per_seed_metrics.csv",rows)
    save_csv(out/"tables/region_paired_improvements.csv",pairs)
    pooled_summary=[]; pooled_targets=[]
    for name in ("paired","targets","phase_costs","excluded_seed_costs","coverage"):
        save_csv(out/"tables"/f"{name}.csv",load_csv(source/f"{name}.csv"))
    resources=[]
    for model in MODELS:
        for arm in ARMS:
            providers={}
            for r in rows:
                if r["model"]==model and r["arm"]==arm: providers.setdefault(provider_key(r),[]).append(r)
            for (_,wp,rp,is_mixed),group in providers.items():
                resources.append({"model":model,"arm":arm,"n":len(group),"warmstart_provider":wp,"region_provider":rp,"mixed_provider":is_mixed,
                              "scope":"provider-stratified arm attribution; shared WarmStart charged to both arms",
                              "logical_calls_mean":np.mean([number(r,"API_attributed") for r in group]),
                              "logical_calls_sum":sum(int(r["API_attributed"]) for r in group),
                              "HTTP_attempts_mean":np.mean([number(r,"actual_HTTP_attempts_attributed") for r in group]),
                              "reported_tokens_mean":np.mean([number(r,"total_tokens_attributed") for r in group if r["total_tokens_attributed"]!=""]) if any(r["total_tokens_attributed"]!="" for r in group) else "",
                              "token_total_available_runs":sum(r["total_tokens_attributed"]!="" for r in group),
                              "reported_usage_responses":sum(int(r["total_tokens_coverage"]) for r in group),
                              **{k:np.mean([number(r,f)*scale for r in group]) for k,f,scale in [
                                  ("DFN_minutes_mean","DFN_simulation_s",1/60),("GP_seconds_mean","GP_fit_s",1),
                                  ("LLM_minutes_mean","LLM_request_s",1/60),("compute_minutes_mean","wall_clock_compute_attributed_s",1/60)]}})
    save_csv(out/"tables/resource_summary.csv",resources)
    target_rows=load_csv(source/"targets.csv")
    target_groups={}
    for r in target_rows:
        key=provider_key(r)+(r["arm"],r["target_kind"],r["threshold_U_or_HV"],r["threshold_T"])
        target_groups.setdefault(key,[]).append(r)
    target_summary=[]
    for key,group in target_groups.items():
        model,wp,rp,is_mixed,arm,kind,threshold,threshold_t=key
        hits=[number(r,"calls_among_hits") for r in group if r["hit"]=="True"]
        target_summary.append({"model":model,"arm":arm,"warmstart_provider":wp,"region_provider":rp,"mixed_provider":is_mixed,
                               "target":kind,"threshold_U_or_HV":threshold,"threshold_T":threshold_t,"stratum_n":len(group),
                               "hits":len(hits),"hit_rate_within_stratum":len(hits)/len(group),
                               "calls_mean_among_hits":np.mean(hits) if hits else "",
                               "capped_calls_mean":np.mean([number(r,"capped_calls") for r in group])})
    save_csv(out/"tables/target_summary_with_stratum_denominators.csv",target_summary)
    configure()
    dist_note=" Small points are the five seeds; outlined symbols and segments show means +/- sample SD. Only six supplier-consistent routes are pooled in this panel. "
    factories=[
        ("01_optimization_metrics",lambda:distribution(rows,range(4)),"Optimization metrics for six supplier-consistent routes. "+dist_note+AUC_NOTE),
        ("02_fitting_errors",lambda:distribution(rows,range(4,8)),"RMSE and MAE of one fixed balanced representative per run; voltage in mV, temperature in K. "+dist_note),
        ("03_provider_strata_optimization",lambda:provider_figure(rows,[0,1]),"GPT and GLM optimization results separated by actual WarmStart/Region provider. Each stratum's n is explicit. Arrows identify mixed-provider arms; singletons have no SD. "+AUC_NOTE),
        ("04_provider_strata_fitting",lambda:provider_figure(rows,[4,5]),"GPT and GLM representative fitting errors, separated by actual provider. Each stratum's n is explicit; no supplier strata are silently pooled."),
        ("05_region_paired_improvements",lambda:paired_figure(rows),"Paired benefit of adding Region. For HV/AUC: A11 minus A10; for IGD+: A10 minus A11. Positive favors A11. Individual seed differences, mean diamonds and descriptive 95% percentile bootstrap intervals (20,000 resamples; seed 20261121). Only same-seed same-provider pairs enter each stratum; singletons have no CI. "+AUC_NOTE),
        ("06_backends_vs_deepseek_flash",lambda:backend_figure(load_csv(source/"paired.csv")),"Backend contrasts versus requested DeepSeek Flash, copied from the frozen paired report and split by actual providers. W/T/L gives wins/ties/losses for the displayed route against Flash. Intervals use the frozen seed bootstrap; n=1 has no inferred CI or win-rate test. No adjusted p value in the available comparison table is below 0.05."),
        ("07_targets_and_effort",lambda:target_figure(target_rows),"Two fixed targets: HV >= 0.97 and one candidate satisfying voltage RMSE <= 3 mV and temperature RMSE <= 0.03 K. Hits are counted out of five. Capped effort assigns 198 solves to misses; hit-only means and secondary targets are retained in the CSV tables."),
        ("08_resource_costs",lambda:resource_figure(rows),"Completed independent-arm resource attribution. Shared WarmStart is charged to either arm; only actual phase totals should be summed for campaign cost. Mean +/- SD and individual seed points. Token means use only available run totals, with n explicitly marked; absent totals are not imputed as zero. Observed timing is conditional on parallel scheduling and provider latency. No verified monetary tariff is available."),
        ("09_region_mechanism",lambda:mechanism_figure(rows),"Region invalid responses and selection changes per 50 requests, GP fitting time and physical HTTP attempts. Mean +/- SD and individual seeds. A selection change is a mechanism diagnostic, not evidence of an objective improvement. Retried/abandoned phases remain in the separate cost ledger."),
        ("10_target_hit_curves",lambda:target_curves(target_rows),"Empirical fraction of the five seeds reaching each prespecified target versus cumulative DFN calls, using recorded first-hit calls. Misses remain non-hits at 198; no trajectories are inferred from AUC endpoints. Six supplier-consistent model routes; no sampling-uncertainty band is implied."),
    ]
    for seed in SEEDS:
        factories.append((f"seed_{seed}_optimization",lambda seed=seed:by_seed_figure(rows,seed,range(4)),f"Seed {seed}: all eight requested routes and both arms, with all four optimization metrics. Asterisks flag provider-changing GPT and GLM routes; use provider tables to interpret them. "+AUC_NOTE))
        factories.append((f"seed_{seed}_fitting",lambda seed=seed:by_seed_figure(rows,seed,range(4,8)),f"Seed {seed}: voltage and temperature RMSE/MAE for each arm's single balanced representative. Asterisks flag provider-changing routes. All numbers come from the frozen per-seed report."))
    inventory=[]
    with PdfPages(out/"experiment3_all_figures.pdf") as book:
        for name,factory,caption in factories:
            print("Rendering "+name,flush=True)
            record=export_figure(factory(),name,out,book); record["caption"]=caption; inventory.append(record)
    (out/"figure_captions.txt").write_text(SCOPE_NOTE+"\n\n"+AUC_NOTE+"\n\n"+"\n\n".join(f"{r['name']}\n{r['caption']}" for r in inventory)+"\n",encoding="utf-8")
    # The page reports pooled descriptive values only for the six consistent routes.
    for arm in ARMS:
        group=[r for r in rows if r["model"] in STABLE and r["arm"]==arm]
        record={"arm":arm,"n":len(group)}
        for key,label,_,_ in METRICS:
            x=np.array([number(r,key) for r in group])
            record[label+" mean"]=x.mean(); record[label+" SD"]=x.std(ddof=1)
        pooled_summary.append(record)
        for kind,threshold,threshold_t,label in [
            ("HV","0.97","","HV >= 0.97"),
            ("joint_RMSE_mV_K","3","0.03","Joint RMSE <= 3 mV / 0.03 K"),
        ]:
            selected=[r for r in target_rows if r["model"] in STABLE and r["arm"]==arm
                      and r["target_kind"]==kind and r["threshold_U_or_HV"]==threshold
                      and r["threshold_T"]==threshold_t]
            hits=[number(r,"calls_among_hits") for r in selected if r["hit"]=="True"]
            pooled_targets.append({"arm":arm,"target":label,"route_seed_cases":len(selected),
                                   "hits":len(hits),"hit_rate":len(hits)/len(selected),
                                   "mean_calls_among_hits":np.mean(hits) if hits else "",
                                   "mean_capped_calls":np.mean([number(r,"capped_calls") for r in selected])})
    save_csv(out/"tables/pooled_descriptive_summary.csv",pooled_summary)
    save_csv(out/"tables/pooled_target_summary.csv",pooled_targets)
    create_report(out,rows,summaries,pairs,inventory,manifest,resources,target_rows)
    if hashes!={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in source.iterdir() if p.is_file()}:
        raise ValueError("Frozen source changed")
    result={"created_utc":datetime.now(timezone.utc).isoformat(),"source":str(source),"source_sha256":hashes,
            "source_unchanged":True,"completed_arms":len(rows),"models":MODELS,"seeds":SEEDS,
            "metrics":[m[1] for m in METRICS],"main_pooled_models":STABLE,
            "provider_changing_models":["gpt-6.1-sol","glm-5.3-flash"],
            "mixed_provider_arms":[{"model":r["model"],"seed":r["seed"],"arm":r["arm"]} for r in rows if mixed(r)],
            "uses_api":False,"uses_DFN_solver":False,"modifies_experiment1":False,
            "checks":["80 unique complete arms","fixed 198-solve budget","means and sample SD reconcile with frozen summary","MAE <= RMSE","final HV matches final-round HV","initial HV <= final HV","finite nonnegative metrics","English figure labels","all exported text inside canvas","source hashes unchanged"],
            "limitations":["No new raw-trajectory audit in this plotting pass","Selected seeds, one synthetic dataset","Provider changes prevent unconditional eight-model ranking","n=1 strata have no SD or bootstrap CI","Cost tariff unavailable","Token counts can be incomplete","Observed compute times include scheduling and provider effects"],
            "figure_width_mm":180,"raster_dpi":600,"bootstrap_resamples":N_BOOTSTRAP,"bootstrap_seed":BOOTSTRAP_SEED,
            "figures":inventory}
    (out/"manifest.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({"output":str(out),"figures":len(inventory),"completed_arms":len(rows),"source_unchanged":True},indent=2),flush=True)


if __name__=="__main__":
    main()
