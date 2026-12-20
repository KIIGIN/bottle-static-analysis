"""Plot the observed results. Matplotlib is only needed for this step."""
import argparse
import json
from pathlib import Path


def detection_counts(cases):
    instruments = ["ruff", "pylint", "mypy"]
    counts = [sum(tool in case["detected_by"] for case in cases) for tool in instruments]
    tests = {i for i, case in enumerate(cases) if case["tests"]["result"] == "fail"}
    analysis = {i for i, case in enumerate(cases) if case["detected_by"]}
    return [*counts, len(analysis), len(tests), len(tests | analysis)]


def draw(path, labels, values, title, xlabel, maximum=None):
    import matplotlib.pyplot as plt

    with plt.rc_context({"font.size": 12, "font.family": "DejaVu Sans"}):
        fig, ax = plt.subplots(figsize=(8.4, 1.65 + len(labels) * 0.48), layout="constrained")
        colors = ["#366785"] * (len(labels) - 1) + ["#007467"]
        bars = ax.barh(labels, values, color=colors, height=0.56)
        ax.invert_yaxis()
        ax.set_xlim(0, (maximum or max(values)) * 1.16)
        ax.set_axisbelow(True)
        ax.grid(axis="x", color="#dbe2e7")
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0, pad=6)
        if maximum:
            ax.set_xticks(range(0, maximum + 1, 2))
            numbers = [str(v) for v in values]
        else:
            numbers = [f"{v:.3f}".replace(".", ",") for v in values]
        ax.bar_label(bars, labels=numbers, padding=5, color="#16394a")
        ax.set_xlabel(xlabel, labelpad=8)
        ax.set_title(title, loc="left", pad=14, fontsize=14, color="#16394a")
        fig.savefig(path, dpi=200, facecolor="white")
        plt.close(fig)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--metrics", type=Path, default=Path("reports"))
    parser.add_argument("--out", type=Path, default=Path("reports/charts"))
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    controls = json.loads((args.metrics / "cases.json").read_text())
    timing = json.loads((args.metrics / "timing.json").read_text())
    if controls["release"] != timing["release"]:
        raise ValueError("Measurements refer to different revisions")
    cases = controls["cases"]
    medians = timing["medians"]
    draw(args.out / "detection.png",
         ["Ruff", "Pylint", "mypy", "Все анализаторы", "Тесты", "Тесты и анализ"],
         detection_counts(cases), "Обнаружение контрольных дефектов",
         f"Число обнаруженных дефектов из {len(cases)}", len(cases))
    draw(args.out / "tools.png", ["Ruff", "Pylint", "mypy"],
         [medians["tool_seconds"][t] for t in ("ruff", "pylint", "mypy")],
         "Время анализа изменённого файла", "Медиана времени запуска, с")
    draw(args.out / "timing.png", ["Тесты", "Тесты и анализ"],
         [medians["tests_only"], medians["parallel"]],
         "Длительность проверки изменений", "Медиана времени проверки, с")


if __name__ == "__main__":
    main()
