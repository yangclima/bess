import re
from pathlib import Path

import h5py
import numpy as np
import pandas as pd

RAW_DIR = Path("data/raw")
PROCESSED_DIR = Path("data/processed")
BATCHES = [
    ("2017-05-12_batchdata_updated_struct_errorcorrect.mat", 1),
    ("2017-06-30_batchdata_updated_struct_errorcorrect.mat", 2),
    ("2018-04-12_batchdata_updated_struct_errorcorrect.mat", 3),
]

Q_NOM = 1.1
V_GRID = np.linspace(3.6, 2.0, 1000)
MAX_CAPACITY_REL = 1.02
POLICY_PATTERN = re.compile(r"^\s*([\d.]+)C\(([\d.]+)%\)-([\d.]+)C\s*$")


def load_severson(raw_dir=RAW_DIR, processed_dir=PROCESSED_DIR, batches=BATCHES):
    def decode(f, ref):
        return "".join(chr(c) for c in f[ref][()].ravel())

    def parse_policy(policy):
        match = POLICY_PATTERN.match(policy)
        if match is None:
            return np.nan, np.nan, np.nan, np.nan
        c1, soc_switch, c2 = float(match[1]), float(match[2]) / 100, float(match[3])
        c_mean = 0.8 / (soc_switch / c1 + (0.8 - soc_switch) / c2)
        return c1, soc_switch * 100, c2, c_mean

    def build_flags(base_flag, capacity_rel):
        flags = np.full(len(capacity_rel), base_flag, dtype=object)
        invalid = capacity_rel > MAX_CAPACITY_REL
        flags[invalid] = np.where(flags[invalid] == "",
                                  "invalid_capacity",
                                  flags[invalid] + ";invalid_capacity")
        return flags

    processed_dir = Path(processed_dir)
    processed_dir.mkdir(parents=True, exist_ok=True)
    frames = []

    for file_name, batch_num in batches:
        qv_curves = {}

        with h5py.File(Path(raw_dir) / file_name, "r") as f:
            batch = f["batch"]

            for i in range(batch["summary"].shape[0]):
                cell_id = f"b{batch_num}c{i}"
                summary = f[batch["summary"][i, 0]]
                cycles = f[batch["cycles"][i, 0]]

                cycle = summary["cycle"][()].ravel()[1:].astype(int)
                q_dis = summary["QDischarge"][()].ravel()[1:]
                duration_min = np.array([f[r][()].max() for r in cycles["t"][()].ravel()[1:]])
                qv = np.array([f[r][()].ravel() for r in cycles["Qdlin"][()].ravel()[1:]],
                              dtype=np.float32)

                n = len(cycle)
                if not (len(q_dis) == len(duration_min) == qv.shape[0] == n):
                    raise ValueError(
                        f"{cell_id}: cycle={n}, QDischarge={len(q_dis)}, "
                        f"t={len(duration_min)}, Qdlin={qv.shape[0]}"
                    )

                q_ref = np.median(q_dis[:10])
                capacity_rel = q_dis / q_ref
                time_h = np.concatenate(([0.0], np.cumsum(duration_min)[:-1])) / 60

                raw_policy = decode(f, batch["policy_readable"][i, 0])
                base_flag = "newstructure" if raw_policy.endswith("-newstructure") else ""
                policy = raw_policy.replace("-newstructure", "")
                c1, soc_switch, c2, c_mean = parse_policy(policy)

                frames.append(pd.DataFrame({
                    "dataset": "severson",
                    "cell_id": cell_id,
                    "chemistry": "LFP",
                    "cycle": cycle,
                    "time_h": time_h,
                    "efc": np.cumsum(q_dis) / Q_NOM,
                    "policy": policy,
                    "capacity_ah": q_dis,
                    "capacity_rel": capacity_rel,
                    "temp_avg_c": summary["Tavg"][()].ravel()[1:],
                    "temp_max_c": summary["Tmax"][()].ravel()[1:],
                    "temp_min_c": summary["Tmin"][()].ravel()[1:],
                    "c_rate_chg": c_mean,
                    "c_rate_chg_1": c1,
                    "soc_switch": soc_switch,
                    "c_rate_chg_2": c2,
                    "soc_min": 0.0,
                    "soc_max": 100.0,
                    "flag": build_flags(base_flag, capacity_rel),
                }))

                qv_curves[cell_id] = qv
                qv_curves[f"{cell_id}_cycle"] = cycle

        np.savez_compressed(processed_dir / f"severson19_qv_b{batch_num}.npz",
                            v_grid=V_GRID, **qv_curves)

    df = pd.concat(frames, ignore_index=True)
    df.to_parquet(processed_dir / "severson.parquet")
    return df


if __name__ == "__main__":
    df = load_severson()
    print(df.shape)