# v4 matched fact flips: exploratory only

**Status: not selected; not trained; do not use as a training result.**

These files were generated as an exploratory derivative of the existing v4 training split. During the fixed-model/data diagnosis, the project already ran a query-triplet sampling comparison and a single-fact-flip evaluation. This derivative is weaker than the existing reviewed course: its selected pair keys are not globally excluded from all initialization-training provenance, and the source split is only the current v4 training file.

No model was trained from these files. They did not alter the production checkpoint or any existing optimizer state. The user requested that the current diagnosis stop opening duplicate corpus/parameter branches; keep this package only as an audit trail and do not promote it without a new explicit decision after the current diagnosis is closed.

See `manifest.json` for source hashes, construction method, and the same status flag.
