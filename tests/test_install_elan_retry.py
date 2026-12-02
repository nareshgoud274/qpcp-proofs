#!/usr/bin/env python3
"""scripts/install_elan.sh retries the pinned archive download only (REVIEW227-228-229, INSTALLER-DOWNLOAD).

The real script runs with local stand-ins on PATH: uname (Linux x86_64), curl (driven by a scenario:
an HTTP code, a transport failure, a partial transfer, or success), sha256sum (passes only for the
good archive), sleep (records the delay, returns at once) and date (a controllable clock). tar is
real, and the good archive is a real .tar.gz holding an elan-init stand-in that records its
arguments.

  1. 618 then success: one verified installation; one delay of 5 s; checked once; installed once,
     with --default-toolchain none.
  2. 618 three times: exhausted after three attempts and delays of 5 and 15 s; exit non-zero;
     nothing checked, extracted or installed.
  3. A partial transfer (curl exit 18) then success: the partial file is deleted, and the retry
     writes a fresh temporary file.
  4. Transport failures (curl exits 6 and 7) then success: installed.
  5. A permanent HTTP failure (404) is not retried.
  6. A wrong archive (checksum mismatch) is a hard failure: no retry, never extracted or installed.
  7. An installer failure after a good download is not swallowed and not retried as a download.
  8. The overall ceiling: when the clock passes it, no further attempt is made.
  9. Unsupported systems fail before any network access.
 10. Every transfer has a connection timeout and a transfer timeout of at most 120 s, and uses the
     same pinned URL; the pin and its SHA-256 are unchanged by the retry.
 11. A real pinned-success control (Linux CI only): the real script, with the real network and the
     real checksum, installs elan into a temporary home.
"""
import io
import json
import os
import platform
import re
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "install_elan.sh"
fails = 0


def check(desc, okay, detail=""):
    global fails
    fails += not okay
    print(f"  {'ok  ' if okay else 'FAIL'}  {desc}" + ("" if okay else f": {str(detail)[:700]}"))


def good_archive(init_rc=0):
    """A real .tar.gz holding an elan-init stand-in that records its arguments."""
    buf = io.BytesIO()
    body = f'#!/bin/sh\necho "$@" >> "$QPCP_T/init-calls"\nexit {init_rc}\n'.encode()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        info = tarfile.TarInfo("elan-init")
        info.size, info.mode = len(body), 0o755
        tf.addfile(info, io.BytesIO(body))
    return buf.getvalue()


def run(scenario, system="Linux", machine="x86_64", init_rc=0, clock_step=1):
    """Run install_elan.sh with stand-ins. `scenario`: a list of curl actions, one per invocation:
    "ok", "bad" (wrong bytes), "partial" (some bytes, exit 18), "t6"/"t7" (transport), or an HTTP code."""
    t = Path(tempfile.mkdtemp())
    good = good_archive(init_rc)
    (t / "good.tar.gz").write_bytes(good)
    (t / "scenario").write_text("\n".join(scenario) + "\n")
    (t / "clock").write_text("1000")
    stand = {
        "uname": f'case "$1" in -s) echo {system};; -m) echo {machine};; *) echo {system};; esac\n',
        "curl": r'''
out=""; for a in "$@"; do [ "$prev" = -o ] && out="$a"; prev="$a"; done
echo "$*" >> "$QPCP_T/curl-calls"; echo "$out" >> "$QPCP_T/curl-outs"
act=$(head -1 "$QPCP_T/scenario"); tail -n +2 "$QPCP_T/scenario" > "$QPCP_T/s2"; mv "$QPCP_T/s2" "$QPCP_T/scenario"
case "$act" in
  ok) cp "$QPCP_T/good.tar.gz" "$out"; printf 200; exit 0 ;;
  bad) printf 'not the pinned archive' > "$out"; printf 200; exit 0 ;;
  partial) head -c 100 "$QPCP_T/good.tar.gz" > "$out"; printf 200; exit 18 ;;
  t6) exit 6 ;;
  t7) exit 7 ;;
  *) printf "%s" "$act"; exit 22 ;;
esac
''',
        "sha256sum": r'''
read -r sum path; echo "$sum $path" >> "$QPCP_T/sha-calls"
cmp -s "$path" "$QPCP_T/good.tar.gz"
''',
        "sleep": 'echo "$1" >> "$QPCP_T/sleeps"\n',
        "date": f'c=$(cat "$QPCP_T/clock"); echo $((c + {clock_step})) > "$QPCP_T/clock"; echo "$c"\n',
    }
    for name, body in stand.items():
        (t / name).write_text("#!/bin/bash\n" + body)
        (t / name).chmod(0o755)
    env = dict(os.environ, PATH=f"{t}:{os.environ['PATH']}", HOME=str(t / "home"), QPCP_T=str(t))
    env.pop("GITHUB_PATH", None)
    r = subprocess.run(["bash", str(SCRIPT)], env=env, capture_output=True, text=True, timeout=120)
    rd = lambda n: (t / n).read_text().splitlines() if (t / n).exists() else []
    return dict(rc=r.returncode, out=r.stdout + r.stderr, curl=rd("curl-calls"), outs=rd("curl-outs"),
                sha=rd("sha-calls"), init=rd("init-calls"), sleeps=rd("sleeps"), t=t)


r = run(["618", "ok"])
check("1. 618 then success: one verified installation, one delay of 5 s, checked once, installed once with "
      "--default-toolchain none",
      r["rc"] == 0 and len(r["curl"]) == 2 and r["sleeps"] == ["5"] and len(r["sha"]) == 1
      and r["init"] == ["-y --no-modify-path --default-toolchain none"] and r["out"].count("SHA-256 checked") == 1
      and "attempt 1 of 3 failed (curl exit 22, HTTP 618)" in r["out"], r)
r = run(["618", "618", "618"])
check("2. 618 three times: three attempts, delays 5 and 15 s, exit non-zero, nothing checked or installed",
      r["rc"] != 0 and len(r["curl"]) == 3 and r["sleeps"] == ["5", "15"] and r["sha"] == [] and r["init"] == []
      and "nothing was installed" in r["out"], r)
r = run(["partial", "ok"])
check("3. a partial transfer is discarded, and the retry writes a fresh temporary file",
      r["rc"] == 0 and len(r["outs"]) == 2 and r["outs"][0] != r["outs"][1] and not Path(r["outs"][0]).exists()
      and len(r["init"]) == 1, r)
r = run(["t6", "t7", "ok"])
check("4. transport failures (curl 6, then 7) are retried, and the third attempt installs",
      r["rc"] == 0 and len(r["curl"]) == 3 and r["sleeps"] == ["5", "15"] and len(r["init"]) == 1, r)
r = run(["404", "ok"])
check("5. a permanent HTTP failure (404) is not retried", r["rc"] != 0 and len(r["curl"]) == 1 and r["sleeps"] == []
      and r["init"] == [], r)
r = run(["bad", "ok"])
check("6. a checksum mismatch is a hard failure: no retry, never extracted or installed",
      r["rc"] != 0 and len(r["curl"]) == 1 and len(r["sha"]) == 1 and r["init"] == []
      and "SHA-256 checked" not in r["out"], r)
r = run(["ok", "ok"], init_rc=1)
check("7. an installer failure after a good download is not swallowed and not retried as a download",
      r["rc"] != 0 and len(r["curl"]) == 1 and len(r["init"]) == 1, r)
r = run(["618", "ok"], clock_step=200)
check("8. the overall ceiling: once the clock passes 300 s, no further attempt is made",
      r["rc"] != 0 and len(r["curl"]) == 1 and "time limit" in r["out"] and r["init"] == [], r)
for system, machine in (("Darwin", "arm64"), ("Linux", "riscv64")):
    r = run(["ok"], system=system, machine=machine)
    check(f"9. {system} {machine} fails before any network access", r["rc"] != 0 and r["curl"] == [], r)
r = run(["618", "618", "ok"])
urls = {c.split()[-1] for c in r["curl"]}
mt = [int(m) for c in r["curl"] for m in re.findall(r"--max-time (\d+)", c)]
src = SCRIPT.read_text()
check("10. every transfer has --connect-timeout and a --max-time of at most 120 s, and fetches the same pinned URL",
      len(r["curl"]) == 3 and all("--connect-timeout" in c for c in r["curl"]) and len(mt) == 3
      and all(0 < m <= 120 for m in mt) and len(urls) == 1
      and urls.pop().endswith("/releases/download/v4.4.0/elan-x86_64-unknown-linux-gnu.tar.gz"), r["curl"])
check("10. the pin and its SHA-256 values are unchanged",
      'ELAN_VERSION="v4.4.0"' in src
      and 'ELAN_SHA256_X86_64="0e8250aa2be86c7af929ade68db617af9edc8b9ccf6eaf5ece228250d0d032e2"' in src
      and 'ELAN_SHA256_AARCH64="45cde3006f82f98804c94cf2ca4949d117060a5f3cc8afa62f523759947ee21f"' in src)
check("10. verification, extraction and installation each appear once, after the retry loop",
      src.count("sha256sum -c") == 1 and src.count("tar -xzf") == 1 and src.count('"$dir/elan-init"') == 1
      and src.index("done\n") < src.index("sha256sum -c"))

# 11. the real pinned-success control: real network, real checksum, a temporary home
if platform.system() == "Linux" and os.environ.get("CI"):
    with tempfile.TemporaryDirectory() as home:
        env = dict(os.environ, HOME=home)
        env.pop("GITHUB_PATH", None)
        p = subprocess.run(["bash", str(SCRIPT)], env=env, capture_output=True, text=True, timeout=600)
        check("11. real pinned-success control: the real archive downloads, its SHA-256 checks, and elan installs",
              p.returncode == 0 and "SHA-256 checked" in p.stdout and (Path(home) / ".elan" / "bin" / "elan").exists(),
              (p.returncode, p.stdout[-400:], p.stderr[-400:]))
else:
    print("  skip  11. real pinned-success control (Linux CI only; the CI install step also runs the real script)")

print(f"failed {fails}")
sys.exit(1 if fails else 0)
