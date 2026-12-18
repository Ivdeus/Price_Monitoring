@echo off
cd /d "C:\Users\ivdeu\Price_Monitoring"

echo [1/4] Actualizando repositorio local...
git pull --rebase --autostash origin main

echo [2/4] Ejecutando scrapers por categoria (Core)...
for %%F in (scraper_ref.py scraper_wm.py scraper_home_care.py scraper_kitchen.py scraper_personal_care.py scraper_tv.py scraper_audio.py) do (
  if exist "%%F" (
    echo --- Ejecutando %%F ---
    python "%%F"
  )
)

echo [3/4] Ejecutando scrapers Pro (Easy + Homecenter)...
if exist "scraper_homecenter_easy.py" python scraper_homecenter_easy.py
rem MELI pausado temporalmente por bloqueo CAPTCHA/403
rem if exist "scraper_meli.py" python scraper_meli.py

echo [4/4] Subiendo cambios a GitHub...
git add historico_*.csv data_dashboard*.json
git diff --staged --quiet && (
  echo Sin cambios nuevos para subir.
  goto :fin
)
git commit -m "Actualizacion local diaria por categoria + Pro [skip ci]"
git pull --rebase --autostash -X theirs origin main
git push origin main

:fin
echo Proceso finalizado.
