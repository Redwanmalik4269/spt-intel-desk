"""Rebuild the capital adequacy peer analysis from the hand-checked inputs in data/fsa/peer/.

Inputs (edited by hand, every figure with its report and PDF page):
  records.csv     capital figures (Tier 1, Tier 2, total capital, RWA, ratios), solo and consolidated
  fs_selected.csv balance sheet and income statement items read from the statements
  fs_manual.csv   items read by eye where automatic reading failed (these override fs_selected.csv)
  aq_manual.csv   asset quality and liquidity: NPL, provision shortfall, deferral, leverage, LCR, NSFR
Thresholds: config/peer_capital.yaml.

Outputs: capital_tidy.csv, capital_latest.csv, metrics_inst.csv, validation.csv, coverage_status.csv
in data/fsa/peer/, and with --excel the workbook in site/data/peer/. No network, no AI calls.

  python scripts/fsa/peer/run.py            # recompute the CSVs
  python scripts/fsa/peer/run.py --excel    # also rebuild the Excel workbook
Then run `python -m pipeline.export` to refresh site/data/peer.json.
"""
import os, runpy, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE.parents[2] / "data" / "fsa" / "peer"


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    steps = ["analyze", "metrics", "q3", "coverage"] + (["build_xlsx", "build_metrics_xlsx", "build_q3_xlsx"] if "--excel" in argv else [])
    os.chdir(DATA)
    sys.path.insert(0, str(HERE.parents[2]))
    for s in steps:
        print(f"== {s}")
        runpy.run_path(str(HERE / f"{s}.py"), run_name="__main__")
    return 0


if __name__ == "__main__":
    sys.exit(main())
