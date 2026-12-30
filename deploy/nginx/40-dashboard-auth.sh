#!/bin/sh
# Runs when the nginx container starts. Turns on a login for the dashboard when
# DASHBOARD_USER and DASHBOARD_PASSWORD are set; otherwise the dashboard is open.
set -eu
mkdir -p /etc/nginx/auth
if [ -n "${DASHBOARD_USER:-}" ] && [ -n "${DASHBOARD_PASSWORD:-}" ]; then
    htpasswd -bcB /etc/nginx/auth/htpasswd "$DASHBOARD_USER" "$DASHBOARD_PASSWORD" >/dev/null 2>&1
    printf 'auth_basic "Tunely dashboard";\nauth_basic_user_file /etc/nginx/auth/htpasswd;\n' \
        > /etc/nginx/auth/dashboard.conf
    echo "dashboard-auth: login enabled for user '$DASHBOARD_USER'"
else
    : > /etc/nginx/auth/dashboard.conf
    echo "dashboard-auth: WARNING no DASHBOARD_USER/DASHBOARD_PASSWORD set, the dashboard has no login"
fi
