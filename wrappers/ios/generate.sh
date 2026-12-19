#!/bin/sh
set -eu
cd "$(dirname "$0")"
xcrun --sdk macosx swift Tools/Icon.swift
xcodegen generate
