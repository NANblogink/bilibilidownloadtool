#!/usr/bin/env bash
# 在 macOS 上构建 BilibiliDownloader.app（PyInstaller onedir + BUNDLE）
#
# 用法：
#   ./scripts/build_macos.sh
# 可选环境变量：
#   PYTHON_BIN       指定 Python 解释器（默认自动创建 .venv-build 并安装依赖）
#   BILI_TOOLS_DIR   包含 ffmpeg/ mpv/ bento4/ 的目录（默认仓库根目录）
#   BILI_ICON        指定 .icns 图标路径（默认由 logo.png 自动生成）
#   SKIP_DEPS=1      跳过依赖安装（使用 PYTHON_BIN 或 .venv-build 中已有环境）
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

if [ "$(uname -s)" != "Darwin" ]; then
  echo "[build] 仅支持在 macOS 上执行" >&2
  exit 1
fi

ARCH="$(uname -m)"
if [ "$ARCH" = "arm64" ]; then
  ARCH_TAG="arm64"
else
  ARCH_TAG="x86_64"
fi

# ---------- 1. Python 环境 ----------
if [ -n "${PYTHON_BIN:-}" ]; then
  PY="$PYTHON_BIN"
  SKIP_DEPS="${SKIP_DEPS:-1}"
else
  VENV="$ROOT/.venv-build"
  if [ ! -x "$VENV/bin/python" ]; then
    "${PYTHON_BIN:-python3}" -m venv "$VENV"
  fi
  PY="$VENV/bin/python"
fi

if [ "${SKIP_DEPS:-0}" != "1" ]; then
  echo "[build] 安装 Python 依赖（首次可能较慢）..."
  "$PY" -m pip install --upgrade pip >/dev/null
  "$PY" -m pip install -r "$ROOT/requirements.txt" pyinstaller
fi

if ! "$PY" -c "import PyInstaller" >/dev/null 2>&1; then
  echo "[build] 当前 Python 环境缺少 PyInstaller，请先安装：$PY -m pip install -r requirements.txt pyinstaller" >&2
  exit 1
fi

# ---------- 2. 准备 macOS 运行组件 ----------
TOOLS_DIR="${BILI_TOOLS_DIR:-$ROOT}"
if [ ! -x "$TOOLS_DIR/ffmpeg/bin/ffmpeg" ] || [ ! -f "$TOOLS_DIR/bento4/bin/mp4decrypt" ] \
   || { [ ! -f "$TOOLS_DIR/mpv/mpv" ] && [ ! -f "$TOOLS_DIR/mpv/mpv.app/Contents/MacOS/mpv" ]; }; then
  ARCHIVE="$ROOT/tools-macos-${ARCH_TAG}.tar.xz"
  if [ -f "$ARCHIVE" ]; then
    echo "[build] 解压 macOS 运行组件: $ARCHIVE"
    tar -xJf "$ARCHIVE" -C "$TOOLS_DIR" ffmpeg mpv bento4
  else
    echo "[build] 缺少 macOS 运行组件（ffmpeg/mpv/bento4）。" >&2
    echo "        请将 tools-macos-${ARCH_TAG}.tar.xz 放到仓库根目录，或设置 BILI_TOOLS_DIR 指向已准备好的组件目录。" >&2
    exit 1
  fi
fi
chmod +x "$TOOLS_DIR/ffmpeg/bin/ffmpeg" "$TOOLS_DIR/ffmpeg/bin/ffprobe" "$TOOLS_DIR/ffmpeg/bin/ffplay" \
         "$TOOLS_DIR/bento4/bin/mp4decrypt" 2>/dev/null || true
[ -f "$TOOLS_DIR/mpv/mpv" ] && chmod +x "$TOOLS_DIR/mpv/mpv"
[ -f "$TOOLS_DIR/mpv/mpv.app/Contents/MacOS/mpv" ] && chmod +x "$TOOLS_DIR/mpv/mpv.app/Contents/MacOS/mpv"

# ---------- 3. 生成 .icns ----------
if [ -z "${BILI_ICON:-}" ]; then
  BUILD_TMP="$ROOT/build/macos"
  mkdir -p "$BUILD_TMP"
  ICONSET="$BUILD_TMP/AppIcon.iconset"
  BILI_ICON="$BUILD_TMP/AppIcon.icns"
  rm -rf "$ICONSET"
  mkdir -p "$ICONSET"
  for size in 16 32 128 256 512; do
    sips -z "$size" "$size" "$ROOT/logo.png" --out "$ICONSET/icon_${size}x${size}.png" >/dev/null
    double=$((size * 2))
    sips -z "$double" "$double" "$ROOT/logo.png" --out "$ICONSET/icon_${size}x${size}@2x.png" >/dev/null
  done
  iconutil -c icns "$ICONSET" -o "$BILI_ICON"
fi
export BILI_TOOLS_DIR="$TOOLS_DIR"
export BILI_ICON

# ---------- 4. PyInstaller 构建 ----------
echo "[build] 开始构建 macOS .app ..."
"$PY" -m PyInstaller --noconfirm --clean \
  --workpath "$ROOT/build/macos-work" \
  --distpath "$ROOT/dist" \
  "$ROOT/packaging/macos/BilibiliDownloader.spec"

APP_PATH="$ROOT/dist/BilibiliDownloader.app"
if [ ! -d "$APP_PATH" ]; then
  echo "[build] 未生成 $APP_PATH" >&2
  exit 1
fi

# ---------- 5. 清理权限并 ad-hoc 签名 ----------
find "$APP_PATH" -name "._*" -type f -delete 2>/dev/null || true
find "$APP_PATH/Contents" \( -name "ffmpeg" -o -name "ffprobe" -o -name "ffplay" -o -name "mp4decrypt" -o -name "mpv" \) \
  -type f -exec chmod +x {} \; 2>/dev/null || true
echo "[build] 进行 ad-hoc 代码签名 ..."
codesign --force --deep --sign - "$APP_PATH" >/dev/null
codesign --verify --deep --strict "$APP_PATH"

# ---------- 6. 打包 zip / dmg ----------
VERSION="$("$PY" -c "import json;print(json.load(open('$ROOT/version_info.json',encoding='utf-8')).get('version','2.3.0'))" 2>/dev/null || echo "2.3.0")"
BASENAME="BilibiliDownloader-${VERSION}-macOS-${ARCH_TAG}"
mkdir -p "$ROOT/dist"
ZIP_PATH="$ROOT/dist/${BASENAME}.zip"
DMG_PATH="$ROOT/dist/${BASENAME}.dmg"

echo "[build] 生成 zip: $ZIP_PATH"
rm -f "$ZIP_PATH"
ditto -c -k --sequesterRsrc --keepParent "$APP_PATH" "$ZIP_PATH"

if command -v hdiutil >/dev/null 2>&1; then
  echo "[build] 生成 dmg: $DMG_PATH"
  DMG_STAGE="$ROOT/build/macos/dmg-stage"
  rm -rf "$DMG_STAGE"
  mkdir -p "$DMG_STAGE"
  cp -R "$APP_PATH" "$DMG_STAGE/"
  ln -s /Applications "$DMG_STAGE/Applications"
  rm -f "$DMG_PATH"
  hdiutil create -volname "BilibiliDownloader" -srcfolder "$DMG_STAGE" -ov -format UDZO "$DMG_PATH" >/dev/null
  rm -rf "$DMG_STAGE"
fi

echo "[build] 完成："
echo "  $APP_PATH"
echo "  $ZIP_PATH"
[ -f "$DMG_PATH" ] && echo "  $DMG_PATH"