@echo off
rem MSPAN launcher (Multi-omics Spatial Prediction framework
rem for Amino acid and polyamine Networks)
cd /d %~dp0..
start "" ".venv\Scripts\pythonw.exe" "MSPAN\mspan.py"
