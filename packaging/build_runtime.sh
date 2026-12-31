#!/usr/bin/env bash
# Build the self-contained runtime bundled into the macOS app:
#   generated/runtime/python   standalone CPython 3.12 + service + mflux + ltx-2-mlx (no PyTorch)
#   generated/engines/         audiocpp_cli (+ VAD assets), llama-completion, sd-cli, ffmpeg
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$ROOT/app/src-tauri/generated"
PY_SRC="$(uv python find 3.12)"                      # .../cpython-3.12.x/bin/python3.12
PY_HOME="$(cd "$(dirname "$(readlink -f "$PY_SRC")")/.." && pwd -P)"

rm -rf "$OUT/runtime" "$OUT/engines"
mkdir -p "$OUT/runtime" "$OUT/engines"

# 1. Private copy of the interpreter. Never install into the shared uv install.
cp -R "$PY_HOME/" "$OUT/runtime/python"
[ -L "$OUT/runtime/python" ] && { echo "runtime/python must not be a symlink" >&2; exit 1; }
PY="$OUT/runtime/python/bin/python3.12"
rm -f "$OUT/runtime/python/lib/python3.12/EXTERNALLY-MANAGED"
case "$(cd "$(dirname "$PY")" && pwd -P)" in "$OUT"/*) ;; *) echo "refusing to install outside $OUT" >&2; exit 1 ;; esac

# Wheels are chosen for this macOS version, not for the build machine's: mlx built for a newer
# macOS fails on older ones ("invalid value 'metal4.1'").
MACOS_MIN=14.0
export MACOSX_DEPLOYMENT_TARGET="$MACOS_MIN"
PIP=(uv pip install -q --python "$PY" --break-system-packages --no-sources --python-platform aarch64-apple-darwin
     -c "$ROOT/packaging/macos-constraints.txt")
# Build real wheels: the ltx-2-mlx workspace would otherwise install its packages as
# editable links back into this checkout, which breaks on any other machine.
WHEELS="$OUT/.wheels"
rm -rf "$WHEELS"
for pkg in "$ROOT/service" "$ROOT/video/ltx-2-mlx/packages/ltx-core-mlx" "$ROOT/video/ltx-2-mlx/packages/ltx-pipelines-mlx"; do
  uv build -q --wheel --no-sources "$pkg" -o "$WHEELS"
done
"${PIP[@]}" "$WHEELS"/*.whl
rm -rf "$WHEELS"
# mflux declares torch/opencv/matplotlib, but the pre-converted MLX weights we ship do not need them.
"${PIP[@]}" --no-deps "mflux==0.25.0"
"${PIP[@]}" filelock fonttools "huggingface-hub>=1.1.6,<2" "mlx>=0.32.0,<0.33" "numpy>=2" piexif "pillow>=13" \
  platformdirs regex requests "safetensors>=0.4.4" sentencepiece toml tqdm "transformers>=5.5,<6" urllib3 protobuf pyyaml

# A second mlx built for macOS 26 and later, which adds the M5 GPU acceleration. The service puts it
# first on the engines' path when the system supports it (config.py).
MLX_VERSION="$(sed -n 's/^mlx==//p' "$ROOT/packaging/macos-constraints.txt")"
MACOSX_DEPLOYMENT_TARGET=26.0 uv pip install -q --python "$PY" --break-system-packages --no-deps \
  --python-platform aarch64-apple-darwin --target "$OUT/runtime/mlx-macos26" "mlx==$MLX_VERSION" "mlx-metal==$MLX_VERSION"

# Trim what never runs in the app.
SP="$OUT/runtime/python/lib/python3.12"
rm -rf "$SP"/test "$SP"/idlelib "$SP"/tkinter "$SP"/turtledemo "$SP"/ensurepip "$SP"/site-packages/pip \
       "$OUT/runtime/python/lib/"libtcl* "$OUT/runtime/python/lib/"libtk* "$OUT/runtime/python/lib/"tcl* "$OUT/runtime/python/lib/"tk* \
       "$OUT/runtime/python/share" "$OUT/runtime/python/include"
find "$OUT/runtime" -name "__pycache__" -type d -prune -exec rm -rf {} +
find "$OUT/runtime" -path "*/site-packages/*/tests" -type d -prune -exec rm -rf {} +

# Precompile once so the app never writes __pycache__ inside its (signed) bundle.
"$PY" -m compileall -q -j 0 --invalidation-mode unchecked-hash "$SP" >/dev/null || true

# 2. Native engines.
# A build from the engine checkouts is kept in .cache/macos-engines, so packaging still works
# after the (large) build folders are cleaned.
AC="$ROOT/music/audio.cpp-latest"
CACHE="$ROOT/.cache/macos-engines"
mkdir -p "$CACHE/audiocpp/assets/framework/models" "$CACHE/sdcpp"
keep() {  # keep <built file> <cache path>
  [ -f "$1" ] && cp "$1" "$CACHE/$2"
  [ -f "$CACHE/$2" ] || { echo "missing engine: build $1 first" >&2; exit 1; }
}
keep "$AC/build/macos-metal-release/bin/audiocpp_cli" audiocpp/audiocpp_cli
# The VAD weights are pinned separately from the engine, in the same file Windows builds use.
VAD="$CACHE/audiocpp/assets/framework/models/silero_vad/silero_vad_16k.safetensors"
read -r VAD_URL VAD_SHA < <(python3 -c 'import json,sys; v=json.load(open(sys.argv[1]))["silero_vad"]; print(v["url"], v["sha256"])' "$ROOT/packaging/windows-engines.json")
if ! echo "$VAD_SHA  $VAD" | shasum -a 256 -c - >/dev/null 2>&1; then
  mkdir -p "$(dirname "$VAD")"
  curl -fL --retry 3 -o "$VAD" "$VAD_URL"
  echo "$VAD_SHA  $VAD" | shasum -a 256 -c - >/dev/null || { echo "silero_vad checksum mismatch" >&2; exit 1; }
fi
keep "$ROOT/engines/llama.cpp/build-static/bin/llama-completion" llama-completion
# stable-diffusion.cpp (Metal): Qwen-Image 2.1 and Qwen-Image-Edit run on it on the Mac too.
keep "$ROOT/image/stable-diffusion.cpp/build/bin/sd-cli" sdcpp/sd-cli
if [ ! -f "$CACHE/ffmpeg" ]; then
  "${PIP[@]}" imageio-ffmpeg
  cp "$("$PY" -c 'import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())')" "$CACHE/ffmpeg"
  uv pip uninstall -q --python "$PY" --break-system-packages imageio-ffmpeg || true
fi
cp -R "$CACHE/." "$OUT/engines/"

# Fail the build if anything still points back into the development checkout.
if grep -rl "$ROOT" "$OUT/runtime/python/lib/python3.12/site-packages" --include="*.pth" --include="direct_url.json" 2>/dev/null \
   | xargs grep -l '"editable":true\|/src$' 2>/dev/null | grep -q .; then
  echo "editable install found in runtime" >&2; exit 1
fi
# Fail the build if any bundled binary needs a newer macOS than the app promises.
too_new="$(find "$OUT/engines" "$OUT/runtime/python" -type f \( -perm -u+x -o -name '*.so' -o -name '*.dylib' \) -print0 | while IFS= read -r -d '' f; do
  v="$(otool -l "$f" 2>/dev/null | awk '/minos/{print $2; exit}')"
  [ -n "$v" ] && [ "$(printf '%s\n%s\n' "$v" "$MACOS_MIN" | sort -V | tail -1)" != "$MACOS_MIN" ] && echo "$v ${f#"$OUT/"}"
done || true)"
[ -z "$too_new" ] || { echo "needs a newer macOS than $MACOS_MIN:" >&2; echo "$too_new" >&2; exit 1; }
# ... or links a library that only exists on the build machine (Homebrew's OpenSSL, for example).
local_libs="$(find "$OUT/engines" "$OUT/runtime" -type f \( -perm -u+x -o -name '*.so' -o -name '*.dylib' \) -print0 | while IFS= read -r -d '' f; do
  otool -L "$f" 2>/dev/null | tail -n +2 | awk -v self="/${f##*/}" '$1 ~ "^(/opt/|/usr/local/|/Users/)" && substr($1, length($1) - length(self) + 1) != self {print $1}' | sed "s|^|${f#"$OUT/"} -> |"
done || true)"
[ -z "$local_libs" ] || { echo "links libraries from the build machine:" >&2; echo "$local_libs" >&2; exit 1; }
# Every engine command must start with exactly the packages that ship.
"$PY" -c "import pillow_heif"
for engine in mflux-generate-z-image-turbo mflux-generate-flux2 mflux-generate-flux2-edit mflux-generate-flux3-edit "ltx-2-mlx generate"; do
  # shellcheck disable=SC2086
  "$PY" -m localai_service.entry $engine --help >/dev/null || { echo "$engine does not start" >&2; exit 1; }
done
du -sh "$OUT/runtime" "$OUT/engines"
