# check.ps1 — 一键体检：测试 + 语法 + 静态检查（缺 ruff 时自动跳过）
# 位置：docs/harness/check.ps1。在项目根执行：powershell -File docs/harness/check.ps1
$ErrorActionPreference = "Stop"

# 脚本位于 docs/harness/check.ps1，需向上退三层（文件 -> harness -> docs -> 仓库根）
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$root = Split-Path -Parent (Split-Path -Parent $scriptDir)
Set-Location $root

function Invoke-QuietNative {
    param(
        [Parameter(Mandatory = $true)][string]$FilePath,
        [string[]]$Arguments = @()
    )
    $prev = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $output = & $FilePath @Arguments 2>&1
        $code = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $prev
    }
    return @{ ExitCode = $code; Output = $output }
}

function Test-PythonTempWritable {
    param([Parameter(Mandatory = $true)][string]$PythonPath)
    $res = Invoke-QuietNative -FilePath $PythonPath -Arguments @(
        "-c", "import tempfile; tempfile.TemporaryFile().close()"
    )
    return ($res.ExitCode -eq 0)
}

function Resolve-VenvPython {
    param(
        [Parameter(Mandatory = $true)][string]$VenvDir,
        [Parameter(Mandatory = $true)][string]$SourceLabel
    )
    $candidate = Join-Path $VenvDir "Scripts\python.exe"
    if (-not (Test-Path $candidate)) {
        return $null
    }
    if (Test-PythonTempWritable -PythonPath $candidate) {
        return @{
            Python          = $candidate
            ExtraPythonPath = $null
            Source          = $SourceLabel
        }
    }

    # 共享工作树 .venv 在 Windows 上可能带有低完整性标签导致无法写临时目录；
    # 若其 pyvenv.cfg 指向的基础解释器可写，则借用同一套 site-packages 继续运行。
    $cfgPath = Join-Path $VenvDir "pyvenv.cfg"
    $sitePackages = Join-Path $VenvDir "Lib\site-packages"
    if ((Test-Path $cfgPath) -and (Test-Path $sitePackages)) {
        $homeLine = Get-Content $cfgPath | Where-Object { $_ -match '^\s*home\s*=' } | Select-Object -First 1
        if ($homeLine) {
            $homeDir = ($homeLine -split '=', 2)[1].Trim()
            $basePy = Join-Path $homeDir "python.exe"
            if ((Test-Path $basePy) -and (Test-PythonTempWritable -PythonPath $basePy)) {
                return @{
                    Python          = $basePy
                    ExtraPythonPath = $sitePackages
                    Source          = "$SourceLabel (base python + site-packages)"
                }
            }
        }
    }

    return @{
        Python          = $candidate
        ExtraPythonPath = $null
        Source          = $SourceLabel
    }
}

function Resolve-RepoPython {
    param([Parameter(Mandatory = $true)][string]$RepoRoot)

    # 1) 优先当前工作树 .venv
    $local = Resolve-VenvPython -VenvDir (Join-Path $RepoRoot ".venv") -SourceLabel "local .venv"
    if ($null -ne $local) {
        return $local
    }

    # 2) 回退到 git 主工作树 .venv（支持 git worktree）
    $gitCmd = Get-Command git -ErrorAction SilentlyContinue
    if ($null -ne $gitCmd) {
        $gitRes = Invoke-QuietNative -FilePath $gitCmd.Source -Arguments @(
            "-C", $RepoRoot, "rev-parse", "--git-common-dir"
        )
        if ($gitRes.ExitCode -eq 0 -and $gitRes.Output) {
            $commonDir = (($gitRes.Output | Select-Object -First 1) -as [string]).Trim()
            if (-not [string]::IsNullOrWhiteSpace($commonDir)) {
                if (-not [System.IO.Path]::IsPathRooted($commonDir)) {
                    $commonDir = Join-Path $RepoRoot $commonDir
                }
                $mainRoot = Split-Path -Parent ([System.IO.Path]::GetFullPath($commonDir))
                if ($mainRoot -and ($mainRoot -ne $RepoRoot)) {
                    $mainVenv = Resolve-VenvPython -VenvDir (Join-Path $mainRoot ".venv") -SourceLabel "git main worktree .venv"
                    if ($null -ne $mainVenv) {
                        return $mainVenv
                    }
                }
            }
        }
    }

    # 3) 回退到 PATH 的 python
    $pathPy = Get-Command python -ErrorAction SilentlyContinue
    if ($null -ne $pathPy) {
        return @{
            Python          = $pathPy.Source
            ExtraPythonPath = $null
            Source          = "PATH"
        }
    }

    throw "未找到可用的 Python 解释器（本地 .venv、git 主工作树 .venv 和 PATH 均不可用）"
}

$resolved = Resolve-RepoPython -RepoRoot $root
$py = $resolved.Python
Write-Host "==> 仓库根: $root" -ForegroundColor DarkCyan
Write-Host "==> 解释器: $py [$($resolved.Source)]" -ForegroundColor DarkCyan

$hadPythonPath = Test-Path Env:PYTHONPATH
$origPythonPath = $env:PYTHONPATH
$tempBase = Join-Path ([System.IO.Path]::GetTempPath()) ("scenechoice-check-" + $PID)

try {
    if ($resolved.ExtraPythonPath) {
        if ([string]::IsNullOrWhiteSpace($origPythonPath)) {
            $env:PYTHONPATH = $resolved.ExtraPythonPath
        } else {
            $env:PYTHONPATH = "$($resolved.ExtraPythonPath);$origPythonPath"
        }
    }

    Write-Host "1/3 pytest..." -ForegroundColor Cyan
    & $py -m pytest tests/ -x -q --basetemp $tempBase
    if ($LASTEXITCODE -ne 0) { throw "pytest 失败 (exit $LASTEXITCODE)" }

    Write-Host "2/3 语法 (compileall app tests scripts)..." -ForegroundColor Cyan
    $compileTargets = @("app", "tests", "scripts") | Where-Object { Test-Path (Join-Path $root $_) }
    & $py -m compileall -q @compileTargets
    if ($LASTEXITCODE -ne 0) { throw "compileall 失败 (exit $LASTEXITCODE)" }

    Write-Host "3/3 ruff..." -ForegroundColor Cyan
    $ruffCheck = Invoke-QuietNative -FilePath $py -Arguments @("-m", "ruff", "--version")
    if ($ruffCheck.ExitCode -eq 0) {
        & $py -m ruff check app/
        if ($LASTEXITCODE -ne 0) { throw "ruff 发现问题 (exit $LASTEXITCODE)" }
    } else {
        Write-Host "    (未安装 ruff，跳过)" -ForegroundColor Yellow
    }

    Write-Host "OK 全部通过" -ForegroundColor Green
} finally {
    if ($hadPythonPath) {
        $env:PYTHONPATH = $origPythonPath
    } else {
        Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue
    }
    if (Test-Path $tempBase) {
        Remove-Item -Recurse -Force $tempBase -ErrorAction SilentlyContinue
    }
}
