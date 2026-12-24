# Dockerfile: package Sentinel itself as a container image.
#
# Normally you start it with Docker Compose (see docker-compose.yml), which also starts
# demo-service and wires the two together. To build the image on its own, from the repo root:
#   docker build -t sentinel .

# 1. Sentinel restarts other containers with the `docker` command. We only need the docker
#    CLIENT in the image (the daemon is the host's, reached through the mounted socket), so we
#    copy the single binary out of Docker's official CLI image instead of installing all of Docker.
FROM docker:27-cli AS dockercli

# 2. The real image: small official Python, same version as demo_service and CI.
FROM python:3.11-slim

COPY --from=dockercli /usr/local/bin/docker /usr/local/bin/docker

# 3. Print log lines straight away instead of holding them in a buffer,
#    so `docker logs` (and CloudWatch later) see every line as it happens.
ENV PYTHONUNBUFFERED=1

WORKDIR /app

# 4. Dependencies first, so editing the code doesn't reinstall them on every build.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 5. The code and the default config. Settings come from environment variables
#    (see config.yaml and .env.example), so the same image runs on a laptop and on EC2.
COPY sentinel/ ./sentinel/
COPY config.yaml .

# 6. Logs go to /data, which docker-compose.yml mounts as a volume so they survive restarts.
ENV SENTINEL_INCIDENT_LOG=/data/incidents.log \
    SENTINEL_ALERT_LOG=/data/alerts.log

# 7. Same trick as demo_service: Python as PID 1 ignores SIGTERM, so stop it with SIGINT (Ctrl+C),
#    which Sentinel catches to print "Sentinel stopped." and exit at once.
STOPSIGNAL SIGINT

CMD ["python", "-m", "sentinel.main"]
