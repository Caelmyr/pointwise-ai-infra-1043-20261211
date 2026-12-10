import argparse
import json
from pathlib import Path
from random import Random
from statistics import quantiles
import sys
from tempfile import TemporaryDirectory
from time import perf_counter
import tracemalloc

from .desk.service import Desk
from .files import read
from .server import route, serve


FIXTURE = Path(__file__).resolve().parents[2] / "data" / "recovery.json"


def commands() -> argparse.ArgumentParser:
    cli = argparse.ArgumentParser(description="Inspect and replay a frozen trainer update")
    cli.add_argument("--root", type=Path, default=Path(".gramlift"))
    sub = cli.add_subparsers(dest="action", required=True)
    load = sub.add_parser("load")
    load.add_argument("file", type=Path, default=FIXTURE, nargs="?")
    for name in ("preview", "coverage", "witnesses", "plan", "factors", "group", "ingest"):
        parser = sub.add_parser(name)
        parser.add_argument("replay")
        if name in ("plan", "factors"):
            parser.add_argument("groups", nargs="+")
        if name == "plan":
            parser.add_argument("--delivery", required=True)
            parser.add_argument("--divisor", type=int, required=True)
        if name == "group":
            parser.add_argument("group")
        if name == "witnesses":
            parser.add_argument("--group")
        if name == "ingest":
            parser.add_argument("file", type=Path)
    for name in ("stage", "apply"):
        sub.add_parser(name).add_argument("file", type=Path)
    recover = sub.add_parser("recover", help="run the default diagnostic-driven recovery")
    recover.add_argument("replay")
    recover.add_argument("--delivery", required=True)
    for name in ("state", "status", "demo"):
        sub.add_parser(name)
    audit = sub.add_parser("audit")
    audit.add_argument("replay", nargs="?")
    sub.add_parser("delivery").add_argument("delivery")
    sub.add_parser("diff").add_argument("--group")
    bench = sub.add_parser("bench")
    bench.add_argument("--runs", type=int, default=200)
    replay = sub.add_parser("fault-replay")
    replay.add_argument("--trials", type=int, default=24)
    replay.add_argument("--seed", type=int, default=1539)
    http = sub.add_parser("serve")
    http.add_argument("--host", default="127.0.0.1")
    http.add_argument("--port", type=int, default=21540)
    call = sub.add_parser("call")
    call.add_argument("method", choices=("GET", "POST"))
    call.add_argument("path")
    call.add_argument("file", type=Path, nargs="?")
    return cli


def demo() -> dict:
    with TemporaryDirectory() as directory:
        desk = Desk(Path(directory))
        loaded = desk.load(FIXTURE)
        report = desk.preview("replay-13")
        plan = desk.plan("replay-13", ["core"], 1, "demo-13")
        applied = desk.apply(plan)
        reopened = Desk(Path(directory))
        return {"loaded": loaded, "preview": report, "write": applied,
                "after_reopen": reopened.state(), "history": reopened.audit()}


def benchmark(runs: int) -> dict:
    if not 2 <= runs <= 10000:
        raise ValueError("runs must be between 2 and 10000")
    times = []
    with TemporaryDirectory() as directory:
        desk = Desk(Path(directory))
        desk.load(FIXTURE)
        tracemalloc.start()
        try:
            for _ in range(runs):
                start = perf_counter()
                desk.preview("replay-13")
                times.append(perf_counter() - start)
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
    return {"runs": runs, "p95_ms": quantiles(times, n=20, method="inclusive")[18] * 1000,
            "throughput_per_second": runs / sum(times), "peak_bytes": peak}


def fault_replay(trials: int, seed: int) -> dict:
    if not 1 <= trials <= 1000:
        raise ValueError("trials must be between 1 and 1000")
    rng = Random(seed)
    rows = read(FIXTURE)["witnesses"]
    with TemporaryDirectory() as directory:
        root = Path(directory)
        initial = Desk(root)
        initial.load(FIXTURE)
        expected = initial.preview("replay-13")
        for _ in range(trials):
            originals = [row[:] for row in rows]
            rng.shuffle(originals)
            for row in originals:
                if rng.choice((True, False)):
                    row[4], row[5] = row[5], row[4]
            result = Desk(root).ingest("replay-13", originals)
            if result["added"] or Desk(root).preview("replay-13") != expected:
                raise RuntimeError("witness replay changed the diagnostic")
    return {"ok": True, "trials": trials, "seed": seed}


def execute(args: argparse.Namespace) -> dict | None:
    desk = Desk(args.root)
    match args.action:
        case "load":
            return desk.load(args.file)
        case "stage":
            return desk.stage(read(args.file))
        case "ingest":
            return desk.ingest(args.replay, read(args.file))
        case "apply":
            return desk.apply(read(args.file))
        case "recover":
            return desk.recover(args.replay, args.delivery)
        case "preview":
            return desk.preview(args.replay)
        case "coverage":
            return desk.coverage(args.replay)
        case "witnesses":
            return desk.witnesses(args.replay, args.group)
        case "group":
            return desk.inspect(args.replay, args.group)
        case "plan":
            return desk.plan(args.replay, args.groups, args.divisor, args.delivery)
        case "factors":
            return desk.possible_divisors(args.replay, args.groups)
        case "state":
            return desk.state()
        case "status":
            return desk.status()
        case "audit":
            return desk.audit(args.replay)
        case "delivery":
            return desk.delivery(args.delivery)
        case "diff":
            return desk.diff(args.group)
        case "demo":
            return demo()
        case "bench":
            return benchmark(args.runs)
        case "fault-replay":
            return fault_replay(args.trials, args.seed)
        case "serve":
            serve(args.root, args.host, args.port)
            return None
    raise RuntimeError(f"unknown action: {args.action}")


def main() -> int:
    args = commands().parse_args()
    try:
        if args.action == "call":
            status, result = route(args.root, args.method, args.path, read(args.file) if args.file else {})
            print(json.dumps(result, sort_keys=True))
            return 0 if status < 400 else 2
        result = execute(args)
        if result is not None:
            print(json.dumps(result, sort_keys=True))
        return 0
    except (ValueError, OSError, LookupError) as exc:
        print(str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
