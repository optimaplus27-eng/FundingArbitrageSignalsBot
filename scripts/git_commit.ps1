$gitdir = Join-Path $PSScriptRoot '..\portable_git\cmd'
$gitdir = Resolve-Path $gitdir
$env:PATH = "$gitdir;$env:PATH"
Write-Output "Using git from: $gitdir"
git --version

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
