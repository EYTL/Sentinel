"""recover.py: fix a failed service by restarting its Docker container.

restart_container(name)  runs `docker restart <name>` and says whether it worked.
try_restart(name, ...)   does the same, but only if the cooldown allows it.

Why a cooldown: if a service is truly broken, restarting it every few seconds makes
things worse (it hides the real error and burns CPU). After one restart we wait
`cooldown_seconds` before trying again, and the incident alert tells a human.
"""

import subprocess
import time

# container name -> time.monotonic() of the last restart ATTEMPT (worked or not).
# monotonic() is a clock that never jumps backwards, unlike the wall clock,
# so a clock change on the server can't break the cooldown.
last_restart = {}


def restart_container(container_name, timeout=30):
    """Run `docker restart <container_name>`. Return True if Docker says it worked, else False.

    The command is a LIST of arguments, not one string run by a shell. So a strange
    container name like "x; rm -rf /" is just a (bad) name, never a second command.
    """
    try:
        completed = subprocess.run(
            ["docker", "restart", container_name],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except FileNotFoundError:
        # The docker command isn't installed or isn't on PATH.
        return False
    except subprocess.TimeoutExpired:
        return False
    return completed.returncode == 0


def seconds_until_allowed(container_name, cooldown_seconds, now=None):
    """How many seconds until this container may be restarted again. 0 means: now."""
    now = time.monotonic() if now is None else now
    last = last_restart.get(container_name)
    if last is None:
        return 0
    return max(0, cooldown_seconds - (now - last))


def try_restart(container_name, cooldown_seconds, now=None, restart=restart_container):
    """Restart the container unless it was restarted less than cooldown_seconds ago.

    Returns one word:
      "restarted"  Docker restarted it
      "failed"     we tried, Docker said no (the cooldown still starts, so we don't hammer it)
      "cooldown"   too soon after the last attempt, nothing was done

    `now` and `restart` can be swapped out in tests, so no real Docker or waiting is needed.
    """
    now = time.monotonic() if now is None else now
    if seconds_until_allowed(container_name, cooldown_seconds, now) > 0:
        return "cooldown"
    last_restart[container_name] = now
    return "restarted" if restart(container_name) else "failed"
