import io
import json
import urllib.request
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

RAW_DIR = Path("data/raw/stanford_ltcad")
PROCESSED_DIR = Path("data/processed")

CELL_ID_FILE = "Joule_cell_id.csv"
SUM_NAME = "joule_declass_sum"
RAW_NAME = "joule_declass_raw"

URLS = {
    CELL_ID_FILE: "https://raw.githubusercontent.com/viveklam/Joule-Decade-Calendar-Aging/main/Joule_cell_id.csv",
    f"{SUM_NAME}.zip": "https://osf.io/download/4txrk/",   # ~2,3 MB
    f"{RAW_NAME}.zip": "https://osf.io/download/tq6md/",   # ~850 MB (4,1 GB descompactado)
}

# Métricas do arquivo de resumo usadas na tabela principal (as mesmas do artigo):
# 3ª descarga do RPT a C/5 e resistência entre o 3º RPT lento e o 3º RPT rápido.
CAP_METRIC = "RPT0.2C_2_D_capacity"
CAP_HIGHC_METRIC = "RPT_HighC_2_D_capacity"
ENERGY_METRIC = "RPT0.2C_2_D_energy"
RES_METRIC = "Res_SS_2_D"

MAX_CAPACITY_REL = 1.02
MIN_DIAGNOSTICS = 4
QV_POINTS = 500
QV_RPT_CYCLE = 3   # posição (na lista ordenada de ciclos do diagnóstico) da 3ª descarga a C/5


def download_stanford_ltcad(raw_dir=RAW_DIR, include_raw=False):
    """Baixa a tabela de células (GitHub) e os dados do OSF. O raw (~850 MB) só com include_raw=True."""
    raw_dir = Path(raw_dir)
    raw_dir.mkdir(parents=True, exist_ok=True)
    for name, url in URLS.items():
        if name == f"{RAW_NAME}.zip" and not include_raw:
            continue
        target = raw_dir / name
        if not target.exists():
            print(f"baixando {name} ...")
            urllib.request.urlretrieve(url, target)


def _iter_json(raw_dir, name, suffix, cell_ids=None):
    """Percorre os JSON de uma pasta extraída ou, se ela não existir, direto do .zip."""
    folder = Path(raw_dir) / name
    archive = Path(raw_dir) / f"{name}.zip"
    keep = None if cell_ids is None else set(cell_ids)
    if folder.is_dir():
        for path in sorted(folder.glob(f"*{suffix}")):
            cell_id = path.name.split("_")[0]
            if keep is None or cell_id in keep:
                with open(path) as fh:
                    yield cell_id, json.load(fh)
    elif archive.exists():
        with zipfile.ZipFile(archive) as zf:
            for member in sorted(m for m in zf.namelist() if m.endswith(suffix)):
                cell_id = Path(member).name.split("_")[0]
                if keep is None or cell_id in keep:
                    yield cell_id, json.loads(zf.read(member))
    else:
        raise FileNotFoundError(f"Nem {folder} nem {archive} encontrados. Rode download_stanford_ltcad().")


def _read_cell_table(raw_dir):
    cells = pd.read_csv(Path(raw_dir) / CELL_ID_FILE, dtype={"Cell_id": str, "Test_id": str, "Lot": str})
    return cells.set_index("Cell_id")


def load_stanford_ltcad(raw_dir=RAW_DIR, processed_dir=PROCESSED_DIR):
    def build_flags(n, capacity_rel, days):
        flags = np.full(n, "", dtype=object)

        def add(mask, label):
            flags[mask] = np.where(flags[mask] == "", label, flags[mask] + ";" + label)

        if n < MIN_DIAGNOSTICS:
            add(np.ones(n, dtype=bool), "few_diagnostics")
        add(capacity_rel > MAX_CAPACITY_REL, "invalid_capacity")
        dup = np.zeros(n, dtype=bool)
        dup[1:] = np.diff(days) <= 0
        add(dup, "duplicate_diagnostic")
        return flags

    processed_dir = Path(processed_dir)
    processed_dir.mkdir(parents=True, exist_ok=True)
    cells = _read_cell_table(raw_dir)
    frames = []

    for cell_id, obj in _iter_json(raw_dir, SUM_NAME, "_sum.json"):
        summary = pd.read_json(io.StringIO(obj["summary_data"]))
        if summary.empty:
            continue
        info = cells.loc[cell_id]

        days = summary["Calendar_DateTime(days)"].to_numpy(dtype=float)
        capacity = summary[CAP_METRIC].to_numpy(dtype=float)
        capacity_rel = capacity / capacity[0]
        comment = obj.get("comment")
        comment = "" if comment is None or (isinstance(comment, float) and np.isnan(comment)) else str(comment)

        frames.append(pd.DataFrame({
            "dataset": "stanford_ltcad",
            "cell_id": cell_id,
            "cell_type": info["Cell_type"],
            "chemistry": info["Cell_chemistry"],
            "form_factor": info["Form_factor"],
            "lot": info["Lot"],
            "test_id": info["Test_id"],
            "diag_num": summary["diag_num"].to_numpy(dtype=int),
            "date": pd.to_datetime(summary["Calendar_Time(date)"]),
            "time_d": days,
            "time_h": days * 24,
            "capacity_ah": capacity,
            "capacity_rel": capacity_rel,
            "capacity_highc_ah": summary[CAP_HIGHC_METRIC].to_numpy(dtype=float),
            "energy_wh": pd.to_numeric(summary[ENERGY_METRIC], errors="coerce").to_numpy(dtype=float),
            "res_ss_ohm_ah": summary[RES_METRIC].to_numpy(dtype=float),
            "temp_storage_c": float(info["Temperature"]),
            "soc_storage": float(info["SOC"]),
            "recording_freq": info["Approximate Recording Frequency"],
            "comment": comment,
            "flag": build_flags(len(summary), capacity_rel, days),
        }))

    df = pd.concat(frames, ignore_index=True)
    df.to_parquet(processed_dir / "stanford_ltcad.parquet")
    return df


def build_qv_curves(raw_dir=RAW_DIR, processed_dir=PROCESSED_DIR, cell_ids=None, n_points=QV_POINTS):
    """Curvas Q(V) da 3ª descarga a C/5 de cada diagnóstico, numa grade de tensão própria de cada célula.

    cell_ids limita às células indicadas (por padrão, todas as que têm dados brutos).
    """

    def discharge_curve(diag):
        cycles = sorted(diag["Cycle"].unique())
        if len(cycles) <= QV_RPT_CYCLE:
            return None
        seg = diag[(diag["Cycle"] == cycles[QV_RPT_CYCLE]) & (diag["MD"] == "D")]
        if len(seg) < 5:
            return None
        q = seg["Capacity (Ah)"].to_numpy(dtype=float)
        v = seg["Voltage (V)"].to_numpy(dtype=float)
        order = np.argsort(q, kind="stable")
        q, v = q[order], np.minimum.accumulate(v[order])   # tensão monotônica na descarga
        return q, v

    processed_dir = Path(processed_dir)
    processed_dir.mkdir(parents=True, exist_ok=True)
    curves = {}

    for cell_id, obj in _iter_json(raw_dir, RAW_NAME, "_raw.json", cell_ids):
        raw = pd.read_json(io.StringIO(obj["raw_data"]))
        diag_nums, segs = [], []
        for diag_num, diag in raw.groupby("diag_num", sort=True):
            if diag["Cycle"].nunique() < 7:          # mesmo critério de diagnóstico falho do artigo
                continue
            seg = discharge_curve(diag)
            if seg is not None:
                diag_nums.append(int(diag_num))
                segs.append(seg)
        if not segs:
            continue

        v_hi = min(v[0] for _, v in segs)
        v_lo = max(v[-1] for _, v in segs)
        v_grid = np.linspace(v_hi, v_lo, n_points)
        qv = np.array([np.interp(v_grid[::-1], v[::-1], q[::-1])[::-1] for q, v in segs], dtype=np.float32)

        curves[cell_id] = qv
        curves[f"{cell_id}_diag_num"] = np.array(diag_nums)
        curves[f"{cell_id}_v_grid"] = v_grid.astype(np.float32)

    np.savez_compressed(processed_dir / "stanford_ltcad_qv.npz", **curves)
    return curves


if __name__ == "__main__":
    download_stanford_ltcad()
    df = load_stanford_ltcad()
    print(df.shape)
    if (RAW_DIR / f"{RAW_NAME}.zip").exists() or (RAW_DIR / RAW_NAME).is_dir():
        curves = build_qv_curves(cell_ids=df["cell_id"].unique())
        print(f"curvas Q(V): {sum(1 for k in curves if not k.endswith(('_diag_num', '_v_grid')))} células")
