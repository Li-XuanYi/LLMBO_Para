"""Small-budget upstream tests with offline defaults."""
import ast
import sys
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

import numpy as np
import torch

from __main__ import N_INIT, SEED, UPSTREAM, train_data


def mobo_osd(ledger):
    sys.path.insert(0, str(UPSTREAM / "osd"))
    from mobo_osd.mobo_osd import (
        MOBO_OSD, ParetoEstimationSet, StandardScaler, estimate_mean_and_std,
        get_reference_directions, train_gp,
    )

    x, y = train_data(ledger)
    problem = SimpleNamespace(bounds=np.tile([0., 1.], (6, 1)), input_dims=6,
                              num_objectives=2, ref_point=np.ones(2))
    model = MOBO_OSD(problem, ledger.maximum, batch_size=2, n_init=N_INIT, n_beta=4)
    model.observed_x, model.observed_f = x.numpy(), y.numpy()
    scaler = StandardScaler().fit(model.observed_f)
    model.observed_f_scaled = scaler.transform(model.observed_f)
    reference = scaler.transform([problem.ref_point])[0]
    boundary = model._compute_boundary_points()
    direction = model._compute_osd(boundary)
    origins = get_reference_directions("energy", 2, model.n_beta, seed=SEED) @ boundary
    gp = train_gp(model.observed_x, model.observed_f_scaled)
    patches = [model._optimize_osb_subprob(6, origin, direction, gp, model.observed_x,
                                          model.observed_f_scaled) for origin in origins]
    candidates = np.vstack(patches)
    labels = np.repeat(np.arange(len(patches)), [len(x) for x in patches])
    pfs = ParetoEstimationSet(n=100, xs=model.observed_x, ys=model.observed_f_scaled,
                              boundary_points=boundary, ortho_direction=direction)
    pfs.insert_data(candidates, estimate_mean_and_std(candidates, gp)[0], labels)
    pfs.update_cell()
    candidates = np.concatenate([p for p in pfs.x if len(p)])
    labels = np.concatenate([p for p in pfs.ids if len(p)])
    mask = labels >= 0
    if len(set(labels[mask])) < model.batch_size:
        raise RuntimeError("Insufficient distinct MOBO-OSD regions for batch smoke test")
    new_x, _ = model.select_by_hvi_kb(candidates[mask], gp, labels[mask], reference)
    feedback = [ledger.evaluate(z) for z in new_x]
    model.observed_x = np.vstack([model.observed_x, new_x])
    model.observed_f = np.vstack([model.observed_f, feedback])
    return {"batch_size": 2, "n_beta": 4, "completed_batches": 1,
            "feedback_after_batch": True, "execution": "serial directions for smoke"}


def scalar_loss(y):
    return .5 * y.max(dim=-1, keepdim=True).values + .025 * y.sum(dim=-1, keepdim=True)


def lmabo(ledger, live_api=None):
    sys.path.insert(0, str(UPSTREAM / "lmabo"))
    from constants import ACQ_TYPE_MAPPING

    # Load the author's response parser without importing provider SDKs or key.py.
    code = ast.parse((UPSTREAM / "lmabo/llm_helper.py").read_text(encoding="utf-8"))
    cls = next(n for n in code.body if isinstance(n, ast.ClassDef) and n.name == "ConversationHolder")
    parser = next(n for n in cls.body if isinstance(n, ast.FunctionDef)
                  and n.name == "_api_process_suggestion_response")
    import re
    scope = {"re": re}
    exec(compile(ast.Module(body=[parser], type_ignores=[]), "upstream_response_parser", "exec"), scope)
    replies = ["LogEI: exploit the learned surface.", "UCB: explore uncertain candidates."]

    class Conversation:
        def __init__(self, *args, first_prompt, full_choice_list, default_choice, **kwargs):
            self.first_prompt = first_prompt
            self.full_choice_list, self.default_choice = full_choice_list, default_choice
            self.messages = []
            self.sent = 0

        def suggest_acq_type(self, prompt):
            if live_api:
                # The upstream acknowledgement is a separate round trip.
                opening = self.first_prompt.strip().removesuffix(
                    "Firstly, just give a brief confirmation that you understand "
                    "the task and the available acquisition functions.").rstrip()
                text = live_api.complete([
                    {"role": "system", "content": opening},
                    {"role": "user", "content": prompt + "\nAnswer this step in one line, "
                     "using 'Acquisition abbreviation: justification'. Do not acknowledge setup."},
                ])
                choice, colon, reason = text.partition(":")
                if not colon or choice.strip() not in self.full_choice_list or not reason.strip():
                    raise ValueError("Invalid LMABO acquisition reply; fallback disabled")
            else:
                text = replies[self.sent]
            self.sent += 1
            result = scope[parser.name](self, text)
            selected = result[0] if isinstance(result, tuple) else result
            if live_api:
                live_api.record.update(parsed=True, selected_acquisition=selected)
            return selected

        def last_guess(self, _prompt):
            pass

    transport = ModuleType("llm_helper")
    transport.ConversationHolder = Conversation
    sys.modules["llm_helper"] = transport
    import lmabo as upstream

    x, y = train_data(ledger)
    bounds = torch.tensor([[0.] * 6, [1.] * 6], dtype=x.dtype)

    def objective(z):
        values = [ledger.evaluate(row.detach().cpu().numpy()) for row in z.reshape(-1, 6)]
        return scalar_loss(torch.tensor(values, dtype=x.dtype)).squeeze(-1)

    # Regret is not reported; the fake optimum is an unused runner placeholder.
    objective._optimal_value = 0.0
    with patch.object(upstream, "ConversationHolder", Conversation):
        optimizer = upstream.LanguageModelAssistedAdaptiveBO(
            objective, x, scalar_loss(y), bounds, ledger.maximum - N_INIT)
        _, _, _, _, choices, _ = optimizer.optimize()
    if not all(c in ACQ_TYPE_MAPPING for c in choices) or (not live_api and choices != ["LogEI", "UCB"]):
        raise ValueError(f"LMABO choices misparsed: {choices}")
    return {"LLM": "live API" if live_api else "mock responses passed through upstream parser",
            "choices": choices,
            "scalarization": "fixed balanced augmented Tchebycheff"}


def lgbo(ledger, live_api=None):
    sys.path.insert(0, str(next(UPSTREAM.glob("LGBO-*"))))
    from lgbo_core import ContinuousSpace, propose_lgbo_batch
    from prompt import parse_assistant_response

    x, y = train_data(ledger)
    loss = scalar_loss(y)
    if live_api:
        from live_api import battery_preference
        names, preference = battery_preference(live_api, ledger, loss.flatten().tolist())
    else:
        names = [f"x{i}" for i in range(6)]
        preference = parse_assistant_response(
            "[region, [[0.15,0.2,0.2,0.2,0.2,0.2], [0.8,0.7,0.7,0.7,0.7,0.7]], 0.8]")
        if preference["mode"] != "region":
            raise ValueError("Mock region did not parse")
    space = ContinuousSpace(names, [(0., 1.)] * 6)
    modes = []
    while len(ledger.history) < ledger.maximum:
        _, plan, candidates = propose_lgbo_batch(
            X_norm=x, y=loss, parsed_preference=preference, space=space, goal="min",
            batch_q=1, cand_size=256, grid_size=32, num_paths_batch=64,
            seed=SEED + len(modes))
        modes.append(plan["mode"])
        if live_api:
            from lgbo_core import serialize_plan
            live_api.record["applied_plan"] = serialize_plan(plan)
            if plan["mode"] == "none":
                raise ValueError("LGBO did not apply the parsed preference")
        result = torch.tensor([ledger.evaluate(candidates[0].numpy())], dtype=x.dtype)
        x, loss = torch.cat((x, candidates)), torch.cat((loss, scalar_loss(result)))
    if any(m == "none" for m in modes):
        raise ValueError("LGBO did not apply the region")
    return {"LLM": "live API" if live_api else "mock region passed through upstream parser",
            "plan_modes": modes,
            "scalarization": "fixed balanced augmented Tchebycheff", "q": 1}


ADAPTERS = {"MOBO-OSD": mobo_osd, "LMABO": lmabo, "LGBO": lgbo}
