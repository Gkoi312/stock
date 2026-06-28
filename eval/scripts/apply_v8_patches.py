#!/usr/bin/env python
"""Apply V8 fixture patches: translate English to Chinese, fix signal classifications."""
import json, os, sys

FIXTURES_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "fixtures")
PATCHES_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "v8_patches.json")

def main():
    with open(PATCHES_FILE, "r", encoding="utf-8") as f:
        patches = json.load(f)

    ok = 0
    for fname, patch in patches.items():
        fpath = os.path.join(FIXTURES_DIR, fname)
        if not os.path.exists(fpath):
            print(f"SKIP {fname}: not found at {fpath}")
            continue

        with open(fpath, "r", encoding="utf-8") as f:
            data = json.load(f)

        for key, val in patch.items():
            if key == "_meta":
                for mk, mv in val.items():
                    data["_meta"][mk] = mv
            else:
                data[key] = val

        with open(fpath, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

        st = data["_meta"].get("auto_scenario_type", "?")
        print(f"OK  {fname}  ->  {st}")
        ok += 1

    print(f"\nPatched {ok} fixture files.")

    # Fix case_006 fixture_file pointer in cases.jsonl
    cases_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tasks", "cases.jsonl")
    with open(cases_file, "r", encoding="utf-8") as f:
        lines = f.readlines()

    fixed = False
    for i, line in enumerate(lines):
        if '"case_006_strong_bullish"' in line and '"case_008_true_bullish.json"' in line:
            lines[i] = line.replace('"case_008_true_bullish.json"', '"case_006_strong_bullish.json"')
            fixed = True
            print(f"\nOK  cases.jsonl L{i+1}: case_006 fixture_file -> case_006_strong_bullish.json")

    if fixed:
        with open(cases_file, "w", encoding="utf-8") as f:
            f.writelines(lines)
    else:
        print("\nNOTE: case_006 in cases.jsonl already correct or line not found")

if __name__ == "__main__":
    main()
