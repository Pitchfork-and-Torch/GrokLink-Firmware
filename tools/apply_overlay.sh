#!/usr/bin/env bash
# Copy the GrokLink overlay into a Flipper / Momentum tree and register it.
# Does not replace applications_user (that directory belongs to the firmware tree).
# Does not copy the legacy CLI app: it defines the same startup symbol as
# services/grok_agent and does not register the command.
set -euo pipefail
FIRMWARE_ROOT="${1:-}"
if [[ -z "$FIRMWARE_ROOT" ]]; then
  echo "Usage: $0 /path/to/flipperzero-firmware"
  exit 1
fi
if [[ ! -d "$FIRMWARE_ROOT/lib" ]]; then
  echo "Does not look like a firmware root (missing lib/): $FIRMWARE_ROOT" >&2
  exit 1
fi
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SRC="$ROOT/firmware"

copy_tree() {
  local rel="$1"
  local from="$SRC/$rel"
  local to="$FIRMWARE_ROOT/$rel"
  if [[ ! -d "$from" ]]; then
    echo "Missing overlay path: $from" >&2
    return 0
  fi
  mkdir -p "$(dirname "$to")"
  echo "Copy $rel"
  rm -rf "$to"
  cp -a "$from" "$to"
}

copy_tree "lib/groklink"
copy_tree "applications/services/grok_agent"

if command -v python3 >/dev/null 2>&1; then
  py_bin=(python3)
elif command -v py >/dev/null 2>&1; then
  py_bin=(py -3)
else
  echo "python3 is required to patch firmware build files" >&2
  exit 1
fi

"${py_bin[@]}" - "$FIRMWARE_ROOT" <<'PY'
import pathlib, re, sys

root = pathlib.Path(sys.argv[1])

def read_text(path: pathlib.Path) -> str:
    return path.read_text(encoding="utf-8")

def write_text(path: pathlib.Path, text: str) -> None:
    path.write_bytes(text.encode("utf-8"))

def newline_of(text: str) -> str:
    return "\r\n" if "\r\n" in text else "\n"

def insert_groklink(path: pathlib.Path) -> None:
    if not path.is_file():
        return
    text = read_text(path)
    if '"groklink"' in text:
        print(f"{path.name} already lists groklink")
        return
    nl = newline_of(text)
    inserted = False
    for needle in ('"momentum",', '"toolbox",'):
        if needle in text:
            text = text.replace(needle, needle + nl + '        "groklink",', 1)
            inserted = True
            break
    if not inserted:
        print(f"warning: no momentum/toolbox anchor in {path}")
        return
    write_text(path, text)
    print(f"patched {path}")

def insert_service(path: pathlib.Path) -> None:
    if not path.is_file():
        return
    text = read_text(path)
    if "grok_agent" in text:
        print(f"{path.name} already lists grok_agent")
        return
    nl = newline_of(text)
    new, n = re.subn(
        r"(provides=\[[^\]]*)(\])",
        lambda m: m.group(1) + nl + '        "grok_agent",' + m.group(2),
        text,
        count=1,
    )
    if n != 1:
        print(f"warning: provides[] not found in {path}")
        return
    write_text(path, new)
    print(f"patched {path}")

insert_groklink(root / "lib" / "SConscript")
insert_groklink(root / "targets" / "f7" / "target.json")
insert_service(root / "applications" / "services" / "application.fam")

note = """# GrokLink overlay applied

## Included
- lib/groklink (GROKLINK_USE_FURI)
- applications/services/grok_agent (service + CLI registration)

## Build
```
./fbt COMPACT=1 DEBUG=0
```

## SD card
Copy GrokLink-Firmware/sd_card/groklink -> /ext/groklink on the device.

## Verify
- CLI: groklink status
- CLI RPC: groklink rpc {"id":1,"method":"status"}
- PC: groklink connect --port auto --transport cli

## Notes
- SubGHz RX uses furi_hal_subghz async capture (pulse count).
- SubGHz/IR full file TX encoders are intentionally conservative until validated.
- Safety gates remain mandatory for TX-class actions.
- applications_user in the firmware tree is left untouched.
"""
write_text(root / "GROKLINK_OVERLAY.md", note)
print("wrote GROKLINK_OVERLAY.md")
PY

echo "Overlay complete -> $FIRMWARE_ROOT"
