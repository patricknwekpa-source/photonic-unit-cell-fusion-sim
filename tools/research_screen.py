"""Reproducible research screens. Never write calibration or release inputs."""

from pathlib import Path
import json, math, hashlib, subprocess, tempfile, argparse
import numpy as np
import yaml, gdstk, shapely as sh
from scipy.spatial.distance import cdist
from scipy.optimize import brentq
from scipy.linalg import eigh_tridiagonal

ROOT = Path(__file__).resolve().parents[1]


def config(name):
    return yaml.safe_load((ROOT / "config" / name).read_text())


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def require(cond, reason):
    if not cond:
        raise ValueError(reason)


def read(p):
    return json.loads(p.read_text())


def regions(path):
    lib = gdstk.read_gds(path)
    require(lib.unit == 1e-6 and lib.precision == 1e-9, "GDS units")
    (top,) = lib.top_level()
    layers = {k: [] for k in (203, 204, 39, 41, 22, 99, 100)}
    for p in top.get_polygons():
        require(p.datatype == 0 and p.layer in layers, "Unexpected layer")
        layers[p.layer].append(sh.Polygon(p.points).buffer(0))
    return {k: sh.union_all(v, grid_size=0.001) for k, v in layers.items()}


def verify(a, b):
    for i in (203, 204, 99):
        require(
            not a[i].is_empty and a[i].symmetric_difference(b[i]).area < 1e-6,
            "Baseline drift " + str(i),
        )
    for d in (a, b):
        require(d[22].is_empty and d[100].is_empty, "Unapproved opening or label")
        heaters = list(d[39].geoms)
        pads = list(d[41].geoms)
        require(len(heaters) == 8 and len(pads) == 16, "Metal region counts")
        adj = np.array([[x.intersection(y).area > 0 for y in pads] for x in heaters])
        require(
            np.all(adj.sum(0) == 1) and np.all(adj.sum(1) == 2), "Terminal assignments"
        )
        require(
            d[99].covers(d[39].union(d[41]))
            and d[203].union(d[204]).distance(d[39].union(d[41])) > 0,
            "Crossing or die escape",
        )
    return {str(k): [round(d[k].area, 5) for d in (a, b)] for k in a}


def kernel(t):
    # Insulating surface, oxide slab over a semi-infinite Si half space.
    # Neumann surface source and conductivity reflection series.
    k = t["oxide_k_w_mk_nominal"]
    ks = t["silicon_k_w_mk_nominal"]
    z = t["top_oxide_thickness_um"] + t["sin_thickness_um"] / 2
    h = z + t["sin_thickness_um"] / 2 + t["box_thickness_um"]
    r = np.r_[0, np.geomspace(0.001, 2500, 7000)]
    v = 1 / np.hypot(r, z)
    q = (k - ks) / (k + ks)
    for n in range(1, 1201):
        v += q**n * (1 / np.hypot(r, 2 * h * n - z) + 1 / np.hypot(r, 2 * h * n + z))
    return r, v * 1e6 / (2 * np.pi * k)


def samples(poly, step):
    x, y, X, Y = poly.bounds
    grid = np.mgrid[x + step / 2 : X : step, y + step / 2 : Y : step].reshape(2, -1).T
    sh.prepare(poly)
    pts = grid[sh.contains_xy(poly, *grid.T)]
    require(len(pts) > 0, "Unresolved heater")
    return pts


def thermal(d, centers, radius, t, step, n, green):
    theta = np.arange(n) * 2 * np.pi / n
    rings = centers[:, None, :] + radius * np.stack(
        [np.cos(theta), np.sin(theta)], axis=1
    )
    # Average point responses in 3-D over each film footprint and ring.
    cols = []
    for j, poly in enumerate(sorted(d[39].geoms, key=lambda x: x.centroid.x)):
        pts = samples(poly, step)
        require(np.linalg.norm(pts.mean(0) - centers[j]) < 90, "Heater association")
        col = []
        for ring in rings:
            acc = 0.0
            for block in np.array_split(pts, math.ceil(len(pts) / 512)):
                acc += np.interp(cdist(ring, block), *green).sum()
            col.append(acc / (n * len(pts)))
        cols.append(col)
    m = np.array(cols).T
    require(np.isfinite(m).all() and (m > 0).all(), "Nonphysical Green response")
    return m


def response(d, centers, radius, t, length, rho, w, thick):
    green = kernel(t)
    coarse = thermal(d, centers, radius, t, 1, 256, green)
    fine = thermal(d, centers, radius, t, 0.5, 512, green)
    diagonal = np.diag(fine)
    return dict(
        ideal_ohm=rho * length * 1e6 / (w * thick),
        K_per_W=fine.tolist(),
        mean_self_K_per_W=float(diagonal.mean()),
        max_neighbor_over_self=float(
            np.max((fine - np.diag(diagonal)) / diagonal[None, :])
        ),
        max_relative_quadrature_change=float(np.max(abs(fine - coarse) / fine)),
    )


def em(o, settings):
    sec = o["cross_section"]
    out = {}
    with tempfile.TemporaryDirectory() as tmp:
        exe = tmp + "/patch"
        subprocess.run(
            ["g++", "-O3", "-std=c++17", str(ROOT / "tools/yee_patch.cpp"), "-o", exe],
            check=True,
        )
        for pair, name in enumerate(["bus_ring", "ring_ring"]):
            rows = []
            for res in settings["yee_resolutions"]:
                require(res in (10, 20), "Unsupported Yee thickness grid")
                vec = [
                    res,
                    pair,
                    o["sin_refractive_index"]["n_1550"],
                    o["sio2_refractive_index"]["n_1550"],
                    sec["ring_radius_um"],
                    sec["core_width_um"],
                    sec["edge_gap_um"],
                    o["wavelength_nm"] / 1000,
                ]
                val, peak = map(
                    float,
                    subprocess.check_output([exe, *map(str, vec)], text=True).split(),
                )
                rows.append(
                    dict(px_um=res, cross_window_E2_fraction=val, peak_monitor_E2=peak)
                )
            out[name] = rows
    return out


def slab(k, n, cl, w):
    a = w / 2
    V = k * a * math.sqrt(n * n - cl * cl)
    u = brentq(
        lambda v: v * math.tan(v) - math.sqrt(max(0, V * V - v * v)),
        0,
        min(V, np.pi / 2 - 1e-10),
    )
    gamma = math.sqrt(V * V - u * u) / a
    norm = a * (1 + np.sinc(2 * u / np.pi)) + math.cos(u) ** 2 / gamma

    def intensity(x):
        x = np.abs(x)
        return (
            np.where(
                x < a,
                np.cos(x * u / a) ** 2,
                math.cos(u) ** 2 * np.exp(-2 * gamma * np.maximum(0, x - a)),
            )
            / norm
        )

    return math.hypot(cl, gamma / k), intensity, gamma


def absorption(d, centers, o, t):
    # First-order scalar profile sampled over the actual metal footprints.
    s = o["cross_section"]
    k = 2 * np.pi / (o["wavelength_nm"] / 1000)
    cl = o["sio2_refractive_index"]["n_1550"]
    n = o["sin_refractive_index"]["n_1550"]
    nv, iz, gz = slab(k, n, cl, s["core_height_um"])
    ne, ix, _ = slab(k, nv, cl, s["core_width_um"])
    out = {}
    for layer in [39, 41]:
        overlaps = np.zeros(8)
        for p in d[layer].geoms:
            pts = samples(p, 0.25)
            for j, c in enumerate(centers):
                if p.distance(sh.Point(c)) > s["ring_radius_um"] + 20:
                    continue
                overlaps[j] += (
                    ix(np.linalg.norm(pts - c, axis=1) - s["ring_radius_um"]).sum()
                    * 0.25**2
                    / (2 * np.pi * s["ring_radius_um"])
                )
        # Both layers placed at oxide surface for a common sensitivity case.
        z = t["top_oxide_thickness_um"] + s["core_height_um"] / 2
        frac = overlaps * iz(z) * (-np.expm1(-2 * gz * 0.22)) / (2 * gz)
        out[str(layer)] = dict(
            mean_overlap=float(frac.mean()),
            dB_cm_per_unit_imaginary_relative_permittivity=float(
                10 / np.log(10) * 1e4 * k * frac.mean() / ne
            ),
            absolute_loss_dB_cm=None,
        )
    return out


def splitting(o, w, h, g, dx=0.02):
    require(min(w, h, g) > 0, "Invalid geometry")
    k = 2 * np.pi / (o["wavelength_nm"] / 1000)
    cl = o["sio2_refractive_index"]["n_1550"]
    nv = slab(k, o["sin_refractive_index"]["n_1550"], cl, h)[0]
    x = abs(np.arange(-5 + dx / 2, 5, dx))
    fill = np.clip(
        (np.minimum(x + dx / 2, g / 2 + w) - np.maximum(x - dx / 2, g / 2)) / dx, 0, 1
    )
    diag = k * k * (cl * cl + fill * (nv * nv - cl * cl)) - 2 / dx**2
    vals = eigh_tridiagonal(
        diag,
        np.full(len(x) - 1, 1 / dx**2),
        select="i",
        select_range=(len(x) - 2, len(x) - 1),
        eigvals_only=True,
    )
    require(vals[0] > (k * cl) ** 2, "Both modes must be guided")
    return float(np.diff(np.sqrt(vals))[0] / 2)


def optimize(o, s):
    cs = o["cross_section"]
    w, h, g = map(cs.get, ["core_width_um", "core_height_um", "edge_gap_um"])
    k0 = splitting(o, w, h, g)
    rng = np.random.default_rng(s["seed"])
    dw, dh = rng.uniform(-1, 1, (2, s["samples"])) * np.array(
        [[s["width_bias_bound_um"]], [s["height_bias_bound_um"]]]
    )
    rows = []
    for gap in sorted(set([g] + s["gap_options_um"])):
        # Keep pitch fixed during a common fabrication bias.
        k = np.array([splitting(o, w + a, h + b, gap - a) for a, b in zip(dw, dh)])
        rows.append(
            dict(
                gap_um=gap,
                baseline=gap == g,
                nominal_per_um=splitting(o, w, h, gap),
                p05_p50_p95_per_um=np.quantile(k, [0.05, 0.5, 0.95]).tolist(),
                rms_relative_to_target=float(
                    np.sqrt(np.mean((k / k0 - s["normalized_target"]) ** 2))
                ),
            )
        )
    return dict(
        target_per_um=k0 * s["normalized_target"],
        baseline_half_dx_per_um=splitting(o, w, h, g, 0.01),
        candidates=rows,
        selected_gap_um=min(rows, key=lambda x: x["rms_relative_to_target"])["gap_um"],
        promoted=False,
    )


def channel(v, mu, phase, sigma, loss, eff):
    require(
        all(math.isfinite(x) for x in [v, mu, phase, sigma, loss, eff])
        and 0 <= v <= 1
        and 0 <= eff <= 1
        and min(mu, sigma, loss) >= 0,
        "Invalid channel",
    )
    lam = (v * math.exp(-2 * mu)) ** 2
    coherence = math.cos(phase) * math.exp(-sigma * sigma / 2)
    # Entanglement fidelity relative to ideal CZ for a random controlled phase.
    fe = lam * (10 + 6 * coherence) / 16 + (1 - lam) / 16
    return dict(
        process_fidelity=fe,
        conditional_average=(4 * fe + 1) / 5,
        single_photon_detection=eff * 10 ** (-loss / 10),
    )


def quantum(s):
    gate = config("quantum_gate_fidelity.yaml")
    p = gate["scenario"]
    target = gate["gate"]["required_conditional_average_gate_fidelity"]
    require(
        target == 0.99 and gate["gate"]["fusion_stages"] == 2,
        "Review changed fidelity contract",
    )

    def run(sig):
        return channel(
            p["two_photon_visibility"],
            p["extra_pair_mean_per_source"],
            p["phase_error_mean_rad"],
            sig,
            p["chip_loss_db"],
            p["detector_efficiency"],
        )

    return dict(
        target=target,
        legacy=run(p["phase_error_sigma_rad"]),
        phase_sweep=[dict(rms_rad=x, **run(x)) for x in s["phase_rms_rad"]],
        verified=False,
    )


def build():
    a = config("open_pdk_architecture.yaml")["architecture"]
    r = config("sin300_r1_external_contact.yaml")["architecture"]
    s = config("research_screen.json")
    m = config("sin300_material_properties.yaml")
    t = m["thermal"]
    o = m["optical"]
    f = config("sin300_3d_curved_coupler_fdtd.yaml")["model"]
    sec = o["cross_section"]
    require(
        [
            sec[x]
            for x in [
                "core_width_um",
                "edge_gap_um",
                "ring_radius_um",
                "core_height_um",
            ]
        ]
        == [1.2, 0.5, 80, 0.3]
        and o["wavelength_nm"] == 1550
        and t["top_oxide_thickness_um"] == 2
        and t["box_thickness_um"] == 3
        and f["substrate"]["refractive_index_1550"] == 3.47772,
        "Revisit diagnostic patch geometry",
    )
    base = ROOT / "gds/open_pdk_sin300"
    rev = ROOT / "gds/open_pdk_sin300_r1"
    b = read(base / "sin300_ring_heater_candidate_manifest.json")
    q = read(rev / "r1_layer_geometry_report.json")
    paths = [base / Path(b["master_file"]).name, rev / q["master"]["file"]]
    require(digest(paths[1]) == q["master"]["sha256"], "R1 report mismatch")
    require(
        b["pdk_commit"]
        == q["source_optical_baseline"]["pdk_commit"]
        == m["provenance"]["pdk_commit"]
        == r["pdk_commit"],
        "PDK drift",
    )
    centers = np.array([x["center_um"] for x in b["per_ring"]])
    require(
        centers.shape == (8, 2)
        and np.allclose(
            centers,
            [x["center_um"] for x in q["measured_gds_optical_geometry"]["per_ring"]],
            rtol=0,
            atol=0.002,
        ),
        "Centers drift",
    )
    masks = list(map(regions, paths))
    areas = verify(*masks)
    lengths = [
        b["per_ring"][0]["heater_centerline_length_um"],
        q["geometry"]["centerline_lengths_um"][0],
    ]
    h = config("sin300_heater_model.yaml")
    rho = float(h["electrical"]["tin_resistivity_ohm_m"])
    require(
        a["heater_design"]["candidate_filament_width_um"]
        == r["heater"]["width_um"]
        == 2
        and h["geometry"]["heater_thickness_um"] == 0.22,
        "Recheck heater assumptions",
    )
    report = dict(
        scope="SIMULATED_SCENARIOS_ONLY",
        inputs=s,
        mask_sha256=list(map(digest, paths)),
        areas_um2_R0_R1=areas,
        quantum=quantum(s),
        designs={},
        numerically_qualified=False,
        experimental_data=None,
        fabrication_ready=False,
    )
    for i, d in enumerate(masks):
        report["designs"]["R" + str(i)] = dict(
            thermal=response(d, centers, 80, t, lengths[i], rho, 2, 0.22),
            metal=absorption(d, centers, o, t),
        )
    report["gap_search"] = optimize(o, s)
    report["shared_dielectric_patch"] = em(o, s)
    return report


if __name__ == "__main__":
    out = ROOT / "results/research_screen.json"
    out.parent.mkdir(exist_ok=True)
    result = build()
    out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    print("Research screens completed. Physical qualification remains open.")
