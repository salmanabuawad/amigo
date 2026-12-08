#!/usr/bin/env bash
# Install / update the Amigo app on the server (185.229.226.37): static admin portal + nginx site + TLS.
# The knowledge service runs on the AI PC (deploy/pc/install_pc.sh) and reaches this host through its tunnel.
#
#   scp portal.tgz deploy/server/{install_server.sh,amigo.kortexd.com.conf,amigo-node.sh} root@185.229.226.37:/tmp/amigo/
#   ssh root@185.229.226.37 'bash /tmp/amigo/install_server.sh /tmp/amigo/portal.tgz'
set -euo pipefail
PORTAL=${1:?usage: install_server.sh portal.tgz}
HERE=$(cd "$(dirname "$0")" && pwd)
DOMAIN=amigo.kortexd.com
WWW=/var/www/amigo-kms
SITE=/etc/nginx/sites-available/$DOMAIN

echo "== portal -> $WWW"
rm -rf $WWW.new && mkdir -p $WWW.new
tar -xzf "$PORTAL" -C $WWW.new
[ -s $WWW.new/static/index.html ] || { echo "portal archive has no static/index.html"; exit 1; }
rm -rf $WWW.old; [ -d $WWW ] && mv $WWW $WWW.old; mv $WWW.new $WWW
chown -R root:root $WWW && find $WWW -type d -exec chmod 755 {} + && find $WWW -type f -exec chmod 644 {} +

echo "== TLS certificate"
if [ ! -s /etc/letsencrypt/live/$DOMAIN/fullchain.pem ]; then
  cat > $SITE <<NGINX
server {
    listen 80;
    listen [::]:80;
    server_name $DOMAIN;
    location /.well-known/acme-challenge/ { root /var/www/html; }
    location / { return 503; }
}
NGINX
  ln -sf $SITE /etc/nginx/sites-enabled/$DOMAIN
  nginx -t -q && systemctl reload nginx
  certbot certonly --webroot -w /var/www/html -d $DOMAIN --non-interactive --keep-until-expiring
fi

echo "== AMIGO node cluster (amigo-node: primary node and fallback)"
install -m 755 $HERE/amigo-node.sh /usr/local/sbin/amigo-node
amigo-node init

echo "== nginx site"
cp $HERE/$DOMAIN.conf $SITE
ln -sf $SITE /etc/nginx/sites-enabled/$DOMAIN
nginx -t -q && systemctl reload nginx
echo "== check"
curl -s -o /dev/null -w "portal %{http_code}\n" -H "Host: $DOMAIN" https://127.0.0.1/ -k
curl -s -m 5 -w "\nnode %{http_code}\n" 127.0.0.1:18125/api/health || echo "node: tunnel not connected yet"
