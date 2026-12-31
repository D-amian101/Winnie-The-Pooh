"""Decide whether AWS flow log lines show the sensor starting a connection.

Needs a flow log with this custom format:
  ${start} ${srcaddr} ${srcport} ${dstport} ${protocol} ${action} ${flow-direction}
Reading them from AWS is not written yet; this is the rule that will be used.
"""


def count_outbound(lines, listening_ports):
    """Return (allowed, blocked). Replies to visitors leave from a listening TCP
    port and are marked ACCEPT too, so they are not counted as allowed."""
    allowed = blocked = 0
    for line in lines:
        parts = line.split()
        if len(parts) != 7 or parts[6] != "egress":
            continue
        _, _, srcport, _, protocol, action, _ = parts
        if action == "REJECT":
            blocked += 1
        elif action == "ACCEPT" and not (protocol == "6" and srcport in {str(p) for p in listening_ports}):
            allowed += 1
    return allowed, blocked
