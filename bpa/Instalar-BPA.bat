@echo off
title HMPCF - Instalar BPA
REM Dois cliques: baixa a versao nova e roda o instalar.ps1. Pode rodar quantas vezes quiser.
REM Pode ser copiado para um pendrive. So ASCII.
set "PASTA=%~1"
if "%PASTA%"=="" set "PASTA=C:\HMPCF-Automation-System"
if not exist "%PASTA%\.git" (
  echo Nao achei o sistema em %PASTA%.
  pause
  exit /b 1
)
echo Baixando a versao nova...
git -C "%PASTA%" pull --ff-only
if errorlevel 1 (
  echo.
  echo NAO consegui baixar. Confira a internet e mande esta tela para analise.
  pause
  exit /b 1
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%PASTA%\bpa\instalar.ps1"
echo.
pause
