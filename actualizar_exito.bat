@echo off
setlocal

cd /d "C:\Users\ivdeu\Price_Monitoring" || exit /b 1

set "LOG_FILE=C:\Users\ivdeu\Price_Monitoring\log_actualizacion.txt"
echo. >> "%LOG_FILE%"
echo ================================================== >> "%LOG_FILE%"
echo Inicio actualizacion local Exito: %date% %time% >> "%LOG_FILE%"
echo ================================================== >> "%LOG_FILE%"

if exist "C:\Users\ivdeu\anaconda3\Scripts\activate.bat" (
    call "C:\Users\ivdeu\anaconda3\Scripts\activate.bat" >> "%LOG_FILE%" 2>&1
) else if exist "C:\ProgramData\anaconda3\Scripts\activate.bat" (
    call "C:\ProgramData\anaconda3\Scripts\activate.bat" >> "%LOG_FILE%" 2>&1
)

set "SKIP_EXITO=0"
set "EXITO_PROXY_URL="
set "PYTHONIOENCODING=utf-8"
set "PYTHONUNBUFFERED=1"

echo Python activo: >> "%LOG_FILE%"
where python >> "%LOG_FILE%" 2>&1

echo [1/4] Sincronizando con GitHub... >> "%LOG_FILE%"
git pull --rebase --autostash origin main >> "%LOG_FILE%" 2>&1

echo [2/4] Ejecutando los 8 scrapers locales con Playwright visible... >> "%LOG_FILE%"
for %%s in (scraper_ref.py scraper_wm.py scraper_home_care.py scraper_kitchen.py scraper_personal_care.py scraper_tv.py scraper_audio.py scraper_gaming.py) do (
    echo --- Ejecutando %%s --- >> "%LOG_FILE%"
    python "%%s" >> "%LOG_FILE%" 2>&1
)

echo [3/4] Guardando CSV y JSON... >> "%LOG_FILE%"
git add historico_*.csv data_dashboard*.json >> "%LOG_FILE%" 2>&1
git diff --staged --quiet
if errorlevel 1 (
    git commit -m "Actualizacion automatica local Exito" >> "%LOG_FILE%" 2>&1
    git pull --rebase --autostash origin main >> "%LOG_FILE%" 2>&1
    echo [4/4] Subiendo cambios a GitHub... >> "%LOG_FILE%"
    git push origin main >> "%LOG_FILE%" 2>&1
) else (
    echo [4/4] No hubo cambios nuevos para subir. >> "%LOG_FILE%"
)

echo Fin actualizacion local Exito: %date% %time% >> "%LOG_FILE%"
endlocal
