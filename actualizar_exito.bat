@echo off
setlocal

cd /d "C:\Users\ivdeu\Price_Monitoring" || (
  echo [ERROR] No existe la carpeta C:\Users\ivdeu\Price_Monitoring
  exit /b 1
)

set "LOG=C:\Users\ivdeu\Price_Monitoring\log_actualizacion.txt"
echo ================================================== >> "%LOG%"
if errorlevel 1 (
  echo [ERROR] No se pudo escribir en "%LOG%"
  exit /b 1
)
echo [%date% %time%] INICIO DE ACTUALIZACION >> "%LOG%"

if exist "C:\Users\ivdeu\anaconda3\Scripts\activate.bat" (
  call "C:\Users\ivdeu\anaconda3\Scripts\activate.bat" base >> "%LOG%" 2>&1
) else if exist "C:\ProgramData\anaconda3\Scripts\activate.bat" (
  call "C:\ProgramData\anaconda3\Scripts\activate.bat" base >> "%LOG%" 2>&1
)

set "SKIP_EXITO=0"
set "EXITO_PROXY_URL="
set "PYTHONIOENCODING=utf-8"
set "PYTHONUNBUFFERED=1"

echo Python activo: >> "%LOG%"
where python >> "%LOG%" 2>&1

echo [1/4] Actualizando repositorio local...
echo [1/4] git pull... >> "%LOG%"
git pull --rebase --autostash origin main >> "%LOG%" 2>&1

if exist "%TEMP%\exito_pw_state" rmdir /s /q "%TEMP%\exito_pw_state"

echo [2/4] Ejecutando scrapers por categoria (Core)...
for %%F in (scraper_ref.py scraper_wm.py scraper_home_care.py scraper_kitchen.py scraper_personal_care.py scraper_tv.py scraper_audio.py scraper_gaming.py) do (
  if exist "%%F" (
    echo --- Ejecutando %%F ---
    echo --- Ejecutando %%F --- >> "%LOG%"
    python "%%F" >> "%LOG%" 2>&1
    if errorlevel 1 (
      echo [ADVERTENCIA] %%F termino con error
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
    echo [ADVERTENCIA] scraper_homecenter_easy.py termino con error
    echo [ADVERTENCIA] scraper_homecenter_easy.py termino con error >> "%LOG%"
  )
)
rem MELI pausado temporalmente por bloqueo CAPTCHA/403
rem if exist "scraper_meli.py" python scraper_meli.py >> "%LOG%" 2>&1

echo [4/4] Subiendo cambios a GitHub...
git add historico_*.csv data_dashboard*.json >> "%LOG%" 2>&1
if errorlevel 1 (
  echo [ADVERTENCIA] git add fallo en el primer intento. Reintentando en 5s...
  echo [ADVERTENCIA] git add fallo en el primer intento. Reintentando en 5s... >> "%LOG%"
  ping -n 6 127.0.0.1 >nul
  git add historico_*.csv data_dashboard*.json >> "%LOG%" 2>&1
  if errorlevel 1 (
    echo [ERROR] Fallo git add. Revisa %LOG%
    echo [ERROR] Fallo git add >> "%LOG%"
    exit /b 1
  )
)

git diff --staged --quiet
if not errorlevel 1 (
  echo Sin cambios nuevos para subir.
  echo Sin cambios nuevos para subir. >> "%LOG%"
  goto :fin
)

git commit -m "Actualizacion local diaria por categoria + Pro" >> "%LOG%" 2>&1
if errorlevel 1 (
  echo [ERROR] Fallo git commit. Revisa %LOG%
  echo [ERROR] Fallo git commit >> "%LOG%"
  exit /b 1
)

git pull --rebase --autostash -X theirs origin main >> "%LOG%" 2>&1
if errorlevel 1 (
  echo [ERROR] Fallo git pull --rebase. Revisa %LOG%
  echo [ERROR] Fallo git pull --rebase >> "%LOG%"
  exit /b 1
)

git push origin main >> "%LOG%" 2>&1
if errorlevel 1 (
  echo [ERROR] Fallo el git push. Revisa %LOG%
  echo [ERROR] Fallo el git push >> "%LOG%"
  exit /b 1
)

:fin
echo [%date% %time%] Proceso finalizado. >> "%LOG%"
echo Proceso finalizado. Log guardado en: %LOG%
exit /b 0
