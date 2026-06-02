$gitdir = Resolve-Path (Join-Path $PSScriptRoot '..\portable_git\cmd')
$env:PATH = "$gitdir;$env:PATH"
Write-Output "Using git from: $gitdir"
git --version

if (-not (Test-Path .git)) {
    Write-Output 'Initializing new git repository in current directory'
    git init
}

# Local config to allow commit without global config
git config user.name 'CI Bot'
git config user.email 'ci-bot@example.com'

git add src/data/fallback_adapter.py src/core/orchestrator.py
$status = git status --porcelain
Write-Output "Status:\n$status"

$message = @'
refactor(fallback): аккумулирование partial results в fetch_many и совместимость fetch_all_enabled

- Аггрегация частичных результатов в src/data/fallback_adapter.py
- Исправлен вызов fetch_all_enabled в src/core/orchestrator.py для совместимости с функциями без аргументов
- Все unit-тесты: 39 passed
'@

git commit -m "$message"
