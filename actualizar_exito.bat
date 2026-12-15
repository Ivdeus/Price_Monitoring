@echo off
cd /d "C:\Users\ivdeu\Price_Monitoring"

echo [1/5] Ejecutando scraper de Neveras (REF)...
python scraper_ref.py > log_exito.txt 2>&1

echo [2/5] Ejecutando scraper de Lavadoras (WM)...
python scraper_wm.py >> log_exito.txt 2>&1

echo [3/5] Ejecutando scraper de TV & Audio (TV)...
python scraper_tv.py >> log_exito.txt 2>&1

echo [4/5] Sincronizando cambios remotos (GitHub Actions)...
git add scraper_ref.py scraper_wm.py scraper_tv.py index.html historico_neveras.csv data_dashboard.json historico_lavadoras.csv data_dashboard_wm.json historico_tv.csv data_dashboard_tv.json actualizar_exito.bat
git commit -m "Actualizacion local REF+WM+TV" >> log_exito.txt 2>&1
git pull origin main -X ours --no-edit >> log_exito.txt 2>&1

echo [5/5] Subiendo precios actualizados a GitHub...
git push origin main >> log_exito.txt 2>&1

echo Listo! Revisa log_exito.txt si necesitas ver el detalle.
pause
