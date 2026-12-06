#!/bin/bash


set -e

BASE_DIR="app"
css_files=$(find . -type f -name "*.css" -not -path "*/.venv/*" -not -path "*/staticfiles/*" -not -path "*/node_modules/*" -not -path "*/public/*")
js_files=$(find . -type f -name "*.js" -not -path "*/.venv/*" -not -path "*/staticfiles/*" -not -path "*/node_modules/*" -not -path "*/public/*")
html_files=$(find . -type f -name "*.html" -not -path "*/.venv/*" -not -path "*/staticfiles/*" -not -path "*/node_modules/*" -not -path "*/public/*")

: "${VIRTUAL_ENV?Python virtual env must be active}"

echo "Executing Ruff..." && ruff check --fix . && ruff format .
echo "Executing DJFormater..." && djlint $html_files --quiet --reformat
echo "Executing JS-Beautifier..." && js-beautify $js_files
echo "Executing CSS-Beautifier..." && css-beautify -r $css_files
