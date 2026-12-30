#!/usr/bin/env bash
# Hapat qe Render i ekzekuton ne cdo deploy
set -o errexit

pip install -r requirements.txt
python manage.py collectstatic --no-input
python manage.py migrate