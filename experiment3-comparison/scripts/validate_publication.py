"""Validate the archived tables/figures and build read-only publication indexes."""

from collections import Counter, defaultdict
from datetime import datetime, timezone
import csv
import hashlib
import json
import math
from pathlib import Path
import re
import statistics


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'analysis/formal-v1-final-20261122/per_seed_metrics.csv'
SEEDS = (192583, 446704, 993676, 713332, 211290)
LABELS = {
    'deepseek-v4.1-flash': 'DeepSeek v4.1 Flash',
    'deepseek-v4-pro': 'DeepSeek v4 Pro', 'gpt-6.1-sol': 'GPT 6.1 Sol',
    'glm-5.3-flash': 'GLM 5.3 Flash', 'gemini-4-hydrogen': 'Gemini 4 Hydrogen',
    'grok-4.7': 'Grok 4.7', 'kimi-k3.1-pro': 'Kimi k3.1 Pro',
    'claude-opus-5-5': 'Claude Opus 5.5',
}
METRICS = (
    ('HV_at_198_DFN_calls', 'Final HV', 6),
    ('HV_AUC_0_198_DFN_calls', 'End-to-End HV-AUC', 6),
    ('HV_AUC_rounds_0_10', 'Post-Init Early10 HV-AUC', 6),
    ('IGD_plus', 'IGD+', 6),
    ('representative_voltage_RMSE_mV', 'U RMSE (mV)', 3),
    ('representative_temperature_RMSE_K', 'T RMSE (K)', 5),
    ('representative_voltage_MAE_mV', 'U MAE (mV)', 3),
    ('representative_temperature_MAE_K', 'T MAE (K)', 5),
)


def read_csv(path):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def table(headers, values):
    return '\n'.join(['| ' + ' | '.join(headers) + ' |',
                      '| ' + ' | '.join('---' for _ in headers) + ' |'] +
                     ['| ' + ' | '.join(map(str, row)) + ' |' for row in values])


def main():
    rows = read_csv(SOURCE)
    expected = {(m, s, a) for m in LABELS for s in SEEDS for a in ('A10', 'A11')}
    keys = [(r['model'], int(r['seed']), r['arm']) for r in rows]
    assert len(keys) == 80 and len(set(keys)) == 80 and set(keys) == expected
    by_key = dict(zip(keys, rows))
    mixed = []
    for row in rows:
        for key, _, _ in METRICS:
            assert math.isfinite(float(row[key])) and float(row[key]) >= 0
        final = float(row['HV_at_198_DFN_calls'])
        early = float(row['HV_AUC_rounds_0_10'])
        initial = float(row['initial_HV'])
        assert 0 <= initial <= early + 1e-12 <= final + 2e-12 <= 1 + 3e-12
        assert 0 <= float(row['HV_AUC_0_198_DFN_calls']) <= final + 1e-12
        assert math.isclose(final, float(row['HV_after_50_rounds']), abs_tol=1e-12)
        assert int(row['DFN_attributed']) == 198
        for signal in ('voltage', 'temperature'):
            unit = 'mV' if signal == 'voltage' else 'K'
            assert float(row[f'representative_{signal}_MAE_{unit}']) <= float(row[f'representative_{signal}_RMSE_{unit}']) + 1e-12
        if row['mixed_provider'].lower() == 'true':
            mixed.append({k: row[k] for k in ('model', 'seed', 'arm', 'warmstart_provider', 'region_provider')})
    for model in LABELS:
        for seed in SEEDS:
            a, b = (by_key[(model, seed, arm)] for arm in ('A10', 'A11'))
            assert a['initial_HV'] == b['initial_HV']

    combo = ROOT / 'figures/a11_seed_subset_profiles_combo2_20261203'
    original = ROOT / 'figures/a11_seed_subset_profiles_20261203'
    subset = 'set_B_446704_211290_713332'
    selected = read_csv(combo / subset / 'metric_summary.csv')
    reference = {(r['model'], r['metric']): r for r in read_csv(original / subset / 'metric_summary.csv')}
    assert len(selected) == 36
    for row in selected:
        baseline = reference[(row['model'], row['metric'])]
        for key in ('mean', 'normalized_score'):
            assert math.isclose(float(row[key]), float(baseline[key]), abs_tol=1e-12)
        values = [float(by_key[(row['model'], seed, 'A11')][row['metric']]) for seed in (446704, 211290, 713332)]
        assert math.isclose(statistics.mean(values), float(row['mean']), abs_tol=1e-12)
    final_manifest = json.loads((combo / 'manifest.json').read_text(encoding='utf-8'))
    assert final_manifest['source_sha256'] == sha(SOURCE)
    for relative, digest in final_manifest['files'].items():
        assert sha(combo / relative.replace('\\', '/')) == digest
    assert len(final_manifest['normalization_reference_models']) == 8

    report = ['# Experiment 3 Results', '',
              'All tables below use frozen stored results. SD is sample SD across the indicated seeds. '
              'Provider-changing records remain visible; these are descriptive summaries, not unqualified controlled model rankings.', '',
              '## Full Five-Seed Panel', '']
    for arm in ('A11', 'A10'):
        report += [f'### {arm}: ' + ('Full Framework' if arm == 'A11' else 'WarmStart + BO'), '']
        means = []
        for model in LABELS:
            group = [by_key[(model, s, arm)] for s in SEEDS]
            formatted = []
            for key, _, digits in METRICS:
                values = [float(r[key]) for r in group]
                formatted.append(f'{statistics.mean(values):.{digits}f} +/- {statistics.stdev(values):.{digits}f}')
            means.append([LABELS[model], *formatted])
        report += [table(['Model', *(m[1] for m in METRICS)], means), '']
    report += ['## Final Selected A11 Panel', '',
               'Seeds: 446704, 211290, 713332. Values are means +/- sample SD. '
               'GLM and Claude are hidden in this figure only. Normalization and the dashed reference remain based on eight models.', '']
    display = final_manifest['displayed_models']
    subset_metrics = (
        ('initial_HV', 'Initial HV', 6), ('HV_AUC_rounds_0_10', 'Post-Init Early10 HV-AUC', 6),
        ('HV_at_198_DFN_calls', 'Final HV', 6), ('IGD_plus', 'IGD+', 6),
        ('representative_voltage_RMSE_mV', 'U RMSE (mV)', 3),
        ('representative_temperature_RMSE_K', 'T RMSE (K)', 5),
    )
    lookup = {(r['model'], r['metric']): r for r in selected}
    report += [table(['Model', *(m[1] for m in subset_metrics)],
                     [[LABELS[model], *[f"{float(lookup[model, key]['mean']):.{digits}f} +/- {float(lookup[model, key]['sample_SD']):.{digits}f}" for key, _, digits in subset_metrics]] for model in display]), '']
    report += ['## Per-Seed Results', '',
               'Both methods are retained for reproducibility. A11 is the requested model-comparison display arm. '
               'RMSE and MAE share one balanced representative for each run.', '']
    for seed in SEEDS:
        report += [f'### Seed {seed}', '']
        values = []
        for model in LABELS:
            for arm in ('A11', 'A10'):
                row = by_key[(model, seed, arm)]
                values.append([LABELS[model], arm, *[f'{float(row[key]):.{digits}f}' for key, _, digits in METRICS]])
        report += [table(['Model', 'Arm', *(m[1] for m in METRICS)], values), '']
    report += ['## Attributed Resource Ledger', '',
               'Means across five seeds. Initialization is attributed in full to each independently compared arm. '
               'Physical attempts and token counts here describe retained arms; separate archived/failed-attempt ledgers also apply. '
               'Currency cost is unavailable without tariffs. Time is affected by provider and parallel scheduling.', '']
    resource_keys = ('DFN_attributed', 'API_attributed', 'actual_HTTP_attempts_attributed',
                     'total_tokens_attributed', 'DFN_simulation_s', 'GP_fit_s', 'LLM_request_s', 'wall_clock_compute_attributed_s')
    def resource_mean(group, key):
        observed = [float(row[key]) for row in group if row[key] != '']
        if not observed:
            return 'NA'
        text = f'{statistics.mean(observed):.2f}'
        return text if len(observed) == len(group) else f'{text} (n={len(observed)}/{len(group)})'

    values = []
    for model in LABELS:
        for arm in ('A11', 'A10'):
            group = [by_key[(model, s, arm)] for s in SEEDS]
            values.append([LABELS[model], arm, *[resource_mean(group, k) for k in resource_keys]])
    report += [table(['Model', 'Arm', 'DFN', 'Logical API', 'HTTP attempts', 'Reported tokens', 'DFN s', 'GP s', 'LLM s', 'Attributed compute s'], values), '',
               'Full target, paired, token-coverage and provider-stratified data remain in the analysis CSVs.', '']
    (ROOT / 'RESULTS.md').write_text('\n'.join(report), encoding='utf-8')

    index = ['# Figure Archive', '',
             'Every locally retained rendered version is included. The final publication choice is the six-model combination-2 folder. '
             'PNG previews are for inspection; PDFs/SVGs are editable/vector exports where available.', '']
    order = ['a11_seed_subset_profiles_combo2_20261203', 'a11_seed_subset_profiles_20261203', 'formal-v1-final-20261122']
    figure_count = 0
    for folder in order:
        base = ROOT / 'figures' / folder
        index += [f'## {folder}', '']
        for pdf in sorted(base.rglob('*.pdf')):
            prefix = pdf.with_suffix('')
            formats = []
            for ext in ('pdf', 'svg', 'png', 'tiff'):
                candidate = prefix.with_suffix('.' + ext)
                if candidate.exists():
                    formats.append(f'[{ext.upper()}]({candidate.relative_to(ROOT).as_posix()})')
            index.append(f'- `{prefix.relative_to(base).as_posix()}`: ' + ' | '.join(formats))
            figure_count += int(pdf.name != 'experiment3_all_figures.pdf')
        index += ['']
    (ROOT / 'FIGURE_INDEX.md').write_text('\n'.join(index), encoding='utf-8')

    secret = re.compile(rb'sk-[A-Za-z0-9_-]{12,}|gh[pousr]_[A-Za-z0-9_]{20,}|Bearer\s+[A-Za-z0-9_.-]{15,}')
    excluded = {'BUNDLE_MANIFEST.json', 'PUBLICATION_AUDIT.json'}
    inventory = []
    for path in sorted(ROOT.rglob('*')):
        if not path.is_file() or '__pycache__' in path.parts or path.name in excluded:
            continue
        if path.suffix not in ('.gz', '.zip', '.bin'):
            assert not secret.search(path.read_bytes()), 'Secret-like content: ' + str(path.relative_to(ROOT))
        assert path.stat().st_size < 100 * 1024 * 1024, 'GitHub file-size limit: ' + path.name
        inventory.append({'path': path.relative_to(ROOT).as_posix(), 'bytes': path.stat().st_size, 'sha256': sha(path)})
    audit = {'created_utc': datetime.now(timezone.utc).isoformat(), 'experiment': 'experiment3-comparison',
             'completed_arms': len(rows), 'models': len(LABELS), 'seeds': list(SEEDS),
             'source_sha256': sha(SOURCE), 'final_displayed_models': display,
             'final_seeds': [446704, 211290, 713332], 'figure_families': figure_count,
             'preserved_final_scores': 36, 'normalization_reference_models': 8,
             'mixed_provider_arms': mixed,
             'checks': ['80 unique completed arm slots', '198 attributed DFN solves per arm',
                        'nonnegative finite endpoint metrics', 'initial HV <= post-init Early10 AUC <= final HV',
                        'end-to-end AUC <= final HV', 'same initialization HV within paired arms',
                        'same representative MAE <= RMSE', 'final HV equals final-round HV',
                        '36 selected means and scores unchanged from eight-model panel',
                        'final exported figures match original manifest hashes', 'secret-like token scan passed'],
             'limits': ['No new solver execution', 'No new paid API requests',
                        'No new trajectory-level numerical audit in this publication pass',
                        'Gateway model identity not independently verified', 'Selected-seed descriptive panels']}
    (ROOT / 'PUBLICATION_AUDIT.json').write_text(json.dumps(audit, indent=2) + '\n')
    inventory.append({'path': 'PUBLICATION_AUDIT.json', 'bytes': (ROOT / 'PUBLICATION_AUDIT.json').stat().st_size,
                      'sha256': sha(ROOT / 'PUBLICATION_AUDIT.json')})
    manifest = {'experiment': 'experiment3-comparison', 'files': inventory,
                'file_count': len(inventory), 'bytes': sum(r['bytes'] for r in inventory),
                'extensions': dict(Counter(Path(r['path']).suffix for r in inventory))}
    (ROOT / 'BUNDLE_MANIFEST.json').write_text(json.dumps(manifest, indent=2) + '\n')
    print(json.dumps({'checks': 'passed', 'completed_arms': len(rows), 'figure_families': figure_count,
                      'preserved_final_scores': 36, 'file_count': manifest['file_count'], 'bytes': manifest['bytes']}, indent=2))


if __name__ == '__main__':
    main()
