# Contributing

## Report a problem or ask for a change

Open an issue on GitHub with:

- what you did (app page or command, with its options),
- what you expected and what happened (the message, or the log in `<project>/log/`),
- the versions shown on the *Current status* page or by `python scripts/project_status.py <project>`.

Please do not attach raw data or EcoTaxa tokens; a bin name is enough.

## Propose a change

1. Make a branch from `main`, one branch per change.
2. Keep the app and the command line in step: they share the code of `ifcb2ecotaxa/`, and a step must write the same
   files from both.
3. Run the tests (`python tests/test_<name>.py`, see [docs/developers.md](docs/developers.md)) and add one for new logic.
4. Update the README or the file of `docs/` that describes what you changed, and `CHANGELOG.md`.
5. Open a pull request into `main`.

Interface text, code and comments are in English.
