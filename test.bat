@echo off
setlocal

echo #################################################
echo #  Multiagentes - Suite de Testes              #
echo #################################################
echo.

echo [1/1] Rodando pytest com cobertura...
cd /d %~dp0backend
uv run pytest --tb=short --cov=. --cov-report=term-missing
echo.
if %errorlevel% == 0 (
    echo  Todos os testes passaram.
) else (
    echo  Atencao: ha testes com erro. Verifique os logs acima.
)
echo.
pause
