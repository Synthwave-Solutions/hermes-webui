#!/bin/sh
set -eu
cd "$(dirname "$0")"
python3 Tools/check_demo.py ../demo/site
xcrun --sdk macosx swift Tools/Icon.swift
xcodegen generate
