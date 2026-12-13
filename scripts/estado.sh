#!/usr/bin/env bash
# El historial (state/) vive en la rama "estado", separado del código de main.
#   scripts/estado.sh traer            -> deja la rama en .estado/ (DIR_ESTADO=.estado/state)
#   scripts/estado.sh guardar <motivo> -> commitea y sube los cambios de .estado/state
set -euo pipefail
RAMA=estado
DIR=.estado

case "${1:-}" in
  traer)
    if git fetch --quiet origin "$RAMA"; then
      git worktree add --quiet --detach "$DIR" "origin/$RAMA"
      git -C "$DIR" checkout --quiet -B "$RAMA"
    else
      echo "La rama $RAMA no existe: se crea vacía"
      git worktree add --quiet --orphan -b "$RAMA" "$DIR"
    fi
    mkdir -p "$DIR/state"
    ;;
  guardar)
    git -C "$DIR" config user.name "github-actions[bot]"
    git -C "$DIR" config user.email "41898282+github-actions[bot]@users.noreply.github.com"
    git -C "$DIR" add state
    if git -C "$DIR" diff --cached --quiet; then
      echo "Sin cambios en state/"
      exit 0
    fi
    git -C "$DIR" commit --quiet -m "estado: ${2:-corrida} $(date -u +%Y-%m-%dT%H:%MZ)"
    for _ in 1 2 3; do
      git -C "$DIR" push --quiet origin "$RAMA" && exit 0
      sleep 5
      git -C "$DIR" pull --rebase --quiet origin "$RAMA"
    done
    exit 1
    ;;
  *)
    echo "uso: $0 traer | guardar <motivo>" >&2
    exit 2
    ;;
esac
