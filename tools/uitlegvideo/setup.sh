#!/bin/bash
# Puts the source in the folder layout the scripts expect (/home/claude/video).
# Run from the repository root. The repository itself must be at
# /home/claude/gerhardtop/global-union-forum (index.html loads the site CSS from there).
set -e
S="$(cd "$(dirname "$0")" && pwd)"
V=/home/claude/video
mkdir -p $V/full $V/audio_nl $V/audio_talen $V/pakket/app/static/video/uitleg
cp -r "$S"/anim/* $V/full/
cp "$S"/audio/nl/* $V/audio_nl/
for l in en de es fr; do mkdir -p $V/audio_talen/$l; cp "$S"/audio/$l/* $V/audio_talen/$l/; done
cp "$S"/script_talen.json $V/
echo "Ready in $V"
