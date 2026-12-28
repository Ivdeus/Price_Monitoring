@echo off
setlocal enabledelayedexpansion
chcp 65001 >nul
cd /d "C:\Users\ivdeu\Price_Monitoring"

set "LOG=C:\Users\ivdeu\Price_Monitoring\log_actualizacion.txt"
echo ================================================== >> "%LOG%"
echo [%date% %time%] INICIO DE ACTUALIZACION >> "%LOG%"

REM Si usas Anaconda/Miniconda, descomenta la ruta que corresponda:
REM call "C:\Users\ivdeu\anaconda3\Scripts\activate.bat" base

echo [1/4] Actualizando repositorio local...
echo [1/4] git pull... >> "%LOG%"
git pull --rebase --autostash origin main >> "%LOG%" 2>&1

echo [2/4] Ejecutando scrapers por categoria (Core)...
for %%F in (scraper_ref.py scraper_wm.py scraper_home_care.py scraper_kitchen.py scraper_personal_care.py scraper_tv.py scraper_audio.py scraper_gaming.py) do (
  if exist "%%F" (
    echo --- Ejecutando %%F ---
    echo --- Ejecutando %%F --- >> "%LOG%"
    python "%%F" >> "%LOG%" 2>&1
    if errorlevel 1 (
      echo [ADVERTENCIA] %%F termino con error >> "%LOG%"
    )
  )
)

echo [3/4] Ejecutando scrapers Pro (Easy + Homecenter)...
if exist "scraper_homecenter_easy.py" (
  echo --- Ejecutando scraper_homecenter_easy.py ---
  echo --- Ejecutando scraper_homecenter_easy.py --- >> "%LOG%"
  python scraper_homecenter_easy.py >> "%LOG%" 2>&1
  if errorlevel 1 (
    echo [ADVERTENCIA] scraper_homecenter_easy.py termino con error >> "%LOG%"
  )
)
rem MELI pausado temporalmente por bloqueo CAPTCHA/403
rem if exist "scraper_meli.py" python scraper_meli.py >> "%LOG%" 2>&1

echo [4/4] Subiendo cambios a GitHub...
git add historico_*.csv data_dashboard*.json >> "%LOG%" 2>&1
git diff --staged --quiet
if %errorlevel% equ 0 (
  echo Sin cambios nuevos para subir.
  echo Sin cambios nuevos para subir. >> "%LOG%"
  goto :fin
)

git commit -m "Actualizacion local diaria por categoria + Pro [skip ci]" >> "%LOG%" 2>&1
git pull --rebase --autostash -X theirs origin main >> "%LOG%" 2>&1
git push origin main >> "%LOG%" 2>&1
if errorlevel 1 (
  echo [ERROR] Fallo el git push >> "%LOG%"
  echo [ERROR] Fallo el git push. Revisa %LOG%
  exit /b 1
)

:fin
echo [%date% %time%] Proceso finalizado. >> "%LOG%"
echo Proceso finalizado. Log guardado en: %LOG%
exit /b 0
