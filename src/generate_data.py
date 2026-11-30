"""
Generate the baseline simulated dataset for the fictional "Sonoran Fabrication & Assembly" plant.

Period: 2026-06-01 to 2026-11-30, Monday-Friday, two shifts per day
Lines: FAB-1 (welding), FAB-2 (CNC machining), ASM-1 and ASM-2 (final assembly)
Simulation rules are documented in src/plant_sim.py (SIM_RULES).

Usage:  python src/generate_data.py   ->  writes CSVs to data/raw/
"""
from pathlib import Path
from plant_sim import simulate, write_csvs

SEED = 42
OUT = Path(__file__).resolve().parent.parent / "data" / "raw"

if __name__ == "__main__":
    sim = simulate(seed=SEED)
    write_csvs(sim, OUT)
    print(f"workers: {len(sim['workers'])}  certifications: {len(sim['certifications'])}  "
          f"attendance rows: {len(sim['attendance'])}  production rows: {len(sim['production'])}")
