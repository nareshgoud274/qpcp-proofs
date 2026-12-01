#!/usr/bin/env bash
# Installs a pinned elan release on Linux (x86_64 or aarch64) and puts it on the
# PATH. Used by CI and by volunteers' workspaces (JOIN.md, "Set up"). The
# download is checked against a fixed SHA-256 before anything in it runs; elan
# then installs no toolchain (--default-toolchain none): the Lean version comes
# from lean-toolchain when lake first runs.
#
# elan-init.sh, the usual installer, always fetches the latest elan release,
# so pinning that script would not pin elan; this script is used instead.
# To update: pick a release, and for each archive below
# (elan-<arch>-unknown-linux-gnu.tar.gz) replace its SHA-256, checking it
# against the release's published digest.
set -euo pipefail
ELAN_VERSION="v4.4.0"
ELAN_SHA256_X86_64="0e8250aa2be86c7af929ade68db617af9edc8b9ccf6eaf5ece228250d0d032e2"
ELAN_SHA256_AARCH64="45cde3006f82f98804c94cf2ca4949d117060a5f3cc8afa62f523759947ee21f"
if [ "$(uname -s)" != "Linux" ]; then
  echo "install_elan.sh: Linux only (this is $(uname -s))" >&2; exit 1
fi
case "$(uname -m)" in
  x86_64) arch=x86_64; sha="$ELAN_SHA256_X86_64" ;;
  aarch64|arm64) arch=aarch64; sha="$ELAN_SHA256_AARCH64" ;;
  *) echo "install_elan.sh: unsupported architecture $(uname -m) (x86_64 and aarch64 only)" >&2; exit 1 ;;
esac
dir="$(mktemp -d)"; trap 'rm -rf "$dir"' EXIT
url="https://github.com/leanprover/elan/releases/download/${ELAN_VERSION}/elan-${arch}-unknown-linux-gnu.tar.gz"
# The download of the pinned archive, and only that, is retried: at most ATTEMPTS transfers of the
# same URL, each into a fresh temporary file (a failed attempt's partial file is deleted), with
# increasing delays, connection and transfer timeouts, and an overall ceiling. Transport failures and
# transient HTTP answers (408, 429, 5xx, and the 618 seen in CI) are retried; any other failure
# (404, 403, ...) stops at once. Exhaustion exits non-zero. Nothing after a successful transfer is
# ever retried: the archive is then checked once against the pinned SHA-256 (a mismatch is a hard
# failure), extracted once and installed once.
ATTEMPTS=3; DELAYS=(5 15); CEILING=300; CONNECT_TIMEOUT=20; TRANSFER_TIMEOUT=120
start="$(date +%s)"; archive="$dir/elan.tar.gz"; got=""
for attempt in $(seq 1 "$ATTEMPTS"); do
  left=$(( CEILING - ( $(date +%s) - start ) ))
  if [ "$left" -le 0 ]; then
    echo "install_elan.sh: the download time limit (${CEILING} s) is spent" >&2; break
  fi
  part="$(mktemp "$dir/part.XXXXXX")"
  code="" rc=0
  code="$(curl -sSfL --connect-timeout "$CONNECT_TIMEOUT" --max-time "$(( left < TRANSFER_TIMEOUT ? left : TRANSFER_TIMEOUT ))" \
            -o "$part" -w '%{http_code}' "$url")" || rc=$?
  if [ "$rc" -eq 0 ]; then mv "$part" "$archive"; got=1; break; fi
  rm -f "$part"
  echo "install_elan.sh: download attempt $attempt of $ATTEMPTS failed (curl exit $rc, HTTP ${code:-none})" >&2
  case "$rc" in
    22) case "$code" in 408|429|5??|618) ;; *) break ;; esac ;;
    6|7|18|28|35|52|55|56) ;;
    *) break ;;
  esac
  if [ "$attempt" -lt "$ATTEMPTS" ]; then sleep "${DELAYS[$((attempt - 1))]}"; fi
done
if [ -z "$got" ]; then
  echo "install_elan.sh: could not download elan ${ELAN_VERSION} for ${arch}; nothing was installed" >&2
  exit 1
fi
echo "${sha}  $archive" | sha256sum -c --quiet -
echo "install_elan.sh: elan ${ELAN_VERSION} for ${arch} Linux, SHA-256 checked"
tar -xzf "$archive" -C "$dir"
"$dir/elan-init" -y --no-modify-path --default-toolchain none
echo "$HOME/.elan/bin" >> "${GITHUB_PATH:-/dev/null}"
