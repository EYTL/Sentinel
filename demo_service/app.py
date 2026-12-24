"""demo_service/app.py: a tiny web app that Sentinel watches, and that you can break on purpose.

Routes
- GET /health -> "OK" with status 200 while healthy, "BROKEN" with status 500 after /break.
- GET /break  -> makes /health start failing.
- GET /fix    -> makes /health healthy again (a container restart also fixes it).
"""

from flask import Flask

app = Flask(__name__)

# One switch for the whole app. It lives in memory, so a restart resets it to True.
healthy = True


@app.route("/health")
def health():
    if healthy:
        return "OK", 200
    return "BROKEN", 500


@app.route("/break")
def break_service():
    global healthy  # change the module-level switch, not a new local variable
    healthy = False
    return "demo-service is now broken. /health will answer 500.", 200


@app.route("/fix")
def fix_service():
    global healthy
    healthy = True
    return "demo-service is healthy again.", 200


if __name__ == "__main__":
    # 0.0.0.0 = listen on every network interface, so Docker can forward port 5000 to it.
    app.run(host="0.0.0.0", port=5000)
