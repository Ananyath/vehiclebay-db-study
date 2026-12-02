import os
import re
import matplotlib.pyplot as plt
import numpy as np

def extract_times(filepath):
    if not os.path.exists(filepath):
        return None
    with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
        content = f.read()
    matches = re.findall(r"Execution Time:\s*([0-9.]+)\s*ms", content)
    return [float(x) for x in matches[:5]]

scales = [
    ("10k", "baseline_10k.txt", "optimized_10k.txt"),
    ("100k", "baseline_100k.txt", "optimized_100k.txt"),
    ("1M", "baseline_1m.txt", "optimized_1m.txt"),
]

queries = ["Q1: Vehicle History", "Q2: Mech Schedule", "Q3: Monthly Rev", "Q4: Overdue Cust", "Q5: Top Customers"]
available = []

print("\n=== BENCHMARK SUMMARY TABLE (Execution Time in ms) ===")
print(f"{'Scale':<6} | {'Query':<20} | {'Baseline (ms)':<14} | {'Optimized (ms)':<14} | {'Speedup'}")
print("-" * 72)

for label, base_f, opt_f in scales:
    base_t = extract_times(os.path.join("results", base_f))
    opt_t = extract_times(os.path.join("results", opt_f))
    if base_t and opt_t and len(base_t) == 5 and len(opt_t) == 5:
        available.append((label, base_t, opt_t))
        for q_name, b_val, o_val in zip(queries, base_t, opt_t):
            speedup = f"{b_val / o_val:.2f}x" if o_val > 0 else "N/A"
            print(f"{label:<6} | {q_name:<20} | {b_val:<14.3f} | {o_val:<14.3f} | {speedup}")

if not available:
    print("No complete result pairs found in results/ yet.")
    exit()

fig, axes = plt.subplots(1, len(available), figsize=(6 * len(available), 5), sharey=False)
if len(available) == 1:
    axes = [axes]

x = np.arange(len(queries))
width = 0.35

for ax, (label, base_t, opt_t) in zip(axes, available):
    ax.bar(x - width / 2, base_t, width, label="Baseline (No Index)", color="#d9534f")
    ax.bar(x + width / 2, opt_t, width, label="Optimized (Indexed)", color="#5cb85c")
    ax.set_title(f"Dataset Scale: {label} Rows")
    ax.set_ylabel("Execution Time (ms)")
    ax.set_xticks(x)
    ax.set_xticklabels(queries, rotation=25, ha="right")
    ax.legend()
    ax.grid(axis="y", linestyle="--", alpha=0.5)

plt.tight_layout()
out_path = os.path.join("results", "query_comparison.png")
plt.savefig(out_path, dpi=200)
print(f"\nSaved chart to {out_path}")