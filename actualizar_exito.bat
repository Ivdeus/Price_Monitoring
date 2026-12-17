@echo off
cd /d "C:\Users\ivdeu\Price_Monitoring"

echo [1/4] Actualizando repositorio local...
git pull --no-rebase origin main

echo [2/4] Ejecutando scrapers por categoria (Core)...
for %%F in (scraper_ref.py scraper_wm.py scraper_home_care.py scraper_kitchen.py scraper_personal_care.py scraper_tv.py scraper_audio.py) do (
  if exist "%%F" (
    echo --- Ejecutando %%F ---
    python "%%F"
  )
)

echo [3/4] Ejecutando scrapers Pro (Easy + Homecenter + Mercado Libre)...
if exist "scraper_homecenter_easy.py" python scraper_homecenter_easy.py
if exist "scraper_meli.py" python scraper_meli.py

echo [4/4] Subiendo cambios a GitHub...
git add historico_*.csv data_dashboard*.json
git commit -m "Actualizacion local diaria por categoria + Pro [skip ci]"
git pull --no-rebase origin main
git push origin main

echo Proceso finalizado.
