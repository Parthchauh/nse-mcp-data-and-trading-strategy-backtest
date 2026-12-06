"""python replay.py INPUT_DIR OUTPUT_DIR. The caller supplies the versioned register via this wrapper."""
import sys,runpy
from pathlib import Path

here=Path(__file__).resolve().parent
out=Path(sys.argv[2])
out.mkdir(exist_ok=True,parents=True)
g=runpy.run_path(str(here.parent/"qps_phase1/baseline.py"),init_globals={"replay_settings":{"action_register":here/"actions_v2.csv"}})
runpy.run_path(str(here.parent/"qps_phase2/diagnose.py"),init_globals={"diagnostic_dir":out,"ledger_dir":out,"replay":g})
