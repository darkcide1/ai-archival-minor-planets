"""engine: common layer (statuses, rule files, network, provenance). No torch here, numpy only where needed."""
from pathlib import Path

ENGINE = Path(__file__).resolve().parent.parent          # engine/ (same tree on the Mac and on the GPU machine)
VERSION = "0.1"
