if (Test-Path 'scripts\git_verify.txt') {
    Get-Content 'scripts\git_verify.txt'
} else {
    Write-Output 'NO_FILE'
}
