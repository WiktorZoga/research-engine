#!/usr/bin/env python3
"""Stands in for interactive Claude Code at its workspace trust dialog, for rengine.trust tests.

TRUST_FIXTURE_STATE marks an accepted answer; TRUST_FIXTURE_KEYS logs every byte received.
"""
import os
import sys
import time
import termios
import tty

state, keys = os.environ["TRUST_FIXTURE_STATE"], os.environ["TRUST_FIXTURE_KEYS"]
READY = '\x1b[2J❯ Try "fix lint errors"\r\n  \x1b[1C⏵⏵ accept edits on (shift+tab\x1b[1Cto cycle)\r\n'
if os.path.exists(state):
    sys.stdout.write(READY)
    sys.stdout.flush()
    time.sleep(60)
    sys.exit(0)
tty.setraw(0)
sys.stdout.write(" Quick\x1b[1Csafety check: Is this a project you created or one you trust?\r\n"
                 " ❯ No, exit\r\n   Yes, I\x1b[1Ctrust this folder\r\n Enter to confirm · Esc to cancel\r\n")
sys.stdout.flush()
time.sleep(0.5)
termios.tcflush(0, termios.TCIFLUSH)   # like Claude Code, drop keys sent before the dialog is ready
selected = 0
while True:
    data = os.read(0, 64)
    with open(keys, "ab") as log:
        log.write(data)
    if data == b"\x1b[B":
        selected = 1
        sys.stdout.write("\x1b[3A\r \x1b[4GNo, exit\r\n\x1b[38;2;1;2;3m❯\x1b[4GYes, I trust this folder\x1b[39m\r\n")
    elif data == b"\r":
        if selected != 1:
            sys.exit(1)      # "No, exit"
        open(state, "w").close()
        sys.stdout.write(READY)
    elif data.startswith(b"\x1b") and data != b"\x1b[B":
        sys.exit(2)          # Escape cancels
    sys.stdout.flush()
