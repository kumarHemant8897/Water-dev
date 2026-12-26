#!/bin/sh
# Runs the whole suite as independent groups side by side (about 30 s).
PY=.venv/Scripts/python.exe
A="panel or settings or tray or first_run or single_instance or frame"
T=$(mktemp -d)
run() { $PY -m pytest -q -p no:cacheprovider --durations=2 "$@" 2>&1 | tail -90; }
run tests/test_reminders.py tests/test_settings.py tests/test_sleep_wake.py > "$T/1" &
run tests/test_app.py -k "$A" > "$T/2" &
run tests/test_app.py -k "not ($A)" > "$T/3" &
run tests/test_extras.py > "$T/4" &
wait
cat "$T/1" "$T/2" "$T/3" "$T/4"
rm -r "$T"
