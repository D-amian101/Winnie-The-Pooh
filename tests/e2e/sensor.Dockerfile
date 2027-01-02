# The sensor's log door, with the real SSH settings and the real read-log.
# ubuntu:24.04
FROM ubuntu@sha256:541f4bc68ba6724c7bbf055e3f8e9fd1be134f690a5521a22e7904249ed82f09
RUN apt-get update && apt-get install -y --no-install-recommends openssh-server python3
RUN useradd --system --shell /bin/sh --home-dir /nonexistent --password '*' logreader && mkdir -p /run/sshd && rm -f /etc/ssh/ssh_host_*
COPY sensor/read-log /usr/local/bin/read-log
COPY sensor/host/sshd_config /etc/ssh/sshd_config
CMD ["sh", "-c", "install -m 600 /keys/host /etc/ssh/ssh_host_ed25519_key && install -m 644 /keys/logreader_keys /etc/ssh/logreader_keys && exec /usr/sbin/sshd -D -e"]
