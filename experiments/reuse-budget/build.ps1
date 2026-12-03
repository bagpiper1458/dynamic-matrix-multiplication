param([string]$Compiler = '.tools/zig-windows-x86_64-0.13.0/zig.exe')
$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
Push-Location $repo
try {
    $env:ZIG_GLOBAL_CACHE_DIR = Join-Path $repo '.tools/zig-cache'
    $dest = 'build/reuse-budget'
    New-Item -ItemType Directory -Force -Path $dest | Out-Null
    $flags = @('-std=c++17','-O3','-Wall','-Wextra','-Wpedantic','-fno-lto')
    & $Compiler c++ @flags -fstack-usage -Xclang -stack-usage-file -Xclang "$dest/kernels.su" -c experiments/reuse-budget/kernels.cpp -o "$dest/kernels.obj"
    if ($LASTEXITCODE -ne 0) { throw 'Kernel compilation failed' }
    foreach ($name in @('compare','memory')) {
        & $Compiler c++ @flags "experiments/reuse-budget/$name.cpp" "$dest/kernels.obj" -o "$dest/reuse_$name.exe"
        if ($LASTEXITCODE -ne 0) { throw "Compilation failed: $name" }
    }
    & $Compiler c++ @flags experiments/shared-gh/test.cpp -o "$dest/shared_gh_test.exe"
    if ($LASTEXITCODE -ne 0) { throw 'Correctness test compilation failed' }
    & $Compiler c++ @flags -S experiments/reuse-budget/kernels.cpp -o "$dest/kernels.s"
    if ($LASTEXITCODE -ne 0) { throw 'Assembly generation failed' }
    if (!(Test-Path "$dest/kernels.su")) { throw 'Compiler did not emit the stack usage file' }
    Write-Output 'Built reuse benchmark, heap audit, correctness tests and stack evidence.'
} finally { Pop-Location }
