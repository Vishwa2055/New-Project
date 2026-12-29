@echo off
cd /d "%~dp0"
set "ICON="
if exist Framepick.ico set "ICON=/win32icon:Framepick.ico"
"%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:winexe %ICON% Framepick.cs
