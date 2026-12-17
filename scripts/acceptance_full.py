#!/usr/bin/env python3
"""PRITHVI FROZEN ACCEPTANCE GATE v2 (owner-written; includes API + UI sections).

OWNER-WRITTEN. Do NOT weaken, delete, or skip checks to make them pass.
If a check itself is genuinely buggy, fix ONLY that bug, and log the reason in docs/agent.md.
Run:  .venv/bin/python scripts/acceptance_full.py [--only D|M|A|U|H|C|X]
"""
from __future__ import annotations

import io
import json
import math
import os
import random
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = ROOT / ".venv" / "bin" / "python"
API = "http://127.0.0.1:8000"
UI = "http://127.0.0.1:5173"
RESULTS: list[tuple[str, bool, str]] = []
PROCS: list[subprocess.Popen] = []
ONLY = sys.argv[sys.argv.index("--only") + 1] if "--only" in sys.argv else ""


def check(cid: str, ok: bool, detail: str = "") -> bool:
    if ONLY and not cid.startswith(ONLY):
        return ok
    RESULTS.append((cid, bool(ok), detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {cid}: {detail}")
    return bool(ok)


def wanted(prefix: str) -> bool:
    return not ONLY or ONLY == prefix


def http(method: str, url: str, body: object | None = None, timeout: int = 120) -> tuple[int, bytes]:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()
    except Exception as e:  # noqa: BLE001
        return 0, str(e).encode()


def jget(path: str, **kw: object) -> tuple[int, dict]:
    st, raw = http("GET", API + path, **kw)  # type: ignore[arg-type]
    try:
        return st, json.loads(raw)
    except Exception:  # noqa: BLE001
        return st, {}


def jpost(path: str, body: object, **kw: object) -> tuple[int, dict]:
    st, raw = http("POST", API + path, body, **kw)  # type: ignore[arg-type]
    try:
        return st, json.loads(raw)
    except Exception:  # noqa: BLE001
        return st, {}


def ensure(url: str, cmd: list[str], cwd: Path, env: dict[str, str] | None = None, wait: int = 90) -> bool:
    if http("GET", url, timeout=3)[0] == 200:
        return True
    PROCS.append(subprocess.Popen(cmd, cwd=cwd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
    end = time.time() + wait
    while time.time() < end:
        if http("GET", url, timeout=3)[0] == 200:
            return True
        time.sleep(1.5)
    return False


def hav_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    r = 6371.0
    p1, p2 = math.radians(a[1]), math.radians(b[1])
    dp, dl = p2 - p1, math.radians(b[0] - a[0])
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def tile_xy(lon: float, lat: float, z: int) -> tuple[int, int]:
    n = 2**z
    return int((lon + 180.0) / 360.0 * n), int((1.0 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2.0 * n)


def main() -> int:
    import yaml

    events = yaml.safe_load((ROOT / "config" / "events.yaml").read_text())["events"]
    fid_raw = next(k for k, v in events.items() if v.get("flagship"))
    fid, ev = fid_raw.lower(), events[fid_raw]
    reg = ROOT / "data" / "regions" / fid
    out = reg / "outputs"
    min_bytes = {
        "dem_glo30.tif": 1_000_000, "s1_pre_median.tif": 50_000_000, "s1_post.tif": 50_000_000,
        "road_graph.graphml": 1_000_000, "jrc_water.tif": 10_000, "worldcover.tif": 10_000,
        "hand.tif": 100_000, "worldpop.tif": 10_000, "outputs/flood_mask.cog.tif": 10_000,
        "outputs/flood_polygons.geojson": 10_000, "outputs/exposure.json": 50,
    }

    # ---------------- DATA ----------------
    if wanted("D"):
        miss = [f for f, mb in min_bytes.items() if not (reg / f).exists() or (reg / f).stat().st_size < mb]
        for stem in ("buildings", "facilities", "districts"):
            if not [p for p in reg.glob(f"{stem}.*") if p.stat().st_size > 1000]:
                miss.append(stem + ".*")
        check("D1_files", not miss, f"missing_or_too_small={miss}")
        try:
            import rasterio
            with rasterio.open(reg / "outputs" / "flood_mask.cog.tif") as s:
                check("D1b_cog_overviews", bool(s.overviews(1)), f"overviews={s.overviews(1)}")
        except Exception as e:  # noqa: BLE001
            check("D1b_cog_overviews", False, str(e))
        try:
            st = json.loads((out / "stats.json").read_text())
            m = st.get("masked_out_pct_by_mask", {})
            ok = (st.get("pre_scene_count", 0) > 1 and m.get("permanent_water", 0) > 0
                  and (m.get("hand", 0) > 0 or m.get("slope", 0) > 0) and st.get("flooded_area_km2", 0) > 0)
            check("D2_stats", ok, f"pre_scene_count={st.get('pre_scene_count')} masks={m}")
        except Exception as e:  # noqa: BLE001
            check("D2_stats", False, str(e))
        try:
            ex = json.loads((out / "exposure.json").read_text())
            ok = (all(ex.get(k, 0) > 0 for k in ("people_exposed", "buildings_exposed", "roads_inundated_km"))
                  and len(ex.get("by_district", [])) >= 2 and "hospitals_in_flood" in ex and "hospitals_cut_off" in ex)
            check("D3_exposure", ok, {k: ex.get(k) for k in ("people_exposed", "buildings_exposed", "roads_inundated_km")})
        except Exception as e:  # noqa: BLE001
            ex = {}
            check("D3_exposure", False, str(e))
        bcount = 0
        for p in reg.glob("buildings.*"):
            try:
                if p.suffix == ".geojson":
                    bcount = len(json.loads(p.read_text()).get("features", []))
                elif p.suffix == ".parquet":
                    import pyarrow.parquet as pq
                    bcount = pq.read_metadata(p).num_rows
            except Exception:  # noqa: BLE001
                pass
        check("D4_buildings_count", bcount >= 1000, f"buildings={bcount}")

    # ---------------- ML ----------------
    if wanted("M"):
        try:
            b = json.loads((ROOT / "models" / "benchmark_results.json").read_text())
            ms = b.get("models", [])
            num = lambda v: isinstance(v, (int, float))  # noqa: E731
            ok = (len(ms) >= 3 and any("prithvi" in m.get("name", "").lower() for m in ms)
                  and not any("agreement" in m.get("name", "").lower() for m in ms)
                  and all(all(num(m.get(k)) for k in ("iou", "f1", "precision", "recall")) for m in ms)
                  and all("sen1floods11" in str(m.get("ground_truth", b.get("ground_truth", ""))).lower() for m in ms)
                  and all(m.get("chips_evaluated", 0) >= 10 for m in ms)
                  and all(num(m.get("india_iou")) and m.get("india_chips_evaluated", 0) >= 1 for m in ms)
                  and all(m.get("iou", 0) > 0.05 and m.get("f1", 0) > 0.05 for m in ms)
                  and next((m.get("iou", 0) for m in ms if "prithvi" in m.get("name", "").lower()), 0) >= 0.3
                  and next((m.get("runtime_s", 0) for m in ms if "prithvi" in m.get("name", "").lower()), 0) >= 10)
            check("M1_benchmark", ok, f"models={[(m.get('name'), m.get('iou'), m.get('runtime_s')) for m in ms]}")
        except Exception as e:  # noqa: BLE001
            check("M1_benchmark", False, str(e))

    # ---------------- API ----------------
    need_api = wanted("A") or wanted("U")
    route_o = route_d = None
    if need_api:
        env = os.environ.copy()
        env["PYTHONPATH"] = os.pathsep.join(str(p) for p in sorted((ROOT / "packages").glob("*/src")))
        up = ensure(API + "/v1/health", [str(PY), "-m", "uvicorn", "prithvi_api.app:app", "--host", "127.0.0.1", "--port", "8000"], ROOT, env)
        check("A0_api_up", up, API)
    if wanted("A") and need_api:
        _, hz = jget(f"/v1/regions/{fid}/hazards")
        layers = {l.get("id"): l for l in hz.get("layers", [])}
        need = {"flood", "permanent_water", "sar_pre", "sar_post", "roads_inundated", "hillshade", "hand"}
        fields = ("name", "legend", "unit", "acquired_at", "provenance_badge", "source")
        bad = [i for i in need if i not in layers or any(not layers[i].get(f) for f in fields)]
        sp = layers.get("sar_post", {}).get("acquired_at", "")
        check("A1_layers", not bad and str(sp)[:10] == str(ev.get("post_datetime", ""))[:10], f"bad={bad} sar_post={sp}")
        bbox = ev["bbox"]
        clon, clat = (bbox[0] + bbox[2]) / 2, (bbox[1] + bbox[3]) / 2
        z = 10
        cx, cy = tile_xy(clon, clat, z)
        from PIL import Image

        def tile_has_alpha(layer_id: str) -> tuple[bool, bytes]:
            url = layers.get(layer_id, {}).get("tile_url", "")
            first = b""
            for dx in range(-3, 4):
                for dy in range(-3, 4):
                    u = url.replace("{t}", "0").replace("{z}", str(z)).replace("{x}", str(cx + dx)).replace("{y}", str(cy + dy))
                    st, raw = http("GET", API + u if u.startswith("/") else u)
                    if st == 200 and raw[:4] == b"\x89PNG":
                        first = first or raw
                        if Image.open(io.BytesIO(raw)).convert("RGBA").getchannel("A").getextrema()[1] > 0:
                            return True, raw
            return False, first
        ok_f, tf = tile_has_alpha("flood")
        ok_s, ts = tile_has_alpha("sar_post")
        check("A2_tiles", ok_f and ok_s and tf != ts, f"flood_nonempty={ok_f} sar_nonempty={ok_s}")
        st, imp = jget(f"/v1/regions/{fid}/impact")
        try:
            ex = json.loads((out / "exposure.json").read_text())
            check("A3_impact", st == 200 and imp.get("people_exposed") == ex.get("people_exposed") and imp.get("people_exposed", 0) > 0, f"api={imp.get('people_exposed')} file={ex.get('people_exposed')}")
        except Exception as e:  # noqa: BLE001
            check("A3_impact", False, str(e))
        # sample real O/D from the real graph
        try:
            import networkx as nx
            G = nx.read_graphml(reg / "road_graph.graphml")
            comp = sorted(max(nx.weakly_connected_components(G), key=len))
            rng = random.Random(42)

            def pt(n: str) -> dict:
                return {"lon": float(G.nodes[n]["x"]), "lat": float(G.nodes[n]["y"])}

            def pair() -> tuple[dict, dict]:
                for _ in range(500):
                    a, b2 = rng.choice(comp), rng.choice(comp)
                    if hav_km((pt(a)["lon"], pt(a)["lat"]), (pt(b2)["lon"], pt(b2)["lat"])) > 4:
                        return pt(a), pt(b2)
                raise RuntimeError("no far pair")
            (o1, d1), (o2, d2) = pair(), pair()
            route_o, route_d = o1, d1
            _, r1 = jpost("/v1/safepath/route", {"region_id": fid, "origin": o1, "destination": d1}, timeout=180)
            _, r2 = jpost("/v1/safepath/route", {"region_id": fid, "origin": o2, "destination": d2}, timeout=180)
            p1, p2 = (r1.get("paths") or [{}])[0], (r2.get("paths") or [{}])[0]
            ok = (len(p1.get("coordinates", [])) >= 3 and len(p2.get("coordinates", [])) >= 3
                  and isinstance(p1.get("risk_score"), (int, float)) and isinstance(p1.get("avoided_segments"), list)
                  and bool(r1.get("assumptions")) and "data_age" in r1 and p1.get("coordinates") != p2.get("coordinates"))
            check("A4_route", ok, f"coords={len(p1.get('coordinates', []))}/{len(p2.get('coordinates', []))} keys={sorted(r1.keys())[:8]}")
            _, j1 = jpost("/v1/safepath/journey", {"region_id": fid, "origin": o1, "destination": d1, "mode": "road"}, timeout=180)
            check("A5_journey", bool(j1.get("verdict")) and "first_disruption" in j1, f"verdict={j1.get('verdict')}")
        except Exception as e:  # noqa: BLE001
            check("A4_route", False, f"{type(e).__name__}: {e}")
            check("A5_journey", False, "skipped: graph/route setup failed")
        _, ss = jget("/v1/sources/status")
        srcs = ss.get("sources", [])

        def fresh(s: dict) -> bool:
            try:
                t = datetime.fromisoformat(str(s["checked_at"]).replace("Z", "+00:00"))
                return isinstance(s.get("latency_ms"), (int, float)) and (datetime.now(timezone.utc) - t).total_seconds() < 300
            except Exception:  # noqa: BLE001
                return False
        check("A6_sources", bool(srcs) and all(fresh(s) for s in srcs), f"sources={len(srcs)}")
        _, val = jget(f"/v1/scenarios/{fid}/validation")
        okv = val.get("status") in ("ok", "no_reference") and (val.get("status") == "no_reference" and bool(val.get("reason")) or isinstance(val.get("metrics", {}).get("iou"), (int, float)))
        check("A7_validation", okv, f"status={val.get('status')}")

    # ---------------- UI ----------------
    if wanted("U") and need_api:
        up = ensure(UI, ["npm", "run", "dev", "--", "--host", "127.0.0.1", "--port", "5173"], ROOT / "apps" / "web")
        check("U0_ui_up", up, UI)
        if up:
            env = os.environ.copy()
            env["UI_URL"] = UI
            env["SHOT_DIR"] = str(ROOT / "docs" / "screenshots")
            if route_o and route_d:
                env["ROUTE_O"], env["ROUTE_D"] = json.dumps(route_o), json.dumps(route_d)
            pr = subprocess.run(["node", "tests/acceptance_ui.mjs"], cwd=ROOT / "apps" / "web", env=env, capture_output=True, text=True, timeout=420)
            line = next((l for l in pr.stdout.splitlines()[::-1] if l.startswith("RESULTS_JSON:")), "")
            if line:
                for r in json.loads(line[len("RESULTS_JSON:"):]):
                    check(r["id"], r["ok"], r.get("detail", ""))
            else:
                check("U0_runtime", False, (pr.stderr or pr.stdout)[-400:])

    # ---------------- HYGIENE ----------------
    if wanted("H"):
        hc = subprocess.run([str(PY), "scripts/check_no_hardcode.py"], cwd=ROOT, capture_output=True, text=True)
        src = (ROOT / "scripts" / "check_no_hardcode.py").read_text()
        check("H1_no_hardcode", hc.returncode == 0 and "scripts" in src and "apps" in src, (hc.stdout or hc.stderr).strip()[-120:])
        bad = []
        for base in ("packages", "apps/web/src", "infra", "scripts"):
            for p in (ROOT / base).rglob("*"):
                if p.suffix in (".py", ".ts", ".tsx") and not {"node_modules", ".venv", "cdk.out", "__pycache__"} & set(p.parts) and p.name not in ("acceptance_full.py", "check_no_hardcode.py"):
                    t = p.read_text(errors="ignore")
                    if re.search(r"\bTODO\b|NotImplemented", t):
                        bad.append(str(p.relative_to(ROOT)))
        check("H2_no_todo", not bad, f"files={bad[:5]}")
        snap = lambda: sorted((str(p.relative_to(ROOT)), p.stat().st_size) for p in (ROOT / "data").rglob("*") if p.is_file())  # noqa: E731
        before = snap()
        pt = subprocess.run([str(ROOT / ".venv" / "bin" / "pytest"), "-o", "addopts=", "-q", "-p", "no:cacheprovider"], cwd=ROOT, capture_output=True, text=True)
        m = re.search(r"(\d+) passed", pt.stdout)
        n = int(m.group(1)) if m else 0
        integ = list((ROOT / "tests" / "integration").glob("test_*.py"))
        check("H3_pytest", pt.returncode == 0 and n >= 90 and bool(integ), f"passed={n} integration_files={len(integ)}")
        check("H4_tests_leave_data_untouched", before == snap(), "data/ snapshot before/after pytest")

    # ---------------- AWS (synth only) ----------------
    if wanted("C"):
        env = os.environ.copy()
        env["PATH"] = f"{ROOT / '.venv' / 'bin'}:{env.get('PATH', '')}"
        try:
            sy = subprocess.run(["cdk", "synth", "--quiet"], cwd=ROOT / "infra", env=env, capture_output=True, text=True, timeout=300)
            tpls = list((ROOT / "infra" / "cdk.out").glob("*.template.json"))
            types: set[str] = set()
            for t in tpls:
                types |= {r.get("Type", "") for r in json.loads(t.read_text()).get("Resources", {}).values()}
            req = {"AWS::S3::Bucket", "AWS::CloudFront::Distribution", "AWS::Lambda::Function", "AWS::ApiGatewayV2::Api", "AWS::DynamoDB::Table", "AWS::SNS::Topic", "AWS::Budgets::Budget", "AWS::CloudWatch::Alarm"}
            forb = {t for t in types if t.startswith(("AWS::RDS::", "AWS::ElasticLoadBalancingV2::")) or t == "AWS::EC2::NatGateway"}
            check("C1_cdk_synth", sy.returncode == 0 and len(tpls) >= 5 and req <= types and not forb, f"rc={sy.returncode} templates={len(tpls)} missing={sorted(req - types)} forbidden={sorted(forb)} {(sy.stderr or '')[-150:]}")
        except FileNotFoundError:
            check("C1_cdk_synth", False, "cdk CLI not found (npm i -g aws-cdk) / aws-cdk-lib missing in .venv")
        cost = ROOT / "docs" / "cost.md"
        mt = re.search(r"total[^0-9\n]*\$?\s*([0-9]+(?:\.[0-9]+)?)", cost.read_text(), re.I) if cost.exists() else None
        check("C2_cost_doc", bool(mt) and float(mt.group(1)) < 60, f"total={mt.group(1) if mt else None}")

    # ---------------- DOCS ----------------
    if wanted("X"):
        try:
            rd = (ROOT / "README.md").read_text()
            st = json.loads((out / "stats.json").read_text())
            ex = json.loads((out / "exposure.json").read_text())
            bn = json.loads((ROOT / "models" / "benchmark_results.json").read_text())
            pri = next(m for m in bn["models"] if "prithvi" in m["name"].lower())
            nums = [str(round(st["flooded_area_km2"])), f"{pri['iou']:.2f}"]
            pe = int(ex["people_exposed"])
            ok = all(n in rd for n in nums) and (str(pe) in rd or f"{pe:,}" in rd)
            check("X1_readme_real_numbers", ok, f"looked_for={nums + [str(pe)]}")
        except Exception as e:  # noqa: BLE001
            check("X1_readme_real_numbers", False, str(e))
        ag = (ROOT / "docs" / "agent.md").read_text() if (ROOT / "docs" / "agent.md").exists() else ""
        miss = [w for w in ("W-A", "W-B", "W-C", "W-D", "W-E", "W-F", "W-I", "W-J") if w not in ag]
        check("X2_agent_log", not miss, f"missing_entries={miss}")
        ds = ROOT / "docs" / "demo_script.md"
        check("X3_demo_script", ds.exists() and "AWS" in ds.read_text(), "docs/demo_script.md")

    for p in PROCS:
        p.terminate()
    passed = sum(1 for _, ok, _ in RESULTS if ok)
    print(f"\nACCEPTANCE SUMMARY: {passed}/{len(RESULTS)} PASSED")
    return 0 if passed == len(RESULTS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
