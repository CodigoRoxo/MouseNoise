# Compila as ferramentas/exemplos C++ com MSVC (Windows). Em Linux/macOS use CMake ou:
#   g++ -std=c++17 -O2 -Iinclude tools/dump_path.cpp -o build/dump_path
$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
$vswhere = "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe"
$vs = if (Test-Path $vswhere) { & $vswhere -latest -property installationPath } else { "C:\Program Files\Microsoft Visual Studio\2022\Community" }
$vcvars = Join-Path $vs "VC\Auxiliary\Build\vcvars64.bat"
New-Item -ItemType Directory -Force "$root\build" | Out-Null
foreach ($src in @("tools\dump_path.cpp", "examples\demo.cpp", "tests\test_mouse.cpp", "tests\test_backend.cpp")) {
    $name = [IO.Path]::GetFileNameWithoutExtension($src)
    cmd /c "`"$vcvars`" >nul 2>nul && cl /nologo /std:c++17 /O2 /EHsc /fp:precise /I`"$root\include`" `"$root\$src`" /Fe`"$root\build\$name.exe`" /Fo`"$root\build\\`""
    if ($LASTEXITCODE -ne 0) { throw "falha ao compilar $src" }
}
