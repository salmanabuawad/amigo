#!/usr/bin/env bash
# The AMIGO node cluster on this web server (installed as /usr/local/sbin/amigo-node by install_server.sh).
#
#   amigo-node status        # which node is primary, and which nodes are connected and answering
#   amigo-node use pc        # residents go to the AI PC; the RunPod node is the automatic fallback
#   amigo-node use pod       # residents go to the RunPod node; the AI PC is the automatic fallback
#
# Each node keeps a reverse SSH tunnel to its own port here: pc 127.0.0.1:18125, pod 127.0.0.1:18126. nginx sends
# residents to the primary and, when it does not answer, to the other node at once (amigo.kortexd.com.conf).
# The nodes do not share data: each has its own copy of the knowledge base, so changes made by administrators on
# one node are not on the other.
set -euo pipefail
CONF=/etc/nginx/amigo-nodes.conf
declare -A PORT=([pc]=18125 [pod]=18126)

write() {   # write() <primary> <fallback>
    local tmp; tmp=$(mktemp)
    cat > "$tmp" <<EOF
# written by amigo-node ($(date -Is)): primary = $1, fallback = $2
upstream amigo_node_primary {
    server 127.0.0.1:${PORT[$1]} max_fails=1 fail_timeout=15s;
    server 127.0.0.1:${PORT[$2]} backup;
    keepalive 4;
}
EOF
    install -m 644 "$tmp" "$CONF.new"; rm -f "$tmp"
    [ -f "$CONF" ] && cp -p "$CONF" "$CONF.prev"
    mv -f "$CONF.new" "$CONF"
    if ! nginx -t -q 2>/dev/null; then
        [ -f "$CONF.prev" ] && mv -f "$CONF.prev" "$CONF"
        echo "nginx rejected the change; nothing changed"; nginx -t; exit 1
    fi
    systemctl reload nginx
}

status() {
    local primary; primary=$(sed -n 's/.*primary = \([a-z]*\).*/\1/p' "$CONF" 2>/dev/null | head -1)
    echo "primary: ${primary:-?}"
    for n in pc pod; do
        local h=; curl -fsS -m 4 -o /dev/null "127.0.0.1:${PORT[$n]}/api/health" 2>/dev/null && h=answering
        printf '  %-4s port %s  %s\n' "$n" "${PORT[$n]}" "${h:-not connected}"
    done
    printf 'the site is served by: %s\n' \
        "$(curl -ks -o /dev/null -D - -H 'Host: amigo.kortexd.com' https://127.0.0.1/api/health | sed -n 's/^x-amigo-node: //Ip' | tr -d '\r')"
}

case "${1:-status}" in
    status) status ;;
    use)
        case "${2:-}" in
            pc)  write pc pod ;;
            pod) write pod pc ;;
            *)   echo "usage: amigo-node use pc|pod"; exit 1 ;;
        esac
        echo "primary is now ${2}"; status ;;
    init)   # install_server.sh: create the file once (the AI PC is primary), never overwrite a choice
        [ -f "$CONF" ] || write pc pod ;;
    *) sed -n '2,12p' "$0"; exit 1 ;;
esac
