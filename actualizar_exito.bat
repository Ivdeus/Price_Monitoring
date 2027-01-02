@echo off
setlocal EnableExtensions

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
set "FAILED_COUNT=0"

echo Python activo: >> "%LOG%"
where python >> "%LOG%" 2>&1

echo [1/5] Verificando estado de Git y actualizando repositorio local...
echo [1/5] Verificando estado de Git... >> "%LOG%"

if exist ".git\rebase-merge" goto :git_en_progreso
if exist ".git\rebase-apply" goto :git_en_progreso
if exist ".git\MERGE_HEAD" goto :git_en_progreso

git diff --quiet >> "%LOG%" 2>&1
if errorlevel 1 (
  echo [ERROR] Hay cambios locales sin guardar en archivos rastreados. Revisa git status.
  echo [ERROR] Hay cambios locales sin guardar en archivos rastreados. Abortando. >> "%LOG%"
  exit /b 1
)

git diff --staged --quiet >> "%LOG%" 2>&1
if errorlevel 1 (
  echo [ERROR] Hay cambios preparados ^(staged^) sin commit. Revisa git status.
  echo [ERROR] Hay cambios preparados ^(staged^) sin commit. Abortando. >> "%LOG%"
  exit /b 1
)

git config pull.rebase true >> "%LOG%" 2>&1
git config rebase.autoStash false >> "%LOG%" 2>&1

git pull --rebase origin main >> "%LOG%" 2>&1
if errorlevel 1 (
  echo [ERROR] Fallo git pull --rebase inicial. Abortando rebase para proteger los datos.
  echo [ERROR] Fallo git pull --rebase inicial. Abortando rebase. >> "%LOG%"
  if exist ".git\rebase-merge" git rebase --abort >> "%LOG%" 2>&1
  if exist ".git\rebase-apply" git rebase --abort >> "%LOG%" 2>&1
  exit /b 1
)

call :validar_datos
if errorlevel 1 (
  echo [ERROR] Los archivos CSV/JSON ya vienen con errores antes de correr scrapers. Abortando.
  echo [ERROR] Validacion inicial fallida. Abortando. >> "%LOG%"
  exit /b 1
)

if exist "%TEMP%\exito_pw_state" rmdir /s /q "%TEMP%\exito_pw_state"

echo [2/5] Ejecutando scrapers por categoria ^(Core^)...
for %%F in (scraper_ref.py scraper_wm.py scraper_home_care.py scraper_kitchen.py scraper_personal_care.py scraper_tv.py scraper_audio.py scraper_gaming.py) do call :run_scraper "%%F"

echo [3/5] Ejecutando scrapers Pro ^(Easy + Homecenter^)...
call :run_scraper "scraper_homecenter_easy.py"

rem MELI pausado temporalmente por bloqueo CAPTCHA/403
rem if exist "scraper_meli.py" python scraper_meli.py >> "%LOG%" 2>&1

echo [4/5] Validando integridad de CSV y JSON...
call :validar_datos
if errorlevel 1 (
  echo [ERROR] Fallo la validacion de CSV/JSON tras el scraping. NO se subira nada a GitHub.
  echo [ERROR] Validacion post-scraping fallida. Commit cancelado. >> "%LOG%"
  exit /b 1
)

echo [5/5] Subiendo cambios a GitHub...
git add -- historico_*.csv data_dashboard*.json ":!*.backup.csv" >> "%LOG%" 2>&1
if errorlevel 1 (
  echo [ADVERTENCIA] git add fallo en el primer intento. Reintentando en 5s...
  echo [ADVERTENCIA] git add fallo en el primer intento. Reintentando en 5s... >> "%LOG%"
  ping -n 6 127.0.0.1 >nul
  git add -- historico_*.csv data_dashboard*.json ":!*.backup.csv" >> "%LOG%" 2>&1
  if errorlevel 1 (
    echo [ERROR] Fallo git add. Revisa %LOG%
    echo [ERROR] Fallo git add. >> "%LOG%"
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
  echo [ERROR] Fallo git commit. >> "%LOG%"
  exit /b 1
)

git pull --rebase origin main >> "%LOG%" 2>&1
if errorlevel 1 (
  echo [ERROR] Conflicto al sincronizar con origin/main. Se aborto el rebase; tu commit local quedo intacto.
  echo [ERROR] Conflicto en git pull --rebase final. Abortando rebase. >> "%LOG%"
  if exist ".git\rebase-merge" git rebase --abort >> "%LOG%" 2>&1
  if exist ".git\rebase-apply" git rebase --abort >> "%LOG%" 2>&1
  exit /b 1
)

call :validar_datos
if errorlevel 1 (
  echo [ERROR] Validacion fallida tras git pull --rebase. NO se hara push.
  echo [ERROR] Validacion post-rebase fallida. Push cancelado. >> "%LOG%"
  exit /b 1
)

git push origin main >> "%LOG%" 2>&1
if errorlevel 1 (
  echo [ERROR] Fallo el git push. Revisa %LOG%
  echo [ERROR] Fallo el git push. >> "%LOG%"
  exit /b 1
)

:fin
echo [%date% %time%] Proceso finalizado. Scrapers con error: %FAILED_COUNT% >> "%LOG%"
echo Proceso finalizado. Scrapers con error: %FAILED_COUNT%. Log guardado en: %LOG%
exit /b 0

:git_en_progreso
echo [ERROR] Hay un rebase o merge pendiente en .git. Resuelvelo antes de ejecutar este script.
echo [ERROR] Rebase o merge pendiente en .git. Abortando. >> "%LOG%"
exit /b 1

:run_scraper
if not exist "%~1" exit /b 0
echo --- Ejecutando %~1 ---
echo --- Ejecutando %~1 --- >> "%LOG%"
python "%~1" >> "%LOG%" 2>&1
if errorlevel 1 (
  set /a FAILED_COUNT+=1
  echo [ADVERTENCIA] %~1 termino con error
  echo [ADVERTENCIA] %~1 termino con error >> "%LOG%"
)
exit /b 0

:validar_datos
if exist "validate_data.py" (
  python validate_data.py >> "%LOG%" 2>&1
  if errorlevel 1 (
    echo [ERROR] validate_data.py reporto errores.
    exit /b 1
  )
)
python -c "import glob,json,sys; csvs=[f for f in sorted(glob.glob('historico_*.csv')) if '.backup.' not in f.lower()]; jsons=sorted(glob.glob('data_dashboard*.json')); bad=[f+':conflicto' for f in csvs+jsons if any(l.lstrip().startswith(('<<<<<<<','=======','>>>>>>>')) for l in open(f,encoding='utf-8-sig',errors='replace'))]; bad+=[f+':sin_col_fecha' for f in csvs if 'fecha' not in [c.strip().lower() for c in open(f,encoding='utf-8-sig',errors='replace').readline().split(',')]]; [json.load(open(f,encoding='utf-8-sig')) for f in jsons]; print('ERRORES:', bad) if bad else print('VALIDACION_OK:', len(csvs), 'CSV,', len(jsons), 'JSON'); sys.exit(1 if bad else 0)" >> "%LOG%" 2>&1
if errorlevel 1 exit /b 1
exit /b 0
