# Versioning Guide

## Automatic Version Bumping

Versions are automatically managed by GitHub Actions when pushing to the `master` branch.

## How It Works

### Trigger
- Push to `master` branch
- Skips if last commit is "chore: bump version" (prevents infinite loop)

### Version Bump Logic

Based on commit message prefixes (Conventional Commits):

| Commit Type | Version Bump | Example |
|-------------|--------------|---------|
| `feat:` or `feature:` | **minor** (1.0.0 → 1.1.0) | `feat: add new symbol format` |
| `fix:` or `bugfix:` or `hotfix:` | **patch** (1.0.0 → 1.0.1) | `fix: handle edge case in parser` |
| `BREAKING CHANGE:` | **major** (1.0.0 → 2.0.0) | `feat: refactor API (BREAKING CHANGE)` |
| Other (`docs:`, `chore:`, `refactor:`, etc.) | **patch** (1.0.0 → 1.0.1) | `docs: update README` |

### What Happens Automatically

1. **Version file updated**: `VERSION` file is updated
2. **Commit created**: New commit "chore: bump version to X.Y.Z"
3. **Tag created**: Git tag `vX.Y.Z`
4. **Release created**: GitHub Release with auto-generated notes

## Manual Version Control

### Check Current Version
```bash
cat VERSION
# or
python main.py --version
```

### Force Version Update
```bash
echo "2.0.0" > VERSION
git add VERSION
git commit -m "chore: set version to 2.0.0"
git tag v2.0.0
git push origin master --tags
```

## Current Version: v1.0.0

### Version History
- **v1.0.0** - Initial MVP release
  - Versioning system
  - Auto-add top 10 symbols by PNL
  - OKX integration
  - Universal 1000XXX leverage token pattern

## Best Practices

### Commit Messages
Use Conventional Commits format:
```bash
# Good examples
git commit -m "feat: add support for 1000XXX tokens"
git commit -m "fix: handle empty response from Bybit"
git commit -m "docs: update symbol normalization rules"

# Avoid
git commit -m "update code"
git commit -m "fix stuff"
```

### When to Bump Manually
- Pre-release versions (v1.0.0-beta)
- Hotfixes outside normal flow
- Rollback to previous version

## GitHub Actions Workflow

File: `.github/workflows/version-bump.yml`

```yaml
on:
  push:
    branches: [master]

jobs:
  version-bump:
    # - Parse commit messages
    # - Calculate new version
    # - Update VERSION file
    # - Create tag and release
```

## Troubleshooting

### Version Not Updating
- Check if workflow ran: GitHub → Actions → Version Bump
- Verify commit messages match pattern
- Check workflow permissions

### Tag Already Exists
```bash
git tag -d vX.Y.Z
git push origin :refs/tags/vX.Y.Z
# Then re-push
```

### Manual Override
```bash
# Force specific version
echo "1.5.0" > VERSION
git add VERSION
git commit -m "chore: set version to 1.5.0"
git tag v1.5.0
git push origin master --tags
```
