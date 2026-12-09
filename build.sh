#!/usr/bin/env bash
# Hapat qe Render i ekzekuton ne cdo deploy. Ndalet ne gabimin e pare.
set -o errexit

pip install -r requirements.txt
python manage.py collectstatic --no-input   # CSS/JS ne staticfiles/ per WhiteNoise
python manage.py migrate                    # krijon / perditeson tabelat ne PostgreSQL
python manage.py seed_data --if-empty       # te dhenat demo vetem ne deploy-in e pare
