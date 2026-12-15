"""Preference sampling preserves evidence, randomness and the zero-bias model."""

from collections import Counter
from copy import deepcopy
from datetime import UTC, datetime
from hashlib import sha256
from zoneinfo import ZoneInfo

import pytest

from custom_components.adaptive_occupancy_simulator.model import Frame, HybridModel, PartialMask, constrain

START = int(datetime(2026, 10, 5, tzinfo=UTC).timestamp())
TZ = ZoneInfo("UTC")


def targets(length=3, minute=990):
    return [Frame(START + 7 * 86400 + i * 300, 0, minute + i * 5, 0, -10) for i in range(length)]


def block_history(patterns, *, partial=False, minute=990):
    return [
        Frame(
            START + day * 86400 + i * 300,
            mask,
            minute + i * 5,
            0,
            -10,
            not partial,
            "light_unknown" if partial else "",
            1 if partial else None,
            partial,
        )
        for day, pattern in enumerate(patterns)
        for i, mask in enumerate(pattern)
    ]


def varied_history(*, partial=False):
    return block_history(
        [
            [0, 1, 1, 0, 2, 2, 0, 3, 3, 0, 1, 0, 2, 0],
            [0, 2, 2, 0, 1, 1, 0, 3, 3, 0, 2, 0, 1, 0],
        ],
        partial=partial,
    )


# Captured from the unmodified model before preferences were implemented. This
# checks the old seeded trajectories, not merely two paths through the new code.
@pytest.mark.parametrize(
    "probability,partial,expected",
    [
        (0, False, "cc77257d372ea335bf34bc7b85926339dbc01d648aa1b16254327e19a05bee41"),
        (0.5, False, "2faf7e2d21e7dcfde60c62133aa18943cb68db7f88b80ff09b7e438387f9575f"),
        (1, False, "516970eb97e06cad63527ddc07f1f8d94e39be626d046c297a0e967074acff67"),
        (0.8, True, "23fa1fd718efbf1887a40fd0363d61bcf8d47f8b488032d0a94c63d5a3b85ec4"),
    ],
)
def test_zero_bias_preserves_original_seeded_trajectories(config, probability, partial, expected):
    model = HybridModel(
        varied_history(partial=partial),
        {**config, "block_minutes": 15, "bootstrap_probability": probability},
        TZ,
    )
    zero = dict.fromkeys(config["lights"], 0)
    for preferences in (None, {}, zero):
        actual = [model.generate(targets(18), seed, light_biases=preferences) for seed in (0, 7, 42, 1234)]
        assert sha256(repr(actual).encode()).hexdigest() == expected
        if partial:
            assert actual == [
                model.baseline_generate(targets(18), seed, light_biases=preferences)
                for seed in (0, 7, 42, 1234)
            ]


@pytest.mark.parametrize("mode", ["bootstrap", "semi_markov", "partial"])
def test_bias_changes_sample_frequency_without_forcing_a_state(config, mode):
    if mode == "semi_markov":
        frames = block_history([[2, 0, 1, 0, 2, 0, 1, 0, 2]] * 2)
        target, index, probability = targets(2), 1, 0
    else:
        frames = block_history([[0] * 3, [1] * 3], partial=mode == "partial")
        target, index, probability = targets(), 0, 1
    model = HybridModel(frames, {**config, "block_minutes": 15, "bootstrap_probability": probability}, TZ)
    rates = []
    for value in (-1, 0, 1):
        count = 0
        for seed in range(600):
            trajectory = model.generate(target, seed, light_biases={config["lights"][0]: value})
            mask = trajectory[index][1]
            count += bool((mask.values if isinstance(mask, PartialMask) else mask) & 1)
        rates.append(count / 600)
    negative, baseline, positive = rates
    assert 0.1 < negative < 0.35
    assert 0.4 < baseline < 0.6
    assert 0.65 < positive < 0.9
    assert negative + 0.15 < baseline < positive - 0.15


@pytest.mark.parametrize("partial", [False, True])
def test_biased_generation_is_seeded_and_does_not_modify_learning(config, partial):
    model = HybridModel(varied_history(partial=partial), {**config, "block_minutes": 15}, TZ)
    preferences = {config["lights"][0]: 0.75, config["lights"][1]: -0.4}
    before = deepcopy((model.config, model.frames, model.baseline, model.transitions, model.pooled))
    diagnostics = model.diagnostics()
    baseline = model.generate(targets(18), 42)
    first = model.generate(targets(18), 42, light_biases=preferences)
    assert first == model.generate(targets(18), 42, light_biases=preferences)
    assert baseline == model.generate(targets(18), 42)
    assert (model.config, model.frames, model.baseline, model.transitions, model.pooled) == before
    assert model.diagnostics() == diagnostics
    assert preferences == {config["lights"][0]: 0.75, config["lights"][1]: -0.4}


@pytest.mark.parametrize("probability", [0, 0.5, 1])
def test_bias_without_different_observed_alternatives_keeps_original_rng_path(config, probability):
    lights = [*config["lights"], "light.never_observed_on"]
    model = HybridModel(
        varied_history(),
        {**config, "lights": lights, "block_minutes": 15, "bootstrap_probability": probability},
        TZ,
    )
    for seed in range(12):
        assert model.generate(targets(18), seed, light_biases={lights[-1]: 1}) == model.generate(
            targets(18), seed
        )


def test_partial_unknown_target_never_becomes_evidence_or_a_command(config):
    model = HybridModel(varied_history(partial=True), {**config, "block_minutes": 15}, TZ)
    known, unknown = config["lights"]
    for seed in range(12):
        assert model.generate(targets(18), seed, light_biases={unknown: 1}) == model.generate(
            targets(18), seed
        )
        trajectory = model.generate(targets(18), seed, light_biases={known: 1, unknown: 1})
        assert trajectory == model.generate(targets(18), seed, light_biases={known: 1})
        assert all(mask is None or mask.known == 1 for _, mask, _ in trajectory)
        actions = constrain(trajectory, config["lights"], config, seed)
        assert actions and {action.entity_id for action in actions} == {known}


def test_partial_unknown_slots_do_not_amplify_a_brief_known_on_interval(config):
    frames = []
    for day in range(3):
        for i in range(4):
            # Day 0: known OFF. Day 1: known ON. Day 2: one known ON
            # followed by three unknown slots with stale ON bits in the mask.
            known = 1 if day < 2 or i == 0 else 0
            frames.append(
                Frame(
                    START + day * 86400 + i * 300,
                    int(day > 0),
                    990 + i * 5,
                    0,
                    -10,
                    False,
                    "light_unknown",
                    known,
                    True,
                )
            )
    model = HybridModel(frames, {**config, "block_minutes": 20}, TZ)
    counts = Counter()
    for seed in range(600):
        trajectory = model.generate(targets(4), seed, light_biases={config["lights"][0]: 1})
        counts[tuple(mask.values if mask is not None else None for _, mask, _ in trajectory)] += 1
    assert set(counts) == {(0, 0, 0, 0), (1, 1, 1, 1), (1, None, None, None)}
    assert 0.55 < counts[(1, 1, 1, 1)] / 600 < 0.75
    assert 0.15 < counts[(1, None, None, None)] / 600 < 0.3
    assert 0.1 < counts[(0, 0, 0, 0)] / 600 < 0.25


def test_complete_model_fallback_uses_same_partial_bias(config):
    full = block_history([[0] * 3, [0] * 3], minute=540)
    partial = [
        Frame(f.ts + 3600, f.mask, f.minute, f.weekend, f.elevation, False, "light_unknown", 1, True)
        for f in block_history([[0] * 3, [1] * 3], minute=1080)
    ]
    model = HybridModel(full + partial, {**config, "block_minutes": 15}, TZ)
    assert model.complete_ready
    for value in (-1, 1):
        preferences = {config["lights"][0]: value}
        for seed in range(12):
            actual = model.generate(targets(minute=1080), seed, light_biases=preferences)
            assert actual == model.baseline_generate(
                targets(minute=1080), seed + 71, light_biases=preferences
            )
            assert {source for _, _, source in actual} == {"baseline_partial"}


def test_bias_does_not_widen_time_solar_or_day_type_filters(config):
    eligible = block_history([[0] * 3, [1] * 3])
    ineligible = []
    for day, minute, weekend, elevation in ((2, 540, 0, -10), (3, 990, 1, -10), (4, 990, 0, 30)):
        ineligible.extend(
            Frame(START + day * 86400 + i * 300, 3, minute + i * 5, weekend, elevation) for i in range(3)
        )
    model = HybridModel(
        eligible + ineligible, {**config, "block_minutes": 15, "bootstrap_probability": 1}, TZ
    )
    for seed in range(24):
        actual = model.generate(targets(), seed, light_biases=dict.fromkeys(config["lights"], 1))
        assert {mask for _, mask, _ in actual} <= {0, 1}
        assert {source for _, _, source in actual} == {"bootstrap"}


def test_bias_never_changes_readiness_or_invents_cold_start_data(config):
    config = {**config, "minimum_days": 7, "block_minutes": 15}
    model = HybridModel(block_history([[0] * 3, [1] * 3], partial=True), config, TZ)
    biases = dict.fromkeys(config["lights"], 1)
    assert not model.ready
    assert model.generate(targets(), 42, light_biases=biases) == []
    assert any(
        mask is not None for _, mask, _ in model.generate(targets(), 42, preview=True, light_biases=biases)
    )
    assert not model.ready
    cold = HybridModel([], config, TZ)
    assert cold.generate(targets(), 42, light_biases=biases) == []
    assert all(mask is None for _, mask, _ in cold.generate(targets(), 42, preview=True, light_biases=biases))


def test_many_light_biases_remain_bounded_and_stochastic(config):
    lights = [f"light.room_{i}" for i in range(48)]
    full = (1 << len(lights)) - 1
    model = HybridModel(
        block_history([[0] * 3, [full] * 3]),
        {**config, "lights": lights, "block_minutes": 15, "bootstrap_probability": 1},
        TZ,
    )
    for bias, lower, upper in ((-1, 0.02, 0.15), (1, 0.87, 0.98)):
        counts = Counter(
            model.generate(targets(), seed, light_biases=dict.fromkeys(lights, bias))[0][1]
            for seed in range(800)
        )
        assert set(counts) == {0, full}
        assert lower < counts[full] / 800 < upper


def test_nonfinite_and_unconfigured_bias_values_are_neutral(config):
    model = HybridModel(varied_history(), {**config, "block_minutes": 15}, TZ)
    invalid = {
        config["lights"][0]: float("nan"),
        config["lights"][1]: float("inf"),
        "light.unconfigured": 1,
    }
    assert model.generate(targets(18), 42, light_biases=invalid) == model.generate(targets(18), 42)
    for seed in range(12):
        assert model.generate(targets(18), seed, light_biases={config["lights"][0]: 100}) == model.generate(
            targets(18), seed, light_biases={config["lights"][0]: 1}
        )


def test_biased_joint_patterns_still_obey_dwell_and_capacity_constraints(config):
    config = {
        **config,
        "block_minutes": 15,
        "bootstrap_probability": 1,
        "maximum_lights_on": 1,
        "minimum_dwell_minutes": 10,
        "maximum_on_minutes": 15,
        "jitter_seconds": 0,
    }
    # Long donors cover the target's entire time range while only containing
    # the two observed joint states: both OFF or both ON.
    model = HybridModel(block_history([[0] * 36, [3] * 36]), config, TZ)
    trajectory = model.generate(targets(30), 42, light_biases=dict.fromkeys(config["lights"], 1))
    assert {mask for _, mask, _ in trajectory} <= {0, 3}
    actions = constrain(trajectory, config["lights"], config, 42)
    assert actions
    active, changed, since = set(), {}, {}
    for action in actions:
        if action.entity_id in changed:
            assert action.ts - changed[action.entity_id] >= 600
        changed[action.entity_id] = action.ts
        if action.on:
            active.add(action.entity_id)
            since[action.entity_id] = action.ts
        else:
            if action.entity_id in since:
                assert action.ts - since.pop(action.entity_id) <= 900
            active.discard(action.entity_id)
        assert len(active) <= 1
