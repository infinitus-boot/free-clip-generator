#!/usr/bin/env bash
# Stream Clip Pro: dependency check + auto-install.
# Safe to run repeatedly. Prints one line per tool: OK / INSTALLED / MISSING.
set -u

PY="${PYTHON:-python3}"
command -v "$PY" >/dev/null 2>&1 || PY=python
if ! command -v "$PY" >/dev/null 2>&1; then
  echo "MISSING python3 -> install Python 3.9+ from https://www.python.org/downloads/"
  exit 1
fi

pipi() { "$PY" -m pip install -U --quiet "$@" 2>/dev/null || "$PY" -m pip install -U --quiet --break-system-packages "$@"; }

# 1) yt-dlp
if "$PY" -m yt_dlp --version >/dev/null 2>&1; then
  echo "OK        yt-dlp $("$PY" -m yt_dlp --version)"
else
  pipi yt-dlp && echo "INSTALLED yt-dlp" || echo "MISSING   yt-dlp -> python -m pip install -U yt-dlp"
fi

# 2) ffmpeg + ffprobe (system package; needs a package manager)
if command -v ffmpeg >/dev/null 2>&1 && command -v ffprobe >/dev/null 2>&1; then
  echo "OK        ffmpeg $(ffmpeg -version | head -1 | awk '{print $3}')"
else
  if command -v brew >/dev/null 2>&1; then brew install ffmpeg
  elif command -v apt-get >/dev/null 2>&1; then sudo apt-get update -y && sudo apt-get install -y ffmpeg
  elif command -v dnf >/dev/null 2>&1; then sudo dnf install -y ffmpeg
  elif command -v pacman >/dev/null 2>&1; then sudo pacman -S --noconfirm ffmpeg
  elif command -v winget >/dev/null 2>&1; then winget install --id Gyan.FFmpeg -e
  fi
  if command -v ffmpeg >/dev/null 2>&1; then echo "INSTALLED ffmpeg"; else echo "MISSING   ffmpeg -> install from https://ffmpeg.org/download.html"; fi
fi

# 3) Pillow (for sheet.py contact sheets)
if "$PY" -c "import PIL" >/dev/null 2>&1; then echo "OK        pillow"; else pipi pillow && echo "INSTALLED pillow" || echo "MISSING   pillow -> python -m pip install pillow"; fi

# 4) faster-whisper (only used when a video has no captions; large download on first use)
if "$PY" -c "import faster_whisper" >/dev/null 2>&1; then echo "OK        faster-whisper"; else pipi faster-whisper && echo "INSTALLED faster-whisper" || echo "MISSING   faster-whisper (optional) -> python -m pip install faster-whisper"; fi

# 5) numpy (audio energy scoring)
if "$PY" -c "import numpy" >/dev/null 2>&1; then echo "OK        numpy"; else pipi numpy && echo "INSTALLED numpy" || echo "MISSING   numpy -> python -m pip install numpy"; fi
