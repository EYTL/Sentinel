# demo_service/Dockerfile: package demo_service as a container image.
#
# Build and run it from the repo root:
#   docker build -t demo-service ./demo_service
#   docker run -d --name demo-service -p 5000:5000 demo-service
# The container name must be "demo-service", because config.yaml refers to it.

# 1. Start from a small official image that already has Python.
FROM python:3.11-slim

# 2. Work inside /app in the image.
WORKDIR /app

# 3. Install Flask first. Copying requirements.txt on its own lets Docker cache
#    this layer, so changing app.py does not reinstall Flask every build.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 4. Copy the app itself.
COPY app.py .

# 5. Document the port the app listens on.
EXPOSE 5000

# 6. Start the app. Exec form (a list) makes Python PID 1, so `docker stop` reaches it directly.
CMD ["python", "app.py"]
