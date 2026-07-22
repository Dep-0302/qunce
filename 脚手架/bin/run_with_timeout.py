#!/usr/bin/env python3
"""Run one command with a wall-clock limit and terminate its process group.

macOS does not include GNU ``timeout`` by default. This helper keeps the
runtime self-contained, writes child stdout/stderr to explicit files, and
returns 124 after a timeout.
"""

import argparse
import os
import signal
import subprocess
import sys


TIMEOUT_EXIT = 124
TERM_GRACE_SECONDS = 2


class WrapperSignal(Exception):
    def __init__(self, signum):
        super().__init__(signum)
        self.signum = signum


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("--timeout-seconds", required=True, type=int)
    parser.add_argument("--stdout", required=True)
    parser.add_argument("--stderr", required=True)
    parser.add_argument("--cwd", required=True)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if args.timeout_seconds < 1:
        parser.error("--timeout-seconds must be a positive integer")
    if args.command and args.command[0] == "--":
        args.command = args.command[1:]
    if not args.command:
        parser.error("a command is required after --")
    return args


def stop_process_group(process):
    process_group = process.pid
    try:
        os.killpg(process_group, signal.SIGTERM)
    except ProcessLookupError:
        return
    try:
        process.wait(timeout=TERM_GRACE_SECONDS)
    except subprocess.TimeoutExpired:
        pass
    # The direct child may exit on SIGTERM while one of its descendants keeps
    # running in the same process group. Always probe/kill the whole group
    # after the grace period instead of treating the parent's exit as success.
    try:
        os.killpg(process_group, signal.SIGKILL)
    except ProcessLookupError:
        pass
    process.wait()


def main():
    args = parse_args()
    os.makedirs(os.path.dirname(os.path.abspath(args.stdout)), exist_ok=True)
    os.makedirs(os.path.dirname(os.path.abspath(args.stderr)), exist_ok=True)

    with open(args.stdout, "wb") as stdout_file, open(args.stderr, "wb") as stderr_file:
        os.chmod(args.stdout, 0o600)
        os.chmod(args.stderr, 0o600)
        handled_signals = (signal.SIGINT, signal.SIGTERM)
        old_mask = None
        if hasattr(signal, "pthread_sigmask"):
            old_mask = signal.pthread_sigmask(signal.SIG_BLOCK, handled_signals)
        try:
            process = subprocess.Popen(
                args.command,
                cwd=args.cwd,
                stdout=stdout_file,
                stderr=stderr_file,
                start_new_session=True,
            )
        except OSError as exc:
            if old_mask is not None:
                signal.pthread_sigmask(signal.SIG_SETMASK, old_mask)
            stderr_file.write(f"COMMAND_START_FAILED: {exc}\n".encode("utf-8", "replace"))
            return 127

        previous_handlers = {}

        def handle_wrapper_signal(signum, _frame):
            raise WrapperSignal(signum)

        for signum in handled_signals:
            previous_handlers[signum] = signal.signal(signum, handle_wrapper_signal)
        try:
            if old_mask is not None:
                signal.pthread_sigmask(signal.SIG_SETMASK, old_mask)
            return process.wait(timeout=args.timeout_seconds)
        except subprocess.TimeoutExpired:
            stop_process_group(process)
            marker = (
                f"QC_CLAUDE_TIMEOUT_SECONDS={args.timeout_seconds} exceeded; "
                "Claude process group terminated.\n"
            )
            stderr_file.write(marker.encode("utf-8"))
            stderr_file.flush()
            return TIMEOUT_EXIT
        except WrapperSignal as exc:
            stop_process_group(process)
            marker = (
                f"QC_WRAPPER_SIGNAL={exc.signum} received; "
                "Claude process group terminated.\n"
            )
            stderr_file.write(marker.encode("utf-8"))
            stderr_file.flush()
            return 128 + exc.signum
        except BaseException:
            stop_process_group(process)
            raise
        finally:
            for signum, previous in previous_handlers.items():
                signal.signal(signum, previous)


if __name__ == "__main__":
    sys.exit(main())
