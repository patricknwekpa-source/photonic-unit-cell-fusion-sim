# Replication workflow

1. Post a GitHub replication issue and invite independent replicators.
2. Select a replicator and agree in writing on payment terms and a deadline.
   The repository's stated bounty is $250 for a complete report, pass or fail;
   payment should be held by an agreed escrow or institutional process.
3. The replicator clones the cited commit, installs dependencies, runs
   `python verify.py` and `python tools/gds_audit.py`, and completes
   `REPORT_TEMPLATE.md`.
4. Review the report, request discrepancies or logs, and publish the accepted
   report and machine-readable metadata.
5. The archived v0.4.0 release is available at
   https://doi.org/10.5281/zenodo.25345209 and is linked from the README badge.

The replication report does not replace model validation or physical hardware
measurement.
