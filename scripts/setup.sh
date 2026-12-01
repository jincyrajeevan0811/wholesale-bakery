#!/usr/bin/env bash
# One-time local setup: virtualenv, dependencies, database, demo data.
set -euo pipefail
cd "$(dirname "$0")/.."

python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt

[ -f .env ] || cp .env.example .env

python manage.py makemigrations accounts catalog production delivery stock billing finance
python manage.py migrate
python manage.py seed_demo --sample-data

echo
echo "Done. Start the server with:"
echo "  source .venv/bin/activate && python manage.py runserver"
