[CmdletBinding()]
param(
    [Parameter(Mandatory = $true, Position = 0)]
    [ValidateNotNullOrEmpty()]
    [string] $ZipPath,

    [ValidateNotNullOrEmpty()]
    [string] $ExtractTo,

    [switch] $Install,

    [string] $GameRoot,

    [switch] $Offline
)

$officialSha256 = '86815F28FE0B3D80989755F787A9716608DDFE73102F4245B04B40A6C8F537EF'
$releasePage = 'https://github.com/PRC1978/Suzerain-zh-CN-Completion/releases/tag/v4.0.0-r4'
$stagedZip = $null
$archiveStream = $null

try {
    if ($Install -and -not $ExtractTo) { throw 'Use -ExtractTo to choose a new folder for the installer and its restore files.' }
    if (($GameRoot -or $Offline) -and -not $Install) { throw 'Use -Install with -GameRoot or -Offline.' }
    $source = Get-Item -LiteralPath $ZipPath -ErrorAction Stop
    if ($source -isnot [IO.FileInfo]) { throw 'The archive path must refer to a file.' }

    $archivePath = $source.FullName
    if ($ExtractTo) {
        $stagedZip = [IO.Path]::GetTempFileName()
        [IO.File]::Copy($archivePath, $stagedZip, $true)
        $archivePath = $stagedZip
    }

    $archiveStream = [IO.File]::Open($archivePath, 'Open', 'Read', 'Read')
    $actualSha256 = (Get-FileHash -InputStream $archiveStream -Algorithm SHA256 -ErrorAction Stop).Hash
    if ($actualSha256 -ne $officialSha256) {
        Write-Error "Archive does not match the published R4 ZIP. Download it from $releasePage" -ErrorAction Continue
        exit 1
    }

    if ($ExtractTo) {
        $destination = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($ExtractTo)
        if (Test-Path -LiteralPath $destination) { throw 'Choose a new extraction folder.' }
        Add-Type -AssemblyName System.IO.Compression.FileSystem -ErrorAction Stop
        # Keep the verified file open with read-only sharing through extraction.
        [IO.Compression.ZipFile]::ExtractToDirectory($stagedZip, $destination)
        Write-Output "Extracted the verified R4 ZIP to $destination"
    } else {
        Write-Output 'SHA-256 matches the published R4 ZIP.'
    }
} catch {
    Write-Error $_.Exception.Message -ErrorAction Continue
    exit 2
} finally {
    if ($archiveStream) { $archiveStream.Dispose() }
    if ($stagedZip) { [IO.File]::Delete($stagedZip) }
}

if ($Install) {
    $ErrorActionPreference = 'Stop'
    & (Join-Path $destination 'tools\v4_install.ps1') -GameRoot $GameRoot -Offline:$Offline
}
