#!/usr/bin/env bash
# Store the RunPod API key on this AI PC (encrypted in the database; the same setting as the portal's
# Settings -> Integrations). The key is asked for without echo and never printed or written to a file.
#
#   bash deploy/pc/set_runpod_key.sh            # enter (or replace) the key
#   bash deploy/pc/set_runpod_key.sh --clear    # remove it
set -euo pipefail
HOME_DIR=$HOME/.local/share/amigo-kms
CFG=$HOME/.config/amigo-kms
[ -x $HOME_DIR/venv/bin/python ] && [ -r $CFG/kms.env ] || { echo "the knowledge node is not installed here (deploy/pc/install_pc.sh)"; exit 1; }
set -a; . $CFG/kms.env; set +a
cd $HOME_DIR && exec $HOME_DIR/venv/bin/python -m mks.cli set-runpod-key "$@"
