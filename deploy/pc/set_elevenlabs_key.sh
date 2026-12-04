#!/usr/bin/env bash
# Store the ElevenLabs API key in ~/.config/amigo-kms/kms.env without showing it, then restart the API.
#   bash deploy/pc/set_elevenlabs_key.sh
# The key is the secret one (starts with sk_), shown once when it is created on elevenlabs.io - not the key's ID.
set -euo pipefail
ENV=$HOME/.config/amigo-kms/kms.env
read -rsp "Paste the ElevenLabs API key (sk_...), then Enter: " K; echo
case "$K" in
  sk_*) ;;
  "") echo "nothing pasted; nothing changed"; exit 1 ;;
  *) echo "that does not start with sk_ (an API key ID?); nothing changed"; exit 1 ;;
esac
if grep -q '^MKS_ELEVENLABS_API_KEY=' "$ENV"; then
  K="$K" python3 -c 'import os,re,sys; p=sys.argv[1]; s=open(p).read(); s=re.sub(r"^MKS_ELEVENLABS_API_KEY=.*$", lambda m: "MKS_ELEVENLABS_API_KEY="+os.environ["K"], s, flags=re.M); open(p,"w").write(s)' "$ENV"
else
  printf 'MKS_ELEVENLABS_API_KEY=%s\n' "$K" >> "$ENV"
fi
unset K
chmod 600 "$ENV"
systemctl --user restart amigo-kms-api
echo "saved; the API is restarting"
