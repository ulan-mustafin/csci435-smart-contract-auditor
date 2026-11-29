import csv
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SUMMARY = ROOT / "results" / "summary"
FIGURES = ROOT / "figures"

PROMPTS = ["zero_shot", "definitions", "few_shot", "step_by_step"]
PROMPT_NAMES = {
    "zero_shot": "Zero-shot",
    "definitions": "Definitions",
    "few_shot": "Few-shot",
    "step_by_step": "Step-by-step",
}
COLORS = ["#2a78d6", "#eb6834"]
INK = "#1d1d1b"
MUTED = "#6b6a63"
GRID = "#e6e5df"
TYPE_NAMES = {"reentrancy": "Reentrancy", "integer_overflow": "Integer overflow"}

plt.rcParams.update({
    "font.size": 8,
    "axes.titlesize": 8.5,
    "axes.labelsize": 8,
    "legend.fontsize": 7.5,
    "axes.edgecolor": MUTED,
    "axes.labelcolor": INK,
    "xtick.color": MUTED,
    "ytick.color": MUTED,
    "text.color": INK,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "pdf.fonttype": 42,
    "svg.hashsalt": "fixed",
})


def read_csv(name: str) -> list[dict[str, str]]:
    with (SUMMARY / f"{name}.csv").open(encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def configured_models(*experiments: str) -> list[dict]:
    models: list[dict] = []
    for name in experiments:
        path = ROOT / "experiments" / f"{name}.json"
        if path.exists():
            models.extend(json.loads(path.read_text(encoding="utf-8"))["models"])
    return models


def llm_models(rows: list[dict[str, str]], *experiments: str) -> list[str]:
    present = {row["model"] for row in rows}
    exp_names = experiments or ("main",)
    return [
        model["label"]
        for model in configured_models(*exp_names)
        if model["label"] in present
    ]


def row_range(row: dict[str, str] | None, metric: str) -> tuple[float, float, float] | None:
    if row is None:
        return None
    return (
        float(row[f"{metric}_mean"]),
        float(row[f"{metric}_min"]),
        float(row[f"{metric}_max"]),
    )


def style_axis(axis: plt.Axes, ylabel: str) -> None:
    axis.set_ylim(0, 1.05)
    axis.set_ylabel(ylabel)
    axis.yaxis.grid(True, color=GRID, linewidth=0.6)
    axis.set_axisbelow(True)


def draw_bars(axis: plt.Axes, groups: list[str], models: list[str], get_value, get_style=None) -> None:
    width = 0.8 / len(models)
    for index, model in enumerate(models):
        color, hatch = get_style(model) if get_style else (COLORS[index], "")
        means: list[float] = []
        lows: list[float] = []
        highs: list[float] = []
        for group in groups:
            stats = get_value(model, group)
            if stats is None:
                mean_val = low_val = high_val = float("nan")
            else:
                mean_val, low_val, high_val = stats
            means.append(mean_val)
            lows.append(mean_val - low_val)
            highs.append(high_val - mean_val)

        offset = (index - (len(models) - 1) / 2) * width
        positions = [x + offset for x in range(len(groups))]
        axis.bar(
            positions,
            means,
            width * 0.92,
            color=color,
            hatch=hatch,
            edgecolor="white",
            linewidth=0,
            label=model,
            yerr=[lows, highs],
            error_kw={"elinewidth": 0.8, "capsize": 1.5, "ecolor": INK},
        )
    axis.set_xticks(range(len(groups)))


def save_figure(figure: plt.Figure, name: str) -> None:
    FIGURES.mkdir(exist_ok=True)
    # clear metadata so re-running reproduce.py doesn't dirty git status
    figure.savefig(FIGURES / f"{name}.pdf", bbox_inches="tight", metadata={"CreationDate": None, "ModDate": None})
    figure.savefig(FIGURES / f"{name}.png", bbox_inches="tight", dpi=200, metadata={"Software": None})
    plt.close(figure)
    print(f"wrote figures/{name}.pdf and .png")


def detection_figure() -> None:
    rows = [row for row in read_csv("metrics") if row["labels"] == "all"]
    models = llm_models(rows)
    lookup = {(row["model"], row["prompt"], row["scope"]): row for row in rows}

    figure, axes = plt.subplots(2, 2, figsize=(7.0, 4.4), sharey=True)
    for row_index, scope in enumerate(TYPE_NAMES):
        for column, metric in enumerate(("precision", "recall")):
            axis = axes[row_index][column]
            draw_bars(
                axis,
                PROMPTS,
                models,
                lambda model, prompt, s=scope, m=metric: row_range(lookup.get((model, prompt, s)), m),
            )
            slither = lookup.get(("Slither", "-", scope))
            if slither:
                axis.axhline(
                    float(slither[f"{metric}_mean"]),
                    color=INK,
                    linestyle="--",
                    linewidth=1,
                    label="Slither",
                )
            axis.set_xticklabels([PROMPT_NAMES[p] for p in PROMPTS] if row_index else [])
            axis.set_title(f"{TYPE_NAMES[scope]}: {metric}")
            style_axis(axis, metric.capitalize() if column == 0 else "")

    figure.legend(
        *axes[0][0].get_legend_handles_labels(),
        loc="upper center",
        ncol=3,
        frameon=False,
        bbox_to_anchor=(0.5, 1.04),
    )
    figure.tight_layout()
    save_figure(figure, "fig1_detection")


def twins_figure() -> None:
    rows = read_csv("twins")
    models = llm_models(rows)
    lookup = {(row["model"], row["prompt"], row["origin"]): row for row in rows}

    panels = [
        ("public", "Twins of public SmartBugs contracts"),
        ("local", "Twins of locally written contracts"),
    ]
    figure, axes = plt.subplots(1, 2, figsize=(7.0, 2.4), sharey=True)
    for axis, (origin, title) in zip(axes, panels):
        draw_bars(
            axis,
            PROMPTS,
            models,
            lambda model, prompt, o=origin: row_range(lookup.get((model, prompt, o)), "twin_flagged_same_bug"),
        )
        slither = lookup.get(("Slither", "-", origin))
        if slither:
            axis.axhline(
                float(slither["twin_flagged_same_bug_mean"]),
                color=INK,
                linestyle="--",
                linewidth=1,
                label="Slither (reentrancy pairs)",
            )
        axis.set_xticklabels([PROMPT_NAMES[p] for p in PROMPTS])
        axis.set_title(title)
        style_axis(axis, "Fixed twin flagged\nfor the fixed bug" if origin == "public" else "")

    figure.legend(
        *axes[0].get_legend_handles_labels(),
        loc="upper center",
        ncol=3,
        frameon=False,
        bbox_to_anchor=(0.5, 1.08),
    )
    figure.tight_layout()
    save_figure(figure, "fig2_safe_twins")


VARIANTS = [
    ("pre-0.8 vulnerable", "Before 0.8\n(vulnerable)", 1),
    ("0.8-checked safe", "0.8, checked\n(safe)", 0),
    ("0.8-unchecked vulnerable", "0.8, unchecked\n(vulnerable)", 1),
    ("0.8-unchecked safe", "0.8, unchecked\n+ guard (safe)", 0),
]


def versions_figure() -> None:
    rows = read_csv("versions")
    models = llm_models(rows)
    figure, axis = plt.subplots(figsize=(4.6, 2.6))

    def version_stats(model: str, variant: str) -> tuple[float, float, float] | None:
        cells = [row for row in rows if row["model"] == model and row["variant"] == variant]
        if not cells:
            return None
        means = [float(row["flagged_mean"]) for row in cells]
        low = min(float(row["flagged_min"]) for row in cells)
        high = max(float(row["flagged_max"]) for row in cells)
        return sum(means) / len(means), low, high

    draw_bars(axis, [variant for variant, _, _ in VARIANTS], models, version_stats)
    axis.scatter(
        range(len(VARIANTS)),
        [expected for _, _, expected in VARIANTS],
        marker="_",
        s=260,
        color=INK,
        linewidths=1.5,
        label="Correct answer",
        zorder=3,
    )
    axis.set_xticklabels([label for _, label, _ in VARIANTS])
    style_axis(axis, "Answers reporting overflow")
    axis.legend(loc="upper right", frameon=False, ncol=3, bbox_to_anchor=(1.0, 1.18))
    figure.tight_layout()
    save_figure(figure, "fig3_solidity_versions")


def thinking_figure() -> None:
    rows = [row for row in read_csv("metrics") if row["labels"] == "all"]
    settings = {model["label"]: model for model in configured_models("main", "thinking")}
    models = llm_models(rows, "main", "thinking")
    if not any(settings[model]["thinking"] == "adaptive" for model in models):
        return
    lookup = {(row["model"], row["prompt"], row["scope"]): row for row in rows}

    def bar_style(model: str) -> tuple[str, str]:
        setting = settings[model]
        color = COLORS[0] if "sonnet" in setting["model"] else COLORS[1]
        if setting["thinking"] == "off":
            return color, ""
        hatch = "xxxx" if setting["effort"] == "max" else "////"
        return color, hatch

    panels = [
        ("reentrancy", "f1", "Reentrancy: F1"),
        ("integer_overflow", "f1", "Integer overflow: F1"),
        ("overall", "false_alarm", "False alarm rate on safe contracts"),
    ]
    figure, axes = plt.subplots(1, 3, figsize=(7.0, 2.6), sharey=True)
    for axis, (scope, metric, title) in zip(axes, panels):
        draw_bars(
            axis,
            PROMPTS,
            models,
            lambda model, prompt, s=scope, m=metric: row_range(lookup.get((model, prompt, s)), m),
            bar_style,
        )
        axis.set_xticklabels([PROMPT_NAMES[p] for p in PROMPTS], rotation=30, ha="right")
        axis.set_title(title)
        style_axis(axis, "Score" if scope == "reentrancy" else "")

    figure.legend(
        *axes[0].get_legend_handles_labels(),
        loc="upper center",
        ncol=5,
        frameon=False,
        bbox_to_anchor=(0.5, 1.07),
    )
    figure.tight_layout()
    save_figure(figure, "fig4_thinking")


def main() -> None:
    detection_figure()
    twins_figure()
    versions_figure()
    thinking_figure()


if __name__ == "__main__":
    main()
