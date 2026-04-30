<#
.SYNOPSIS
    Memory Vault Management Script - Optimized for performance and reliability.

.SETUP_OPTION_A (Run from any folder)
    1. Open PowerShell: notepad $PROFILE
    2. Add: function Manage-Vault { & "C:\Scripts\Manage-Vault.ps1" @args }
    3. Reload: . $PROFILE
#>

# --- CONFIGURATION (Absolute Paths) ---
$ProjectRoot = "C:\junk\programs\memoryVault\personal_memory_app"
$VenvPython  = "$ProjectRoot\.venv\Scripts\python.exe"
$McpScript   = "$ProjectRoot\my_mcp_server.py"
$TestScript  = "$ProjectRoot\tests\test_web_and_mcp.py"

# --- PRE-FLIGHT CHECKS ---
if (-not (Test-Path $ProjectRoot)) {
    Write-Error "Project root not found at $ProjectRoot. Please check the path."
    exit 1
}

function Stop-ExistingInstances {
    [CmdletBinding()]
    param()
    
    Write-Host "Checking for existing Memory Vault processes..." -ForegroundColor DarkGray
    
    # PERFORMANCE OPTIMIZATION: Filter processes at the OS level rather than in PowerShell
    # This is significantly faster than Get-CimInstance for high-frequency calls
    $Targets = @("my_mcp_server.py", "test_web_and_mcp.py")
    $query = $Targets -join "|"
    
    # Get all python processes and filter by command line
    $Procs = Get-WmiObject Win32_Process -Filter "Name = 'python.exe'" | 
             Where-Object { $_.CommandLine -match $query }

    if ($Procs) {
        $Count = ($Procs | Measure-Object).Count
        Write-Host "Stopping $Count process(es)..." -ForegroundColor Yellow
        $Procs | ForEach-Object { 
            Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue 
        }
        # Efficient wait: Wait just long enough for handles to release
        Start-Sleep -Milliseconds 500 
    }
}

param (
    [Alias("t")][switch]$Test,
    [Alias("s")][switch]$RunServer,
    [Alias("v")][switch]$VerboseOutput
)

# Set working directory to ensure relative imports in Python work correctly
Set-Location $ProjectRoot

# --- EXECUTION LOGIC ---

if ($Test) {
    Stop-ExistingInstances
    Write-Host "--- [TESTING MODE] ---" -ForegroundColor Cyan
    
    if (-not (Test-Path $VenvPython)) { 
        Write-Error "Virtual environment not found. Run 'python -m venv .venv' first."
        exit 1 
    }

    # Run pytest with the virtual environment's python
    # Added --tb=short for cleaner error reporting in the console
    & $VenvPython -m pytest $TestScript -q --tb=short
    
    if ($LASTEXITCODE -eq 0) {
        Write-Host "RESULT: PASSED" -BackgroundColor Green -ForegroundColor White
    } else {
        Write-Host "RESULT: FAILED (Exit Code: $LASTEXITCODE)" -BackgroundColor Red -ForegroundColor White
    }
} 
elseif ($RunServer) {
    Stop-ExistingInstances
    Write-Host "--- [MCP SERVER STARTING] ---" -ForegroundColor Green
    Write-Host "Binding to: $McpScript" -ForegroundColor DarkGray
    
    # The -u flag is the most critical detail for MCP; it prevents stdout buffering
    # which otherwise causes Copilot to hang indefinitely.
    & $VenvPython -u $McpScript
} 
else {
    Write-Host "`nMemory Vault CLI Utility" -ForegroundColor White -BackgroundColor DarkCyan
    Write-Host "------------------------"
    Write-Host "  -s | -RunServer : Restarts and launches the MCP bridge."
    Write-Host "  -t | -Test      : Restarts and runs the pytest suite."
    Write-Host "  -v | -Verbose   : Includes additional output details.`n"
}