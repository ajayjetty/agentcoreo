#!/bin/sh
# Every test, on a fake model: no network, no paid calls.
cd "$(dirname "$0")" && nice -n 19 python3 -W ignore -m unittest discover -s tests -t . && nice -n 19 node --test tests/js/*.mjs && for f in agentcoreo/static/*.js; do node --check "$f" || exit 1; done
