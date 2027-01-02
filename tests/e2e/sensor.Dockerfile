# The sensor's log door, with the real SSH settings and the real read-log.
# ubuntu:24.04
FROM ubuntu@sha256:a8417def3fc37c2d8cf513fe69ef871d415a45a27847779fae461c5047710edd
RUN apt-get update && apt-get install -y --no-install-recommends openssh-server python3
RUN useradd --system --shell /bin/sh --home-dir /nonexistent --password '*' logreader && mkdir -p /run/sshd && rm -f /etc/ssh/ssh_host_*
COPY sensor/read-log /usr/local/bin/read-log
COPY sensor/host/sshd_config /etc/ssh/sshd_config
CMD ["sh", "-c", "install -m 600 /keys/host /etc/ssh/ssh_host_ed25519_key && install -m 644 /keys/logreader_keys /etc/ssh/logreader_keys && exec /usr/sbin/sshd -D -e"]
