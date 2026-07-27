# Local development setup

This guide prepares the shared Python environment for `light-assist`. Complete
it once, then follow the separate guide for each integration you enable.

## Requirements

- Python 3.10 or newer
- Git
- A POSIX-compatible shell such as zsh or bash

## Create the virtual environment

From the repository root:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
```

The shell prompt normally displays `(.venv)` while the environment is active.
Run `deactivate` when you are finished.

## Create the local environment file

```bash
cp .env.example .env
```

Only fill in credentials for integrations you use. `.env` is ignored by Git;
`.env.example` contains placeholders and documents the supported variables.

Load the variables into the current shell:

```bash
set -a
source .env
set +a
```

This project intentionally does not load `.env` automatically, so it can remain
dependency-free. Load it once in every new terminal session before running a
command.

## Verify the installation

```bash
light-assist --version
light-assist --help
python -m unittest discover -s tests -v
```

Next, select a service from the [integration guides](integrations/README.md).

## Updating the environment

After pulling changes to `pyproject.toml`, reactivate the environment and
refresh the editable installation:

```bash
source .venv/bin/activate
python -m pip install -e .
```

To rebuild a broken environment, remove `.venv`, then repeat the creation
steps. Do not remove `.env`; it contains your local credentials.
