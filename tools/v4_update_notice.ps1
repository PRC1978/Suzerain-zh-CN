function Show-PatchUpdate {
    if ($Offline) { return }

    $repository = 'PRC1978/Suzerain-zh-CN-Completion'
    try {
        $releases = Invoke-RestMethod -Uri "https://api.github.com/repos/$repository/releases?per_page=30" `
            -Headers @{ Accept = 'application/vnd.github+json'; 'User-Agent' = 'Suzerain-Zh-CN-Preview' } `
            -TimeoutSec 4 -ErrorAction Stop
    }
    catch {
        Write-Host '更新提示暂不可用，本地版本检查仍可进行。' -ForegroundColor DarkYellow
        return
    }

    $prefix = '^v' + [regex]::Escape([string]$manifest.game_version) + '-r(?<revision>[1-9][0-9]{0,5})$'
    $newest = 0
    foreach ($release in $releases) {
        if (-not $release.draft -and $release.tag_name -match $prefix) {
            $newest = [Math]::Max($newest, [int]$Matches.revision)
        }
    }
    if ($newest -gt [int]$manifest.patch_revision) {
        Write-Host "发现同版游戏可用的汉化 R$newest。当前本地包为 R$($manifest.patch_revision)。" -ForegroundColor Cyan
        Write-Host "https://github.com/$repository/releases/tag/v$($manifest.game_version)-r$newest"
    }
    elseif ($newest -gt 0) {
        Write-Host "本地汉化 R$($manifest.patch_revision) 已达到公开版本。"
    }
    else {
        Write-Host '当前游戏版本还没有公开的汉化更新记录。'
    }
}
