# Contributing

Thanks for helping. Open an issue before a large change, so nobody does the work twice.

1. Fork the repository and make a branch.
2. Add or update tests, then run `pytest -q` and `npm run build` (see the README). For Docker changes, run `tests/e2e/run.sh`. For `infra/`, run `tofu test` in each folder. Neither needs an AWS account.
3. Open a pull request that says what changed and why.

## Rules that keep this safe

- This repository is public. Never add real logs, captured files, attacker addresses, server addresses, keys or passwords. In examples, use `192.0.2.0/24`, `198.51.100.0/24` or `203.0.113.0/24`.
- Never attach malware, even in a zip file.
- Treat everything from the sensor as hostile. New fields go through `clean.py`, with a test for bad input.
- The dashboard only reads. Don't add a route or button that changes the sensor.
- Never render captured text as HTML or turn it into a link.
- Don't loosen the outbound block, container limits or database permissions without discussing it first.
- Pin new dependencies, container images and GitHub Actions to exact versions.
