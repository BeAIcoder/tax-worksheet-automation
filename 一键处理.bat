@echo off
chcp 65001 >nul
title 税金底稿自动化处理 - 一键执行
color 0A

echo ════════════════════════════════════════════════════
echo   示例商业管理有限公司 - 税金底稿自动化处理
echo   v2.0 零硬编码泛用版
echo ════════════════════════════════════════════════════
echo.

REM 切换到自动化工具目录
cd /d "%~dp0"

REM 显示用法
if "%1"=="" (
    echo 📋 用法:
    echo   一键处理.bat 08        ← 处理08月目录
    echo   一键处理.bat 08 --calc ← 仅计算税费
    echo   一键处理.bat 08 --all  ← 全流程（默认）
    echo   一键处理.bat test      ← 运行测试
    echo   一键处理.bat gui       ← 启动GUI
    echo.
    echo 📁 可用月份: 01 02 03 04 05 06 07 08
    echo.
    set /p month="请输入月份（如08）或命令: "
    if "%month%"=="" exit /b 0
    set arg=%month%
) else (
    set arg=%1
)

REM 处理命令
if "%arg%"=="test" (
    echo 🧪 运行测试套件...
    python run_all_tests.py
    pause
    exit /b 0
)

if "%arg%"=="gui" (
    echo 🖥️ 启动GUI...
    python gui_app_ultimate.py
    pause
    exit /b 0
)

REM 默认全流程处理
set action=--all
if not "%2"=="" set action=%2

REM 构建月份目录路径
set month_dir=..\%arg%

echo 📁 月份目录: %month_dir%
echo 🚀 执行命令: python main.py --month-dir %month_dir% %action%
echo.

python main.py --month-dir "%month_dir%" %action%

echo.
echo ════════════════════════════════════════════════════
if %errorlevel%==0 (
    echo ✅ 处理完成！
) else (
    echo ❌ 处理失败，请查看上方错误信息
)
echo ════════════════════════════════════════════════════
pause
