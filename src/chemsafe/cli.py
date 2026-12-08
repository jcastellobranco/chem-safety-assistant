"""chemsafe fetch | ask | eval"""
from __future__ import annotations

import argparse
import json
import platform
import sys
from datetime import datetime, timezone
from pathlib import Path

from .assistant import Assistant
from .evals import run, to_markdown
from .llm import ChatClient
from .records import RecordError, RecordStore

DEFAULT_CHEMICALS = [
    "acetone", "ethanol", "methanol", "isopropanol", "toluene", "hexane", "benzene", "diethyl ether",
    "chloroform", "phenol", "formaldehyde", "acetic acid", "sulfuric acid", "hydrochloric acid", "nitric acid",
    "sodium hydroxide", "ammonia", "hydrogen peroxide", "sodium hypochlorite", "potassium permanganate",
    "ammonium nitrate", "sodium", "potassium", "hydrogen sulfide", "chlorine", "propane", "methane",
    "ethylene glycol", "glycerol", "sodium chloride",
]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="chemsafe", description="Chemical safety answers from PubChem GHS data.")
    parser.add_argument("--data", default="data/records", help="Folder of fetched records")
    sub = parser.add_subparsers(dest="command", required=True)
    fetch = sub.add_parser("fetch", help="Download GHS records from PubChem (needs internet)")
    fetch.add_argument("names", nargs="*", help="Substance names (default: a list of 30 common chemicals)")
    ask = sub.add_parser("ask", help="Ask a question")
    ask.add_argument("question")
    ask.add_argument("--model", help="Phrase answers with a model (verified against the source)")
    ask.add_argument("--base-url")
    export = sub.add_parser("export", help="Write all stored records to one JSON file (the web page's data)")
    export.add_argument("--out", default="web/data/records.json")
    ev = sub.add_parser("eval", help="Evaluate on questions generated from the stored records")
    ev.add_argument("--model", help="Also evaluate a model-phrased mode")
    ev.add_argument("--base-url")
    ev.add_argument("--out", default="evals/results")
    args = parser.parse_args(argv)
    store = RecordStore(args.data)

    if args.command == "fetch":
        from .pubchem import PubChemClient

        client, failed = PubChemClient(), []
        for name in args.names or DEFAULT_CHEMICALS:
            try:
                record = client.fetch(name)
                store.save(record)
                print(f"ok   {name}: CID {record.cid}, {len(record.hazard_statements)} hazard statements "
                      f"({record.source_name})", file=sys.stderr)
            except (RecordError, Exception) as exc:  # keep going; report at the end
                failed.append(name)
                print(f"skip {name}: {exc}", file=sys.stderr)
        return 1 if failed and len(failed) == len(args.names or DEFAULT_CHEMICALS) else 0

    records = store.load_all()
    if not records:
        print(f"No records in {args.data}. Run: chemsafe fetch", file=sys.stderr)
        return 2
    if args.command == "export":
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        data = [r.to_json() for r in sorted(records, key=lambda r: r.cid)]
        out.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"Wrote {len(data)} records to {out}", file=sys.stderr)
        return 0
    if args.command == "ask":
        llm = ChatClient.from_env(args.model, args.base_url) if args.model else None
        answer = Assistant(records, llm).ask(args.question)
        print(answer.text)
        print(json.dumps({"status": answer.status, "intent": answer.intent, "used_model": answer.used_model,
                          "verified": answer.verified, "fallback": answer.fallback}), file=sys.stderr)
        return 0

    reports = {"deterministic": run(Assistant(records), records)}
    if args.model:
        llm = ChatClient.from_env(args.model, args.base_url)
        reports[f"model: {llm.model}"] = run(Assistant(records, llm), records)
    when = datetime.now(timezone.utc).isoformat(timespec="seconds")
    meta = (f"{len(records)} substances from PubChem, {reports['deterministic']['tasks']} generated questions, "
            f"run {when} on {platform.platform(terse=True)} {platform.machine()}.")
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps({"meta": meta, "reports": reports}, indent=2) + "\n")
    markdown = to_markdown(reports, meta)
    (out / "results.md").write_text(markdown)
    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
