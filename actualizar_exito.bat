@echo off
cd /d "C:\Users\ivdeu\Price_Monitoring"

echo [1/7] Ejecutando scraper de Neveras (REF)... > log_exito.txt
python scraper_ref.py >> log_exito.txt 2>&1

echo [2/7] Ejecutando scraper de Lavadoras (WM)... >> log_exito.txt
python scraper_wm.py >> log_exito.txt 2>&1

echo [3/7] Ejecutando scraper de TV... >> log_exito.txt
python scraper_tv.py >> log_exito.txt 2>&1

echo [4/7] Ejecutando scraper de Audio (AUDIO)... >> log_exito.txt
python scraper_audio.py >> log_exito.txt 2>&1

echo [5/7] Ejecutando scraper de Small Appliances (SA)... >> log_exito.txt
if exist "scraper_sa.py" (
    python scraper_sa.py >> log_exito.txt 2>&1
) else (
    echo [SA] scraper_sa.py no existe aun, se omite este paso. >> log_exito.txt
)

echo [6/7] Sincronizando con remoto y preparando commit... >> log_exito.txt
git pull --rebase origin main >> log_exito.txt 2>&1
git add scraper_ref.py scraper_wm.py scraper_tv.py scraper_audio.py index.html actualizar_exito.bat .github/workflows/daily_scrape.yml historico_neveras.csv data_dashboard.json historico_lavadoras.csv data_dashboard_wm.json historico_tv.csv data_dashboard_tv.json historico_audio.csv data_dashboard_audio.json >> log_exito.txt 2>&1
if exist "scraper_sa.py" git add scraper_sa.py >> log_exito.txt 2>&1
if exist "historico_sa.csv" git add historico_sa.csv >> log_exito.txt 2>&1
if exist "data_dashboard_sa.json" git add data_dashboard_sa.json >> log_exito.txt 2>&1

git diff --cached --quiet
if errorlevel 1 (
    git commit -m "Actualizacion local REF+WM+TV+AUDIO+SA" >> log_exito.txt 2>&1
) else (
    echo Sin cambios staged para commit. >> log_exito.txt
)

echo [7/7] Subiendo precios actualizados a GitHub... >> log_exito.txt
git push origin main >> log_exito.txt 2>&1

echo Listo! Revisa log_exito.txt si necesitas ver el detalle.
