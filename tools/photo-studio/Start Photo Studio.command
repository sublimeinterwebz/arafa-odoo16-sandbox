#!/bin/bash
# Double-click to open Photo Studio.
cd "$(dirname "$0")" || exit 1

# Without Apple's developer tools, /usr/bin/python3 is only a placeholder.
if [ -x /usr/bin/python3 ] && /usr/bin/xcode-select -p >/dev/null 2>&1; then
  PYTHON=/usr/bin/python3
else
  for candidate in /opt/homebrew/bin/python3 /usr/local/bin/python3 /Library/Frameworks/Python.framework/Versions/Current/bin/python3; do
    if [ -x "$candidate" ]; then PYTHON="$candidate"; break; fi
  done
fi

if [ -z "$PYTHON" ]; then
  echo "Photo Studio needs Python, a free tool from Apple."
  echo "Click Install in the window that opens. When it finishes, double-click Start Photo Studio again."
  xcode-select --install
  exit 1
fi

exec "$PYTHON" app.py
