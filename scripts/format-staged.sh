#!/usr/bin/env bash
set -euo pipefail

repo_root=$(git rev-parse --show-toplevel)
cd "$repo_root"

staged_files=()
while IFS= read -r file; do
  staged_files+=("$file")
done < <(
  git diff --cached --name-only --diff-filter=ACMR
)

if [ "${#staged_files[@]}" -eq 0 ]; then
  exit 0
fi

python_files=()
frontend_files=()
skipped_files=()

for file in "${staged_files[@]}"; do
  # Formatting the working tree would accidentally stage unstaged changes.
  if [ -n "$(git diff --name-only -- "$file")" ]; then
    skipped_files+=("$file")
    continue
  fi

  case "$file" in
    backend/*.py)
      python_files+=("$file")
      ;;
    frontend/*.js | frontend/*.jsx | frontend/*.ts | frontend/*.tsx | frontend/*.css | frontend/*.json)
      # Avoid reformatting npm's generated lockfile.
      [ "$file" = "frontend/package-lock.json" ] && continue
      frontend_files+=("$file")
      ;;
  esac
done

if [ "${#python_files[@]}" -gt 0 ]; then
  printf '==> Formatting staged Python files\n'
  uv run --project backend --frozen ruff format -- "${python_files[@]}"
fi

if [ "${#frontend_files[@]}" -gt 0 ]; then
  printf '==> Formatting staged frontend files\n'
  frontend_args=()
  for file in "${frontend_files[@]}"; do
    frontend_args+=("${file#frontend/}")
  done
  (
    cd frontend
    npx prettier --write -- "${frontend_args[@]}"
  )
fi

changed_files=$(git diff --name-only -- "${staged_files[@]}" || true)
if [ -n "$changed_files" ]; then
  printf '\nFormatting changed files. Review and stage them before committing:\n'
  printf '  %s\n' "$changed_files"
  exit 1
fi

if [ "${#skipped_files[@]}" -gt 0 ]; then
  printf '\nSkipped files with both staged and unstaged changes:\n'
  printf '  %s\n' "${skipped_files[@]}"
  printf 'Resolve or stage them, then run: scripts/format-staged.sh\n'
fi
