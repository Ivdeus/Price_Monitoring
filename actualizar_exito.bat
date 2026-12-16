@echo off
cd /d "C:\Users\ivdeu\Price_Monitoring"

echo [1/7] Ejecutando scrapers Tier A (REF, WM, TV)... > log_exito.txt
python scraper_ref.py >> log_exito.txt 2>&1
python scraper_wm.py >> log_exito.txt 2>&1
python scraper_tv.py >> log_exito.txt 2>&1

echo [2/7] Ejecutando scraper AUDIO... >> log_exito.txt
python scraper_audio.py >> log_exito.txt 2>&1

echo [3/7] Ejecutando scraper HOME CARE... >> log_exito.txt
if exist "scraper_home_care.py" (
    python scraper_home_care.py >> log_exito.txt 2>&1
) else (
    echo [HOME_CARE] scraper_home_care.py no existe aun. >> log_exito.txt
)

echo [4/7] Ejecutando scraper KITCHEN... >> log_exito.txt
if exist "scraper_kitchen.py" (
    python scraper_kitchen.py >> log_exito.txt 2>&1
) else (
    echo [KITCHEN] scraper_kitchen.py no existe aun. >> log_exito.txt
)

echo [5/7] Ejecutando scraper PERSONAL CARE... >> log_exito.txt
if exist "scraper_personal_care.py" (
    python scraper_personal_care.py >> log_exito.txt 2>&1
) else (
    echo [PERSONAL_CARE] scraper_personal_care.py no existe aun. >> log_exito.txt
)

echo [6/7] Sincronizando con remoto y preparando commit... >> log_exito.txt
git pull --rebase origin main >> log_exito.txt 2>&1
git add scraper_ref.py scraper_wm.py scraper_tv.py scraper_audio.py index.html actualizar_exito.bat .github/workflows/daily_scrape.yml historico_neveras.csv data_dashboard.json historico_lavadoras.csv data_dashboard_wm.json historico_tv.csv data_dashboard_tv.json historico_audio.csv data_dashboard_audio.json >> log_exito.txt 2>&1
for %%F in (scraper_home_care.py historico_home_care.csv data_dashboard_home_care.json scraper_kitchen.py historico_kitchen.csv data_dashboard_kitchen.json scraper_personal_care.py historico_personal_care.csv data_dashboard_personal_care.json) do (
    if exist "%%F" git add "%%F" >> log_exito.txt 2>&1
)

git diff --cached --quiet
if errorlevel 1 (
    git commit -m "Actualizacion local Tier A + Home Care + Kitchen + Audio + Personal Care" >> log_exito.txt 2>&1
) else (
    echo Sin cambios staged para commit. >> log_exito.txt
)

echo [7/7] Subiendo precios actualizados a GitHub... >> log_exito.txt
git push origin main >> log_exito.txt 2>&1

echo Listo! Revisa log_exito.txt si necesitas ver el detalle.
