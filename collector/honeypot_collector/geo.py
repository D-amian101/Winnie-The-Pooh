"""Look up which country an address belongs to, using a file on this server."""
import logging
import os
import re

import maxminddb

log = logging.getLogger("collector")


class Countries:
    def __init__(self, path):
        self.path, self.stamp, self.reader = path, None, None

    def refresh(self):
        """Pick up a new file without a restart. A missing or broken file only means no map."""
        try:
            stamp = os.stat(self.path).st_mtime_ns
            if stamp != self.stamp:
                self.reader = maxminddb.open_database(self.path, maxminddb.MODE_MEMORY)
                self.stamp = stamp
        except (OSError, maxminddb.InvalidDatabaseError) as e:
            log.warning("no country data: %s", type(e).__name__)

    def __call__(self, ip):
        if self.reader is None:
            return None
        try:
            code = self.reader.get(ip)["country"]["iso_code"]
        except (KeyError, TypeError, ValueError, maxminddb.InvalidDatabaseError):
            return None
        return code if isinstance(code, str) and re.fullmatch(r"[A-Z]{2}", code) and code != "ZZ" else None
