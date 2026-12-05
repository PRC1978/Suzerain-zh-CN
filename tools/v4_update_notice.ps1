function Show-PatchUpdate {
    if ($Offline) { return }

    $repository = 'PRC1978/Suzerain-zh-CN'
    try {
        $releases = Invoke-RestMethod -Uri "https://api.github.com/repos/$repository/releases?per_page=30" `
            -Headers @{ Accept = 'application/vnd.github+json'; 'User-Agent' = 'Suzerain-Zh-CN-Preview' } `
            -TimeoutSec 4 -ErrorAction Stop
    }
    catch {
        Write-Host '更新提示暂不可用，本地版本检查仍可进行。' -ForegroundColor DarkYellow
        return
    }

    $gameVersion = [regex]::Escape([string]$manifest.game_version)
    $steamBuild = [regex]::Escape([string]$manifest.steam_buildid)
    $legacyTag = "^v$gameVersion-r(?<revision>[1-9][0-9]{0,5})$"
    $versionTag = '^v[0-9]+\.[0-9]+\.[0-9]+$'
    $compatibility = "(?m)^<!-- suzerain-patch game=$gameVersion build=$steamBuild revision=(?<revision>[1-9][0-9]{0,5}) -->\r?$"
    $newest = 0
    $newestTag = $null
    $newestLabel = $null
    foreach ($release in $releases) {
        if ($release.draft) { continue }
        $tag = [string]$release.tag_name
        $stable = $false
        if ($tag -match $versionTag -and -not $release.prerelease -and $release.body -match $compatibility) {
            $stable = $true
            $label = $tag.Substring(1)
        } elseif ($tag -match $legacyTag) {
            $label = 'R' + $Matches.revision
        } else {
            continue
        }
        $revision = [int]$Matches.revision
        if ($revision -gt $newest -or ($revision -eq $newest -and $stable -and $newestTag -match $legacyTag)) {
            $newest = $revision
            $newestTag = $tag
            $newestLabel = $label
        }
    }
    $localLabel = if ($manifest.patch_version) { $manifest.patch_version } else { "R$($manifest.patch_revision)" }
    if ($newest -gt [int]$manifest.patch_revision) {
        Write-Host "发现同版游戏可用的汉化 $newestLabel。当前本地版本为 $localLabel。" -ForegroundColor Cyan
        Write-Host "https://github.com/$repository/releases/tag/$newestTag"
    }
    elseif ($newest -gt 0) {
        Write-Host "本地汉化 $localLabel 已达到公开版本。"
    }
    else {
        Write-Host '当前游戏版本还没有公开的汉化更新记录。'
    }
}
