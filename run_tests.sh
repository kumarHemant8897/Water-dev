#!/bin/sh
# Runs the whole suite as independent groups side by side (about 20 s).
PY=.venv/Scripts/python.exe
A="panel or settings or tray or first_run or single_instance or frame"
run() { $PY -m pytest -q -p no:cacheprovider "$@" 2>&1 | tail -40; }
run tests/test_reminders.py tests/test_settings.py tests/test_sleep_wake.py > build/t1.txt &
run tests/test_app.py -k "$A" > build/t2.txt &
run tests/test_app.py -k "not ($A)" > build/t3.txt &
wait
cat build/t1.txt build/t2.txt build/t3.txt
rm -f build/t1.txt build/t2.txt build/t3.txt
