FROM python:3.14-slim@sha256:6d1ef73b35eb9aa9e2e268517bc82e2e8ec7a74dbac397b46c70b020331084d0
RUN apt-get update && apt-get install -y --no-install-recommends openssh-client && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY honeypot_collector honeypot_collector
RUN useradd -u 10001 collector && install -d -o 10001 -g 10001 /state
USER 10001
CMD ["python", "-m", "honeypot_collector"]
