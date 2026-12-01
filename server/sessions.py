"""Bounded fixed slots, separate state files; legacy state preserved."""
from pathlib import Path
SLOTS=("default","slot2","slot3","slot4")
def session_path(path,slot):
    if slot not in SLOTS:raise ValueError("unknown session")
    p=Path(path)
    return p if slot=="default" else p.with_name(p.stem+"."+slot+p.suffix)
