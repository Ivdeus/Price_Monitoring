@echo off
cd /d "C:\Users\ivdeu\Price_Monitoring"

echo [1/4] Ejecutando scraper de Neveras (REF)...
python scraper_ref.py > log_exito.txt 2>&1

echo [2/4] Ejecutando scraper de Lavadoras (WM)...
python scraper_wm.py >> log_exito.txt 2>&1

echo [3/4] Sincronizando cambios remotos (GitHub Actions)...
git add scraper_ref.py scraper_wm.py index.html historico_neveras.csv data_dashboard.json historico_lavadoras.csv data_dashboard_wm.json actualizar_exito.bat
git commit -m "Actualizacion manual local REF y WM" >> log_exito.txt 2>&1
git pull origin main -X ours --no-edit >> log_exito.txt 2>&1

echo [4/4] Subiendo precios actualizados a GitHub...
git push origin main >> log_exito.txt 2>&1

echo Listo! Revisa log_exito.txt si necesitas ver el detalle.
pause
