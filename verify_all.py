"""Run the offline Freeze Budget evidence checks from a clean standard-library Python."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parent
CHECKS = (
    ("verify_lead.py", "Every forecast input one bin earlier on 152 sessions"),
    ("verify_cross.py", "Six comparison forecasts under each information cutoff"),
    ("scripts/lead_bridge.py", "Within-day forecast dispersion and benchmark changes"),
    ("scripts/lead_envelope.py", "Gaps beyond the reach of any common benchmark"),
    ("verify_warmup.py", "Paired calibration, resets and fully observed warm-up"),
    ("scripts/joint_certificate.py", "Exact bounds on one date"),
    ("verify_dependence.py", "Grouped outage distributions"),
    ("verify_breach.py", "Loss and breach bounds on every forward ticket"),
    ("verify_fractional.py", "Weighted lotteries on eight tapes"),
    ("verify_sharp_four.py", "Exact arbitrary-weight minimum on October 4"),
    ("verify_reweight.py", "Legal reweighted schedules and remaining gaps on seven tapes"),
    ("verify_resolution.py", "Finite equal-weight optima across 32 table widths"),
    ("verify_frontier.py", "Breach caps and the smallest attainable overrun"),
    ("verify_calendar.py", "Calendar bootstrap from UTC daily differences"),
    ("verify_midpoint.py", "Midpoint labels at exact decimal ties"),
    ("verify_features.py", "Binary32 feature changes on each training and scoring support"),
    ("verify_sensitivity.py", "Policy decisions under both numeric interventions"),
    ("verify_roundoff.py", "Two split crossings and both account histories on October 14"),
    ("verify_common.py", "One outage lottery for both price representations"),
    ("verify_ticket.py", "Every nine-stall schedule and the ETH comparison"),
    ("scripts/frontier_ticket.py", "Optimal mixed lottery on November 8"),
    ("scripts/permutation_gap.py", "Nine permutations and ticket round trips"),
    ("scripts/ticket_motion.py", "Interpolation levels and actual probability displacement"),
    ("verify_ceiling.py", "Best possible savings over all safe interpolation choices"),
    ("verify_late.py", "Schedule limits with delayed or missing settlement"),
    ("verify_placement.py", "Common placement weights"),
    ("verify_opening.py", "Opening sensitivity"),
    ("verify_tilt.py", "Loss budgets under capped probabilities"),
    ("scripts/check_one_percent.py", "Exact 1.01 construction"),
    ("verify_reserve.py", "Delayed outcome ledger"),
    ("verify_venues.py", "Venue comparisons and service clocks"),
    ("verify.py", "Original Deribit study"),
    ("review/challenge.py", "Constructed failure"),
)


# Guard against accidentally omitting a complete design record from a release.
# This local inventory is neither a signature nor an independent timestamp.
DESIGNS = {
    "RESOLUTION.sha256": "200dbd24b2fb39ee14a46787bddb7ed7fcd9c5591d8b79d4a8aa75d65f6d048c",
    "LEAD.sha256": "2e0f053561f2efabeb93ea41a7fc967bdf5f6698662a4dd09c3dfaf5f94a3c26",
    "REWEIGHT.sha256": "849b145429c64c72f030792128287eae8467bb6cf29b6b6f1b25410e211ef8fc",
    "COMMON.sha256": "c67ec4468e564c8dce07b35d969e770d65d9bf25d159e0cf5e4af4ef10a726f6",
    "LATE.sha256": "c413989e53b5c6ab3fe002995c91f2baf3cd6d18d09d027adc3b5412fd007a87",
    "CEILING.sha256": "8af58b347f64d8c7398a8a97b0259feb643647ce525d0f19d53f9949c7e37190",
    "TICKET.sha256": "ee120f95a876428ec57d2e469099af819f2556c2dedac082e5fbdbba139c8a53",
    "AMENDMENT.sha256": "930b499985c0709d0a46a4eb37bd5e4e63f52628290e4fcb3bac70f032adc9ac",
    "BREACH.sha256": "d17e1461fcc731df4bfd854c0dc5eeb15c8ba6a3e9774b55aa236ff51a539260",
    "DEADLINES.sha256": "ebff04bc6c7b989212b69281625f2d22284da438d3c207fa5119bee20af585a1",
    "DEPENDENCE.sha256": "b4e462aca096a062c03cf9c0c9db30ae72d7c753ed0fef4900d4699cf5bfe435",
    "DIAGNOSTIC.sha256": "6415ca0e1a1c20b3903461ca2a8f989fa27d4233f20c8d0fc3e6c51219a0fbb9",
    "FRACTIONAL.sha256": "9f95e0a043401d1e98a31279f946526571d7f63e0179545e01587b7a8d292c08",
    "FRONTIER.sha256": "b79a22c5aa1239e04681fa8e9c6996a422b923a076ca66c412ae91a51251762b",
    "MIDPOINT.sha256": "69da58510acdcec350bdf1b58c529cad144077e9cdfb2d666bf18e096f03641b",
    "LOWER.sha256": "5c656939a1c5223e49823a89261b122892a96d8d71e63a940531d70821d1d12b",
    "PROTOCOL.sha256": "5498ccbb99da7d2f54519892fb09353bc9ff504fe13a02881436886bf16c0255",
    "REPLICATION.sha256": "73c4325a2bba1d568d6cff41b27e9bd014751c9aa2b0a2cf0a7561530df3c07f",
    "RESERVE.sha256": "69c17147b6554941bf08003cad22f6961d93410fc59e0b02bddb30c08488bb6e",
    "TILT.sha256": "9d926a2f7f0f2295dea56ff411ce6c9a63c9fbd7b4ac1ee6cb83a94457ba499b",
    "VENUES.sha256": "ad2cacf3d014b92f060e8bcb987d81904d3ea951d56984fbaf1391daf8c4c1c9",
}


def locks():
    count = 0
    found = {p.name: p for p in (ROOT / "docs").glob("*.sha256")}
    if found.keys() != DESIGNS.keys():
        raise ValueError(
            f"design record inventory changed: {sorted(found.keys() ^ DESIGNS.keys())}"
        )
    for name, digest in DESIGNS.items():
        lock = found[name]
        if sha256(lock.read_bytes()).hexdigest() != digest:
            raise ValueError(f"changed design record {name}")
        lines = lock.read_text(encoding="utf-8").splitlines()
        if not lines:
            raise ValueError(f"empty design record {lock.name}")
        for line in lines:
            digest, target = line.split(maxsplit=1)
            p = (ROOT / target).resolve()
            if not p.is_relative_to(ROOT) or sha256(p.read_bytes()).hexdigest() != digest:
                raise ValueError(f"changed design input {target}")
            count += 1
    if not count:
        raise ValueError("missing design records")
    return count


EXACT_FIRST = (
    "verify_late.py",
    "verify_lead.py",
    "verify_ticket.py",
    "verify_ceiling.py",
)


def run_one(filename, exact):
    cmd = [sys.executable, "-B", "-S", "-X", "utf8", filename]
    if exact and filename in EXACT_FIRST:
        cmd.append("--exact")
    start = perf_counter()
    result = subprocess.run(
        cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8"
    )
    return result, perf_counter() - start


def checked_results(jobs, exact):
    """Schedule expensive replays early. Print receipts in a stable order."""
    names = [filename for filename, _ in CHECKS]
    if len(names) != len(set(names)) or not names:
        raise ValueError("expected distinct checks")
    if jobs < 1:
        raise ValueError("jobs must be positive")
    if jobs == 1:
        for filename, label in CHECKS:
            yield filename, label, run_one(filename, exact)
        return
    priority = [name for name in EXACT_FIRST if exact and name in names]
    priority.extend(name for name in names if name not in priority)
    pool = ThreadPoolExecutor(max_workers=min(jobs, len(names)))
    try:
        tasks = {name: pool.submit(run_one, name, exact) for name in priority}
        for filename, label in CHECKS:
            yield filename, label, tasks[filename].result()
    finally:
        pool.shutdown(wait=True, cancel_futures=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--verbose", action="store_true", help="show each study's individual receipt")
    p.add_argument(
        "--exact",
        action="store_true",
        help="check all primary, hindsight, delayed and lead schedule levels",
    )
    p.add_argument(
        "--jobs",
        type=int,
        default=1,
        help="maximum simultaneous offline checks (default 1). Each runs in its own process.",
    )
    args = p.parse_args()
    if args.jobs < 1:
        p.error("--jobs must be positive")
    print(f"Matched {locks()} entries in the local design records.", flush=True)
    failures = []
    for filename, label, (result, elapsed) in checked_results(args.jobs, args.exact):
        if result.returncode:
            failures.append(filename)
        flag = "FAIL" if result.returncode else "ok"
        print(f"{flag:4}  {elapsed:6.2f}s  {label}  ({filename})", flush=True)
        if result.returncode or args.verbose:
            print(result.stdout.rstrip(), flush=True)
    if failures:
        raise SystemExit("Checks failed in " + ", ".join(failures))
    print(f"All {len(CHECKS)} offline checks passed.")
    print(
        "A matched rejection is valid evidence. See docs/CHECKS.md for source and bootstrap replay."
    )


if __name__ == "__main__":
    main()
