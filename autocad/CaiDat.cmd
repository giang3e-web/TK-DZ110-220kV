@echo off
rem Chep plugin DZTWEB vao thu muc plugin cua nguoi dung hien tai. Khong can quyen quan tri.
set "DICH=%APPDATA%\Autodesk\ApplicationPlugins\DZTWEB.bundle"
robocopy "%~dp0DZTWEB.bundle" "%DICH%" /E /NJH /NJS /NP
if errorlevel 8 (echo CAI DAT LOI. Hay dong AutoCAD roi chay lai. & pause & exit /b 1)
echo Da cai vao %DICH%
echo Mo lai AutoCAD 2023 hoac 2024, go lenh DZTWEB.
pause
