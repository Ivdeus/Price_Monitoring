import glob
import json
import sys

CONFLICT_PREFIXES = ("<<<<<<<", "=======", ">>>>>>>")
errors = []


def reject_nonstandard_constant(value):
    raise ValueError(f"Non-standard JSON constant: {value}")


for path in sorted(glob.glob("data_dashboard*.json")):
    try:
        with open(path, "r", encoding="utf-8") as f:
            text = f.read()
        for idx, line in enumerate(text.splitlines(), 1):
            if line.startswith(CONFLICT_PREFIXES):
                errors.append(
                    f"{path}:{idx}: Git conflict marker found ({line[:20]!r})"
                )
                break
        json.loads(text, parse_constant=reject_nonstandard_constant)
    except Exception as exc:
        errors.append(f"{path}: invalid JSON ({exc})")

for path in sorted(glob.glob("historico_*.csv")):
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            for idx, line in enumerate(f, 1):
                if line.startswith(CONFLICT_PREFIXES):
                    errors.append(
                        f"{path}:{idx}: Git conflict marker found ({line[:20]!r})"
                    )
                    break
    except Exception as exc:
        errors.append(f"{path}: read error ({exc})")

if errors:
    print("VALIDATION FAILED:")
    for err in errors:
        print(" -", err)
    sys.exit(1)

print(
    "OK: All data_dashboard*.json files are valid JSON and all historico_*.csv files are clean."
)
