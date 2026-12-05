# Verification and artifact provenance

Faults latch in the simulated controller and disable the outputs.

Use a fresh checkout. Run `bash scripts/verify.sh core`. Exact lane commands and tool dependencies are in [the runner](../scripts/verify.sh). Run Python package installs inside an isolated environment.

Pull requests use read-only repository access. Checkout discards credentials. Actions use upstream commit pins. No application secrets or cache writes are configured. The security workflow scans all Git blobs reachable from HEAD for selected credential formats and queries OSV using public package names and exact versions. Its CycloneDX inventory covers locked application and selected build/test packages. OS images, compiler internals, and GitHub runner software have a separate trust boundary. License metadata is informational. Review unasserted terms, source provenance and media rights before distribution.

For a private build artifact, dispatch the release workflow on a protected vMAJOR.MINOR.PATCH tag. Configure required reviewers and prevent self-review in the release-review environment. The workflow rechecks this run’s approval record, includes a source commit, hashes, advisory and inventory records, and retains the private build for seven days. The configuration has no package-publishing or deployment step. A maintainer can revert the CI commit to restore the previous workflows. Protect workflow files and scripts through required review before enabling the release lane.

The release workflow also requires a private repository. Its approval lookup is fail-closed if the platform cannot provide the record. Configure the GitHub-hosted private advisory channel and native secret scanning where your account supports them. These settings require repository administration.

Host tests exercise simulations. Hardware validation requires a board, an agreed capture and its provenance. Run `bash scripts/verify.sh zephyr` in a Zephyr v4.2.0 workspace with the matching modules and SDK 0.17.2. This manual lane builds the Feather target and runs native ztest.
