# Security

Please don't open a public issue for a security problem. Use **Security > Report a vulnerability** on this repository's GitHub page.

These matter most:

- a way for the sensor to open an outbound connection
- a way from the sensor to the collector, database or dashboard
- captured text that runs as code in the dashboard
- secrets or real captured data in this repository

Please test only on your own setup, never on a sensor that someone else runs. Problems in Cowrie itself belong with [the Cowrie project](https://github.com/cowrie/cowrie).
