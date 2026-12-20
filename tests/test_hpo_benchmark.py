from copy import deepcopy

import pytest
from sklearn.model_selection import ParameterGrid

from hpo import benchmark
from hpo.config import load_hpo


def test_grid_budget():
    hpo = load_hpo()

    grid = benchmark.build_grid(hpo)

    assert len(grid["C"]) == 10
    assert len(list(ParameterGrid(grid))) == 20

    assert min(grid["C"]) == pytest.approx(0.001)
    assert max(grid["C"]) == pytest.approx(100)

    assert grid["class_weight"] == [None, "balanced"]


def test_invalid_grid_budget():
    hpo = deepcopy(load_hpo())
    hpo["n_trials"] = 19

    with pytest.raises(ValueError):
        benchmark.build_grid(hpo)


@pytest.mark.parametrize(
    "method",
    ["grid_search", "optuna"],
)
def test_search_budget(monkeypatch, method):
    hpo = load_hpo()
    grid = benchmark.build_grid(hpo)

    def fake_objective(trial, cfg, X, y, folds, hpo):

        space = hpo["search_space"]

        trial.suggest_float(
            "C",
            space["C"]["low"],
            space["C"]["high"],
            log=True,
        )

        trial.suggest_categorical(
            "class_weight",
            space["class_weight"],
        )

        trial.set_user_attr("folds_evaluated", folds)
        trial.set_user_attr("cv_business_cost", 10.0)

        return 0.75

    monkeypatch.setattr(
        benchmark,
        "objective",
        fake_objective,
    )

    summary, rows = benchmark.run_search(
        method,
        hpo,
        None,
        None,
        None,
        grid,
    )

    assert summary["total_trials"] == 20
    assert summary["completed"] == 20
    assert summary["failed"] == 0
    assert summary["folds_evaluated"] == 60

    assert len(rows) == 20

    if method == "grid_search":
        configs = {(row["C"], row["class_weight"]) for row in rows}

        assert len(configs) == 20
