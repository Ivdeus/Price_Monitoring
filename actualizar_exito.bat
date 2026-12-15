@echo off
cd /d "C:\Users\ivdeu\Price_Monitoring"

echo [%date% %time%] Iniciando sincronizacion local Exito (REF y WM)... > log_exito.txt
timeout /t 15 /nobreak > nul

git pull --rebase --autostash origin main >> log_exito.txt 2>&1
python scraper_ref.py >> log_exito.txt 2>&1
python scraper_wm.py >> log_exito.txt 2>&1

git add historico_neveras.csv data_dashboard.json historico_lavadoras.csv data_dashboard_wm.json >> log_exito.txt 2>&1
git commit -m "Sync local Exito REF+WM %date%" >> log_exito.txt 2>&1
git pull --rebase --autostash origin main >> log_exito.txt 2>&1
git push origin main >> log_exito.txt 2>&1

echo [%date% %time%] Proceso finalizado. >> log_exito.txt