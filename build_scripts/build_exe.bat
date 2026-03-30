@echo off
chcp 65001
title 智能切镜工具 v3.1 - 工业级重构版打包程序

:: 【高可移植性魔法】无论脚本被放哪，自动将工作目录切换到“项目根目录”
cd /d "%~dp0.."

echo ===================================================
echo   🚀 开始构建 [智能视频切镜工具 v3.1]
echo ===================================================
echo.
echo 🧹 阶段 1/4: 清理旧战场缓存...
if exist "build" ( rmdir /s /q "build" )
if exist "dist" ( rmdir /s /q "dist" )
if exist "banben1.spec" ( del /f /q "banben1.spec" )
echo.
echo ⚙️ 阶段 2/4: 呼叫无菌舱执行 auto_build.py...
:: 【更新】使用纯净无菌舱的 python 执行打包
.venv_clean\Scripts\python.exe build_scripts\auto_build.py
if %errorlevel% neq 0 (
    echo.
    echo ❌ 致命错误：打包外壳失败！
    pause
    exit /b %errorlevel%
)
echo.
echo 📦 阶段 3/4: 注入外部资产与 AI 核心装甲...
set INTERNAL_DIR=dist\banben1\_internal
set ASSETS_DIR=dist\banben1\assets

echo   -[3.1] 重塑外部资产目录 (assets)...
mkdir "%ASSETS_DIR%" 2>nul
copy /Y assets\ffmpeg.exe "%ASSETS_DIR%\" >nul
xcopy "assets\TransNetV2" "%ASSETS_DIR%\TransNetV2\" /E /I /Y /Q >nul

echo   -[3.2] 降维打击：物理注入极难打包的 AI 核心与底层算力组件...
:: 将已经验证100%完美的无菌舱里的 AI 组件，强行覆盖到打包成品中，弥补打包器的漏抓缺陷
xcopy ".venv_clean\Lib\site-packages\tensorflow" "%INTERNAL_DIR%\tensorflow\" /E /I /Y /Q >nul
xcopy ".venv_clean\Lib\site-packages\keras" "%INTERNAL_DIR%\keras\" /E /I /Y /Q >nul
xcopy ".venv_clean\Lib\site-packages\numpy" "%INTERNAL_DIR%\numpy\" /E /I /Y /Q >nul
xcopy ".venv_clean\Lib\site-packages\cv2" "%INTERNAL_DIR%\cv2\" /E /I /Y /Q >nul
xcopy ".venv_clean\Lib\site-packages\google" "%INTERNAL_DIR%\google\" /E /I /Y /Q >nul
xcopy ".venv_clean\Lib\site-packages\ml_dtypes" "%INTERNAL_DIR%\ml_dtypes\" /E /I /Y /Q >nul
echo.
echo 🎉 阶段 4/4: 全部流程完美收官！
echo ===================================================
echo ✅ 软件成品已生成在: dist\banben1
echo ✅ 请将 dist\banben1 整个文件夹打包发送，即可在任何电脑运行！
echo ===================================================
pause