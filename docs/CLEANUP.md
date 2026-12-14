# Project organization and cleanup

Moved unit tests into `tests/`, evaluation commands into `scripts/`, and evaluation/audit documents into `docs/`. Split the live frontend into HTML, CSS and JavaScript. Updated documented commands and provided a working `start.bat`.

Removed eight empty placeholder files: seven unused backend modules (`answer_generator`, `config`, `feedback_generator`, `next_steps_extractor`, `progress_manager`, `report_generator`, `speaker_detection`) and the empty `stop.bat`. Removed the old `venv`, whose configuration referenced a missing Python installation on another path. Its replacement `.training-venv` was preserved.

Preserved all recordings, transcripts, audio, trained adapters, model caches, local databases, evaluation evidence, the original analyzer, and the working training environment. These are meaningful project assets, not disposable files. No Git history was changed.
