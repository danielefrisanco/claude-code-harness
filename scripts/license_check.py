#!/usr/bin/env python3
"""Look up an OSS package's license and classify it against harness.yaml's dependencies policy.

No third-party dependencies: queries each ecosystem's public JSON registry API over HTTPS
(PyPI, npm, crates.io) with the stdlib. If the network is unavailable or the package/ecosystem
is unknown, says so explicitly instead of guessing — never invent a license.

Usage:
  license_check.py check <package> --eco pypi|npm|cargo [--version X]
                                           look up the license, classify it, print JSON
  license_check.py classify <spdx-id>     classify an SPDX id you already know, no network call
  license_check.py policy                 print the effective dependencies policy

Exit code 0 = allowed, 1 = review required, 2 = disallowed, 3 = unknown (treat as review required).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.error
import urllib.request

from harness_lib import cfg_get, find_project_root, load_config

TIMEOUT = 10
UA = {"User-Agent": "harness-plugin-license-check/1.0"}


def http_json(url: str) -> dict | None:
    try:
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return json.loads(r.read().decode())
    except (urllib.error.URLError, TimeoutError, ValueError, OSError):
        return None


def normalize_spdx(raw: str | None) -> str | None:
    if not raw:
        return None
    raw = raw.strip()
    # common free-text -> SPDX cleanup
    aliases = {
        "MIT License": "MIT", "Apache 2.0": "Apache-2.0", "Apache License 2.0": "Apache-2.0",
        "Apache Software License": "Apache-2.0", "BSD License": "BSD-3-Clause",
        "BSD": "BSD-3-Clause", "ISC License": "ISC", "The Unlicense": "Unlicense",
        "GNU General Public License v3": "GPL-3.0", "GNU General Public License v2": "GPL-2.0",
        "GNU Lesser General Public License v3": "LGPL-3.0", "Mozilla Public License 2.0": "MPL-2.0",
    }
    return aliases.get(raw, raw)


def lookup_pypi(pkg: str, version: str | None) -> tuple[str | None, str | None]:
    url = f"https://pypi.org/pypi/{pkg}/{version}/json" if version else f"https://pypi.org/pypi/{pkg}/json"
    data = http_json(url)
    if not data:
        return None, None
    info = data.get("info", {})
    lic = info.get("license") or ""
    if not lic or lic.lower() in ("unknown", ""):
        for c in info.get("classifiers", []):
            m = re.match(r"^License :: OSI Approved :: (.+)$", c)
            if m:
                lic = m.group(1)
                break
    return normalize_spdx(lic), info.get("version")


def lookup_npm(pkg: str, version: str | None) -> tuple[str | None, str | None]:
    url = f"https://registry.npmjs.org/{pkg}"
    data = http_json(url)
    if not data:
        return None, None
    v = version or data.get("dist-tags", {}).get("latest")
    vdata = data.get("versions", {}).get(v, {}) if v else {}
    lic = vdata.get("license") or data.get("license")
    if isinstance(lic, dict):
        lic = lic.get("type")
    return normalize_spdx(lic), v


def lookup_cargo(pkg: str, version: str | None) -> tuple[str | None, str | None]:
    data = http_json(f"https://crates.io/api/v1/crates/{pkg}")
    if not data:
        return None, None
    versions = data.get("versions", [])
    vdata = None
    if version:
        vdata = next((v for v in versions if v.get("num") == version), None)
    vdata = vdata or (versions[0] if versions else None)
    lic = vdata.get("license") if vdata else None
    return normalize_spdx(lic), (vdata or {}).get("num")


LOOKUPS = {"pypi": lookup_pypi, "npm": lookup_npm, "cargo": lookup_cargo}


def classify(spdx: str | None, cfg: dict) -> str:
    if not spdx:
        return "unknown"
    # a dual/OR license ("MIT OR Apache-2.0") is fine if any option is allowed
    parts = [p.strip() for p in re.split(r"\bOR\b|/|,", spdx) if p.strip()]
    allowed = set(cfg_get(cfg, "dependencies.allowed_licenses", []))
    review = set(cfg_get(cfg, "dependencies.review_required_licenses", []))
    disallowed = set(cfg_get(cfg, "dependencies.disallowed_licenses", []))
    if any(p in allowed for p in parts):
        return "allowed"
    if any(p in disallowed for p in parts):
        return "disallowed"
    if any(p in review for p in parts):
        return "review_required"
    return "unknown"


def cmd_check(a) -> None:
    root = find_project_root()
    cfg = load_config(root)
    fn = LOOKUPS.get(a.eco)
    if not fn:
        sys.exit(f"harness: unknown ecosystem {a.eco!r}; choose from {list(LOOKUPS)}")
    spdx, resolved_version = fn(a.package, a.version)
    verdict = classify(spdx, cfg)
    print(json.dumps({
        "package": a.package, "ecosystem": a.eco, "version": resolved_version,
        "license": spdx, "verdict": verdict,
    }, indent=2))
    sys.exit({"allowed": 0, "review_required": 1, "disallowed": 2, "unknown": 3}[verdict])


def cmd_classify(a) -> None:
    root = find_project_root()
    cfg = load_config(root)
    verdict = classify(normalize_spdx(a.spdx), cfg)
    print(json.dumps({"license": a.spdx, "verdict": verdict}, indent=2))
    sys.exit({"allowed": 0, "review_required": 1, "disallowed": 2, "unknown": 3}[verdict])


def cmd_policy(a) -> None:
    root = find_project_root()
    cfg = load_config(root)
    print(json.dumps(cfg_get(cfg, "dependencies", {}), indent=2))


def main() -> None:
    ap = argparse.ArgumentParser(prog="license_check.py", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("check")
    c.add_argument("package")
    c.add_argument("--eco", required=True, choices=list(LOOKUPS))
    c.add_argument("--version")
    c.set_defaults(fn=cmd_check)

    cl = sub.add_parser("classify")
    cl.add_argument("spdx")
    cl.set_defaults(fn=cmd_classify)

    sub.add_parser("policy").set_defaults(fn=cmd_policy)

    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
