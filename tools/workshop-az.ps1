param(
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$AzureArguments
)

$ErrorActionPreference = 'Stop'

if (-not $AzureArguments) {
    throw 'Supply an Azure CLI command, for example: .\tools\workshop-az.ps1 account show'
}

$workspaceRoot = [IO.Path]::GetFullPath((Split-Path -Parent $PSScriptRoot))
$currentDirectory = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath('.')
$workspacePrefix = $workspaceRoot.TrimEnd('\') + '\'
if (
    -not $currentDirectory.Equals($workspaceRoot, [StringComparison]::OrdinalIgnoreCase) -and
    -not $currentDirectory.StartsWith($workspacePrefix, [StringComparison]::OrdinalIgnoreCase)
) {
    throw "Run this helper from $workspaceRoot or one of its subdirectories."
}

$az = Get-Command az -CommandType Application -ErrorAction Stop | Select-Object -First 1
$configDirectory = Join-Path $workspaceRoot '.local\azure'
$previousConfigDirectory = $env:AZURE_CONFIG_DIR
$previousBrokerSetting = $env:AZURE_CORE_ENABLE_BROKER_ON_WINDOWS

try {
    New-Item -ItemType Directory -Path $configDirectory -Force | Out-Null
    $env:AZURE_CONFIG_DIR = $configDirectory
    $env:AZURE_CORE_ENABLE_BROKER_ON_WINDOWS = 'false'
    & $az.Source @AzureArguments
    $azureExitCode = $LASTEXITCODE
}
finally {
    $env:AZURE_CONFIG_DIR = $previousConfigDirectory
    $env:AZURE_CORE_ENABLE_BROKER_ON_WINDOWS = $previousBrokerSetting
}

exit $azureExitCode
