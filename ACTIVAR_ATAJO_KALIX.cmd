@echo off
cd /d "%~dp0"
echo Desactivando detector de aplausos y activando atajo global Ctrl+Shift+Alt+K...
"%~dp0venv\Scripts\python.exe" "%~dp0kalix_arranque.py" --activar-atajo
if errorlevel 1 (
    echo No se pudo activar el atajo global.
    pause
    exit /b 1
)
timeout /t 1 /nobreak >nul
"%~dp0venv\Scripts\python.exe" "%~dp0kalix_arranque.py" --estado-atajo
if errorlevel 1 (
    echo AVISO: Ctrl+Shift+Alt+K ya esta ocupado por otro script o acceso directo en tu PC.
    echo Si ya tienes un script/acceso directo con Ctrl+Shift+Alt+K, apuntalo a ALTERNAR_KALIX.cmd
    echo o quitalo y vuelve a ejecutar este archivo.
    pause
    exit /b 0
)
echo Listo: aplausos desactivados y Ctrl+Shift+Alt+K activo en segundo plano.
echo Pulsa Ctrl+Shift+Alt+K para abrir Kalix con animacion y otra vez para cerrarlo con animacion.
pause
