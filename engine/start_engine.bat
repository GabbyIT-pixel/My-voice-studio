@echo off
REM MyVoice Studio + free AI engine (ACE-Step 1.5) on your own Windows PC.
REM Needs an NVIDIA graphics card with 4 GB+ memory and Git for Windows.
REM First start downloads the AI model (several GB), later starts are quick.
setlocal
cd /d "%~dp0"
set "PATH=%USERPROFILE%\.local\bin;%PATH%"

where git >nul 2>nul || (echo Please install Git from https://git-scm.com/download/win and run this again. & pause & exit /b 1)
where uv >nul 2>nul || powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"

if not exist ACE-Step-1.5 (
  echo Downloading the ACE-Step 1.5 AI engine...
  git clone --depth 1 https://github.com/ace-step/ACE-Step-1.5.git
)
pushd ACE-Step-1.5
uv sync || (echo Installing the AI engine failed. See the messages above. & pause & exit /b 1)
set MYVOICE_GPU_GB=0
for /f "tokens=1" %%a in ('nvidia-smi --query-gpu^=memory.total --format^=csv^,noheader^,nounits 2^>nul') do set /a MYVOICE_GPU_GB=%%a/1024
echo GPU memory: %MYVOICE_GPU_GB% GB  (16 GB or more unlocks the XL Maximum quality models)
set ACESTEP_ON_DEMAND_MODEL_LOAD=true
echo Starting the AI engine in a separate window...
start "MyVoice AI engine" /min cmd /c "uv run acestep-api --host 127.0.0.1 --port 8001 > ..\ace-step.log 2>&1"
popd

uv venv .venv >nul 2>nul
uv pip install --python .venv\Scripts\python.exe -r requirements.txt
start "" http://localhost:8000
.venv\Scripts\python.exe myvoice_server.py
pause
