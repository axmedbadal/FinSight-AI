# B4 Final Remediation Report - Dependency, Base-Image, and OS Vulnerability Investigation

**Date:** 2026-12-31
**Branch:** `v1.2.0-deps-ci-hardening` (code commit `975a5e611cd9d5d01c2afe313983cf6559032dc5`; `main` / `origin/main` unchanged at `3858115fd9a3b08a3ab2e5eb44c9a877dd1c157c`)
**Scope:** Final B4 investigation of the 66 unresolved Debian HIGH findings, the Pillow CVE on Python 3.11.18, the 96 blocked Python 3.10 advisories, and the proposed Python support / security-refresh policy.
**B4 status:** **NOT CLOSED - RESIDUAL RISK OPEN. Release remains NOT READY FOR RELEASE.**
**Safety constraints:** No vulnerabilities were suppressed, no security gates were weakened, no maintainer risk acceptance is claimed, no force-push was used, and PR #21 remains draft and unmerged. No trading strategy, signal, sizing, risk calculation, or production model logic was modified.

---

## 1. Executive summary and root cause

The previous B4 pass improved the image substantially but left three residual
release risks:

1. **66 Debian 13.8 (trixie) HIGH findings, 0 CRITICAL**, all reported as unfixed
   by Trivy (`affected` or `fix_deferred`, with no fixed version listed).
2. **1 Python advisory on Python 3.11.18:** `pillow 13.0.0` CVE-2026-137940
   (GHSA-rr9w-vmjp-9cg9), with no fixed release published.
3. **96 blocked advisories on Python 3.10** (0 actionable): 94 patched releases
   require Python >= 3.11 and 2 have no fixed release. The Python support /
   security-refresh policy in `SECURITY.md` is still **proposed, not approved**.

This final investigation established the root cause of the 66 Debian findings:
the image is already built from the current digest-pinned
`python:3.11.18-slim-trixie` base, already runs `apt-get update` and
`apt-get upgrade -y` in both stages, and every affected binary package is
already at the newest version published in Debian `trixie` / `trixie-security`.
Debian's tracker marks these CVEs as not fixed in trixie (`no-dsa` or
`postponed`), with fixes only in newer suites (forky/sid) for some CVEs and not
even fixed in Debian unstable for the krb5 advisories. Therefore **no safe apt
update or base-digest refresh on trixie eliminates any of the 66 findings**.
The only honest closure paths are: wait for fixed Debian trixie packages and
rebuild/scan, or obtain an explicit, documented maintainer risk decision for the
remaining findings; an unvalidated switch to a different Debian suite is not a
safe update.

The Pillow CVE has no released fix yet (`13.1.0` not published). Pillow cannot
simply be removed because it is both directly used by
`scripts/make_social_preview.py` and required transitively by `matplotlib`
(used by `backtester.py`). The Python 3.10 advisory set cannot be closed while
supporting 3.10; the recommended policy is to make Python 3.11.18 the production
interpreter and treat 3.10 as compatibility-only or drop it, with an explicit
maintainer decision.

---

## 2. Evidence sources and method

- **Authoritative CI Trivy artifact on commit `09dd56afbd3e4fad86741fe41d5f9a1d5b4eb7a3`**
  (GitHub Actions run `52970322759`, artifact `trivy-image-audit`, ID
  `18332159055`):
  `C:\Users\Admin\AppData\Local\Temp\opencode\ci_09dd\trivy\trivy-image-full.txt`.
  Summary: `finsight-ai:v1.2.0-local (debian 13.8)`, Debian total **66**
  (`HIGH: 66, CRITICAL: 0`); all Python and node package targets 0.
  Reconfirmed on the final B5/B6 code/data commit `975a5e611cd9d5d01c2afe313983cf6559032dc5`
  (run `53027675720`, artifact `trivy-image-audit`, ID `18356961584`, saved at
  `C:\Users\Admin\AppData\Local\Temp\opencode\ci_975\trivy-image-audit\trivy-image-full.txt`):
  same Debian 13.8 **66 HIGH / 0 CRITICAL**, Python/node package targets 0.
- **Authoritative CI pip-audit artifacts on the same commit:**
  - Python 3.10: `pip-audit-report-3.10`, ID `18332361222` -
    `C:\Users\Admin\AppData\Local\Temp\opencode\ci_09dd\pip310\pip-audit-3.10.json`
    (294 dependencies, 96 blocked advisories, 0 actionable).
  - Python 3.11.18: `pip-audit-report-3.11.18`, ID `18332176241` -
    `C:\Users\Admin\AppData\Local\Temp\opencode\ci_09dd\pip311\pip-audit-3.11.18.json`
    (291 dependencies, 1 blocked advisory, 0 actionable).
- **Debian Security Tracker CVE pages** fetched and archived in
  `C:\Users\Admin\AppData\Local\Temp\opencode\b4_research\CVE-*.html` (all 20
  unique CVEs) - used for trixie/trixie-security/forky/sid status and fixed
  versions.
- **Live Debian package indices** for `trixie/main` and `trixie-security/main`,
  decompressed and saved as `packages_trixie.json` and
  `packages_trixie-security.json` in the same folder; plus checks of
  `trixie-backports` and `trixie-proposed-updates` (only glibc/krb5 at the
  already-installed versions; backports contains none of the affected packages).
- **Docker Hub registry API** for `library/python` tags:
  - `3.11.18-slim-trixie` digest
    `sha256:460ebf263e489b10d56154d7e3f4380623a3dbbb28c1c71d49a0a9766864801d`
    is current (tag updated 2026-12-23), matching the `Dockerfile` pin;
  - `3.11-slim-trixie` resolves to the same current digest;
  - `3.11.19` tags return 404 (no newer Python 3.11 patch image);
  - `3.11.18-slim-bookworm` exists (digest
    `sha256:239247b4474bd06f64928957080b8b3f0e6b889288c1d1c9cbe77ad489628254`)
    but is the older Debian 12 base and was **not validated**; the previously
    scanned bookworm image had 90 findings (88 HIGH, 2 CRITICAL), so it is not a
    remediation without a new build and scan.
- **OSV, PyPI, GitHub releases, and Debian tracker** for Pillow
  CVE-2026-137940 / GHSA-rr9w-vmjp-9cg9.
- Local environment limitation: Python 3.10.7 only; no local Docker/Podman/
  Trivy. The remote CI artifacts above are therefore the authoritative
  image/audit evidence; no local Trivy result is claimed.

---

## 3. The 66 Debian HIGH findings

### 3.1 Composition

The Trivy table has 66 HIGH rows (0 CRITICAL) spanning **25 binary packages**
and **20 unique CVEs**. Two rows share a CVE cell in the table (`libc6` shares
CVE-2026-146838 with `libc-bin`; `ncurses-bin` shares CVE-2025-69720 with the
other ncurses packages); the complete 66-row breakdown is:

| Source family | Binary packages (count) | CVEs (count) | Installed version | Newest trixie / trixie-security | Fixed outside trixie? |
|:--|:--|:--|:--|:--|:--|
| util-linux | `bsdutils`, `libblkid1`, `liblastlog2-2`, `libmount1`, `libsmartcols1`, `libuuid1`, `login`, `mount`, `util-linux` (9) | CVE-2026-76642, CVE-2026-78408, CVE-2026-78409, CVE-2026-78410 (4) | 2.41.5-0+deb13u1 | 2.41.5-0+deb13u1 | forky/sid 2.42.4-1 only |
| dpkg | `dpkg` (1) | CVE-2026-91094 (1) | 1.22.22 | 1.22.22 | forky/sid 1.23.12 only |
| acl | `libacl1` (1) | CVE-2026-54369 (1) | 2.3.2-2+b1 | 2.3.2-2+b1 | forky/sid 2.4.0-2 only |
| glibc | `libc-bin`, `libc6` (2) | CVE-2026-146838 (1) | 2.41-12+deb13u6 | 2.41-12+deb13u6 | forky 2.44-6 / sid 2.44-7 only |
| krb5 | `libgssapi-krb5-2`, `libk5crypto3`, `libkrb5-3`, `libkrb5support0` (4) | CVE-2026-137717, CVE-2026-144713, CVE-2026-144715 (3) | 1.21.3-5+deb13u2 | 1.21.3-5+deb13u2 | **unfixed in Debian unstable too** (forky/sid 1.22.3-1 vulnerable; upstream fix 1.22.4) |
| ncurses | `libncursesw6`, `libtinfo6`, `ncurses-base`, `ncurses-bin` (4) | CVE-2025-69720 (1) | 6.5+20250216-2 | 6.5+20250216-2 | forky/sid 6.6+20260608-2 only |
| sqlite3 | `libsqlite3-0` (1) | CVE-2026-119373, CVE-2026-119374, CVE-2026-119379, CVE-2026-119586, CVE-2026-154739, CVE-2026-154740, CVE-2026-159452 (7) | 3.46.1-7+deb13u2 | 3.46.1-7+deb13u2 | forky/sid 3.55.0-1 for 5 of 7; CVE-2026-154739/154740 unfixed even in forky/sid |
| systemd | `libsystemd0`, `libudev1` (2) | CVE-2026-16742 (1) | 257.13-1~deb13u1 | 257.13-1~deb13u1 | forky 262.2-1 / sid 263-1 only |
| perl | `perl-base` (1) | CVE-2026-9538 (1) | 5.40.1-6+deb13u1 | 5.40.1-6+deb13u1 | forky 5.44.0-3 / sid 5.44.0-4 only |
| **Total** | **25 packages** | **20 CVEs** | | | |

`perl-base` CVE-2026-9538 is marked `fix_deferred` in Trivy; the remaining rows
are `affected` (with shared-CVE rows inheriting display cells). Every CVE is
marked vulnerable/no-dsa/postponed/unfixed for trixie in the Debian tracker
snapshot; none has a fixed trixie package.

### 3.2 Why no safe update exists on trixie

- `Dockerfile` already runs `apt-get update` followed by
  `apt-get upgrade -y --no-install-recommends` in both builder and production
  stages. The image still reports these 66 findings because the configured
  Debian 13 repositories do not contain fixed versions.
- Installed versions equal the newest versions in live `trixie/main` and
  `trixie-security/main` for all affected source families (for example,
  glibc `2.41-12+deb13u6` is the trixie-security version; krb5
  `1.21.3-5+deb13u2` is the trixie-security version).
- `trixie-proposed-updates` contains only glibc and krb5 at already-installed
  versions; `trixie-backports` contains none of the affected packages.
- The fixes are only in Debian forky/sid (not a supported production base
  here), and 5 of the 20 CVEs (3 krb5 across 4 packages = 12 rows, plus 2
  sqlite = 2 rows; 14 of the 66 rows) have no fixed package version even there.
- The pinned base digest is the current `python:3.11.18-slim-trixie` digest and
  there is no newer Python 3.11 patch tag. Rebuilding the same digest or
  running apt upgrade again would not change the finding set.

**Conclusion:** the 66 findings are a Debian trixie release-timing / base-image
risk, not an application dependency pin or stale apt cache issue. They cannot
be eliminated by a safe package or digest refresh at this time.

---

## 4. Pillow CVE-2026-137940 (Python 3.11.18)

- **Finding:** Python 3.11.18 pip-audit reports only
  `pillow 13.0.0` - **CVE-2026-137940** / **GHSA-rr9w-vmjp-9cg9**, no fixed
  version available.
- **Upstream status (checked 2026-12-31):** OSV lists affected range ending at
  `last_affected: 13.0.0`; advisory published 2026-12-22; fixed version would
  be 13.1.0. PyPI latest is `13.0.0` (released 2026-10-16) and GitHub latest
  release is `13.0.0`; **Pillow 13.1.0 has not been released**. Debian tracker
  likewise lists the issue as affecting Pillow before 13.1.0.
- **Usage / removal analysis:** direct import is in
  `scripts/make_social_preview.py`; `matplotlib` (used by `backtester.py`) also
  depends on Pillow. Removing the direct `pillow` requirement from
  `requirements.txt` would not remove the installed Pillow package and could
  break the preview script or leave functionality untested. No safe change can
  install an unreleased fixed version.
- **Current state:** `requirements.txt` pins `pillow>=13.0.0,<14.0.0` for
  Python >= 3.11; `requirements.txt` cannot fix an unreleased upstream version.
  The advisory remains visible in CI pip-audit; it is not suppressed.

---

## 5. Python 3.10 blocked advisories and support policy

### 5.1 Advisory inventory (CI Python 3.10 artifact)

| Package | Blocked advisories | Required fixed release | Why blocked on Python 3.10 |
|:--|--:|:--|:--|
| `filelock` | 44 | `>=4.2.1` / `>=4.3.0` | patched releases require Python >=3.11 |
| `pillow` | 43 | `>=13.0.0` for earlier advisories; CVE-2026-137940 has no fix | Python 3.10 cannot install patched Pillow for earlier issues; current CVE has no release |
| `tornado` | 4 | `>=6.6` / `>=6.6.1` | patched releases require Python >=3.11 |
| `soupsieve` | 3 | `>=3.0.2` / `>=4.0.0` | patched releases require Python >=3.11 |
| `transformers` | 1 | `>=5.25.0` | patched release requires Python >=3.11 |
| `bleach` | 1 | no fixed release published | GHSA-g75f-g53v-794x no-fix |
| **Total** | **96** | **0 actionable** | 94 require Python >=3.11; 2 no-fix |

On Python 3.11.18 the same dependency audit has 291 resolved dependencies and
only the 1 blocked Pillow advisory; there are **0 actionable** advisories on
both interpreters. The CI dependency gate fails on actionable (installable)
HIGH/CRITICAL findings and reports blocked advisories rather than suppressing
them.

### 5.2 Python support / security-refresh policy (proposed, not approved)

`SECURITY.md` contains a **proposed** policy recorded 2026-12-31, plus a dated
residual-advisory snapshot for transparency (66 HIGH Debian findings / 25
packages / 20 CVEs; Pillow no-fix advisory on 3.11.18; 96 blocked advisories on
3.10) that explicitly states it does not accept risk. The proposed policy:

- recommended production interpreter **Python 3.11.18** (matches the pinned
  `Dockerfile` base and CI matrix);
- Python 3.10 retained only as a compatibility/development/CI floor and **must
  not be deployed to production** while its blocked advisories remain;
- review the pinned base digest at least monthly and within 7 days of a
  HIGH/CRITICAL advisory affecting the image; deliberately refresh the digest,
  run CI Docker/Trivy/health/outage checks, and record the new digest/results;
- run pip-audit each CI run and block actionable HIGH/CRITICAL findings; track
  no-fix/newer-Python advisories in reports and never suppress them without an
  explicit recorded maintainer decision;
- keep unfixed OS findings visible for maintainer risk review; automation does
  not accept risk.

**This policy is still proposed for maintainer approval.** It does not
constitute maintainer risk acceptance for any finding.

---

## 6. Remediation already delivered and what this pass changed

Prior B4 work (commits before this pass) delivered:

- removed unused `lightgbm` from `requirements.txt` after repository search
  confirmed no tracked import/runtime usage;
- refreshed the base image from Python 3.11.15/bookworm to digest-pinned
  `python:3.11.18-slim-trixie` (`sha256:460ebf...`), reducing Debian findings
  from 90 (88 HIGH, 2 CRITICAL) to 66 HIGH / 0 CRITICAL and eliminating all
  Python package image findings;
- updated CI matrix/reference jobs to Python 3.11.18; continued auditing 3.10
  and 3.11.18 separately;
- removed runtime pip and system packaging tools after builder `pip check` to
  eliminate packaging-tool findings, keeping patched setuptools/wheel in the
  runtime venv as verified by CI;
- added Python-version dependency floors/markers and the proposed security
  policy in `SECURITY.md`.

This final B4 pass performed the Debian/Pillow/3.10 investigation above and
confirmed that no further safe B4 code/dependency update exists right now. No
vulnerability was suppressed, no audit gate was weakened, and no production
functionality or trading logic was changed.

---

## 7. Residual risk

1. **66 unfixed Debian trixie HIGH findings** in the runtime base (25 binary
   packages, 20 CVEs; 0 CRITICAL). Exploitability in this container varies by
   CVE (many require privileged local operations, specific utilities, or
   libraries not exposed as network services), but this report does not claim
   an exploitability analysis or risk acceptance; maintainers must assess and
   document a decision. The runtime is non-root (uid 10001), minimal packages,
   no compiler, no runtime pip, and no network-exposed privileged utilities
   were added.
2. **Pillow CVE-2026-137940** has no fixed release; mitigation is not possible
   via dependency pinning until 13.1.0 or later is published.
3. **Python 3.10** has 96 blocked advisories and cannot be made clean while
   3.10 support remains; proposed policy is unapproved.
4. **Verification gap:** local Docker/Trivy is unavailable; image scans were
   verified only in remote CI. Future Debian point releases could change the
   finding set and require a rebuild/scan.
5. **Policy ownership/gates:** maintainers have not formally approved the
   proposed policy, refresh cadence ownership, or residual risk decisions.

---

## 8. Exact closure actions

B4 can close only when maintainers record explicit decisions and evidence:

1. **Debian OS findings (66):**
   - **Preferred remediation:** track each of the 20 CVEs and rebuild the image
     (refresh the digest deliberately) as soon as fixed `trixie` /
     `trixie-security` packages are published; run CI `docker` with full Trivy
     audit and the fixable gate, verify the finding count drops, and record the
     new digest and artifact IDs. Do not switch suites/base OS without a full
     CI build, pip-audit, Trivy, health, and non-root verification.
   - **If release is requested before fixes exist:** obtain a written,
     time-bound maintainer risk decision for the exact 66 findings (or a
     documented subset after a CVE-specific threat analysis / compensating
     controls review), with named owner and review date. The decision must be
     recorded in the release documentation; it cannot be implied by passing CI
     or by this report. Do not suppress Trivy findings or set
     `ignore-unfixed` in the full audit.
2. **Pillow CVE-2026-137940:**
   - Monitor Pillow releases; when 13.1.0+ is published, raise the
     `requirements.txt` floor, rebuild the Python 3.11.18 image, rerun
     pip-audit and Trivy, and verify tests/CI. Until then, record a documented
     time-bound maintainer risk decision if releasing with the visible no-fix
     advisory; never suppress the finding.
3. **Python 3.10 policy / 96 blocked advisories:**
   - Maintainers approve or revise the `SECURITY.md` policy. Recommended:
     make Python 3.11.18 (or a later supported 3.11+ patch with a validated
     pinned image) the sole production interpreter; mark Python 3.10 as
     compatibility-only or remove it from supported production versions/CI
     matrix; update `SECURITY.md`, README/deployment docs, and CI accordingly.
   - If Python 3.10 must remain supported, record an explicit maintainer risk
     acceptance for the exact 96 blocked advisories (refreshed whenever the
     audit changes) and keep the advisory list visible. Do not deploy Python
     3.10 to production.
4. **Policy approval and ownership:** approve the proposed security-refresh
   policy, assign an owner for monthly / 7-day advisory review, and retain CI
   artifacts (`pip-audit-report-*`, `trivy-image-audit`, `detect-secrets`)
   with each release record.
5. **Verification:** keep CI dependency and image gates enabled; rerun
   authoritative CI on the final branch commit before any release decision.

---

## 9. Status table and verdict

| Item | Status | Evidence | Remaining risk / closure |
|:--|:--|:--|:--|
| LightGBM removal, packaging-tool cleanup, digest-pinned trixie base, CI 3.11.18 | **DELIVERED / VERIFIED** | `09dd56a` + CI run `52970322759` 12/12 success; Python package Trivy findings 0 | None for these items; container verification remote CI only |
| 66 Debian trixie HIGH findings | **OPEN - NOT REMEDIABLE ON CURRENT BASE** | Full 66-row Trivy artifact; 25 packages / 20 CVEs; live trixie/trixie-security indices show installed = newest; fixes only outside trixie or nonexistent | Maintainer risk decision or wait/rebuild on Debian fixes + rescan |
| Pillow 13.0.0 CVE-2026-137940 | **OPEN - NO FIXED RELEASE** | Python 3.11.18 pip-audit artifact; OSV/PyPI/GitHub/tracker checks; Pillow required directly and via matplotlib | Wait for 13.1.0+, rebuild/rescan, or documented risk decision |
| Python 3.10 96 blocked advisories | **OPEN - POLICY DECISION REQUIRED** | Python 3.10 pip-audit artifact; 0 actionable, 94 need >=3.11, 2 no-fix | Approve policy / drop or compatibility-only 3.10, or documented risk acceptance |
| Python support/refresh policy | **PROPOSED, NOT APPROVED** | `SECURITY.md` proposed text; no maintainer acceptance claimed | Approve/revise, assign ownership and refresh cadence |
| Release readiness | **NOT READY FOR RELEASE** | B4 residual risk open; CI passing does not equal risk acceptance | Complete closure actions above |

**B4 final verdict:** **NOT CLOSED - RESIDUAL RISK OPEN.** The release remains
**NOT READY FOR RELEASE** until maintainers make the explicit decisions and
remediation/rescan actions listed in section 8. This report does not claim
maintainer risk acceptance and does not weaken any security gate.
