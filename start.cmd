@echo off
rem Starts the program and opens its page. Close this window to quit.
title The Nightwatch
python -B "%~dp0app\page.py"
if errorlevel 1 pause
