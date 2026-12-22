#!/bin/sh
# Reel Watcher for Mac and Linux. Run it again to update.
set -eu
main() {
  ref=${REEL_WATCHER_REF:-main}
  url=https://raw.githubusercontent.com/LightBlackArch/reel-watcher/$ref
  app=$HOME/.local/share/reel-watcher/app
  say() { printf '\n%s\n' "$*"; }
  get() { if command -v curl >/dev/null; then curl -fsSL "$1"; else wget -qO- "$1"; fi; }
  has() { command -v "$1" >/dev/null 2>&1; }

  say "1/3 Downloading Reel Watcher"
  mkdir -p "$app"
  for f in watch.py ig.js player.html; do
    get "$url/$f" > "$app/$f.new"
    [ -s "$app/$f.new" ] || { say "Download failed: $f"; exit 1; }
    mv "$app/$f.new" "$app/$f"
  done

  say "2/3 Getting what it needs"
  PATH=$HOME/.local/bin:$PATH
  has uv || get https://astral.sh/uv/install.sh | sh
  uv=$(command -v uv) || { say "uv did not install, see https://docs.astral.sh/uv"; exit 1; }
  "$uv" sync --script "$app/watch.py"

  # a small library the browser driver needs, missing on some fresh systems
  if [ "$(uname)" = Linux ] && ! PATH=$PATH:/sbin:/usr/sbin ldconfig -p | grep -q libatomic.so.1; then
    say "Installing libatomic (it may ask for your password)"
    if has apt-get; then sudo apt-get update -q && sudo apt-get install -y libatomic1
    elif has dnf; then sudo dnf install -y libatomic
    elif has zypper; then sudo zypper --non-interactive install libatomic1
    elif has pacman; then sudo pacman -S --needed --noconfirm libatomic
    fi || true
  fi

  if ! has_browser; then
    say "Installing a browser (it may ask for your password)"
    if [ "$(uname)" = Darwin ] || has apt-get; then "$uv" run --no-project --with playwright playwright install chrome
    elif has pacman; then sudo pacman -S --needed --noconfirm chromium
    elif has dnf; then sudo dnf install -y https://dl.google.com/linux/direct/google-chrome-stable_current_x86_64.rpm
    fi || true
    has_browser || say "Please install Google Chrome yourself: https://www.google.com/chrome"
  fi

  say "3/3 Adding it to your apps"
  if [ "$(uname)" = Darwin ]; then
    mkdir -p "$HOME/Applications"
    rm -rf "$HOME/Applications/Reel Watcher.app"
    osacompile -o "$HOME/Applications/Reel Watcher.app" \
      -e "do shell script \"'$uv' run --script '$app/watch.py' >/dev/null 2>&1 &\""
    start() { open "$HOME/Applications/Reel Watcher.app"; }
  else
    mkdir -p "$HOME/.local/share/applications"
    cat > "$HOME/.local/share/applications/reel-watcher.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Reel Watcher
Comment=Watch and answer the reels friends sent you
Exec="$uv" run --script "$app/watch.py"
Icon=video-x-generic
Terminal=false
Categories=AudioVideo;
EOF
    start() { nohup "$uv" run --script "$app/watch.py" >/dev/null 2>&1 & }
  fi
  say "Done. It is in your apps as \"Reel Watcher\"."
  if [ -z "${CI:-}" ]; then echo "Starting it now. Log in to Instagram once."; start; fi
}
has_browser() {
  if [ "$(uname)" = Darwin ]; then
    [ -d "/Applications/Google Chrome.app" ] || [ -d "/Applications/Microsoft Edge.app" ]
  else
    [ -e /opt/google/chrome/chrome ] || [ -e /opt/microsoft/msedge/msedge ] && return 0
    for b in chromium chromium-browser brave brave-browser; do
      p=$(command -v $b 2>/dev/null) || continue
      case "$p $(readlink -f "$p")" in *snap*) ;; *) return 0 ;; esac
    done
    return 1
  fi
}
main
