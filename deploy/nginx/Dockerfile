# syntax=docker/dockerfile:1
# Public entry point: serves the website and reverse-proxies the dashboard/API.
# Build from the repository root (usually through deploy/docker-compose.yml):
#   docker build -f deploy/nginx/Dockerfile -t tunely-web .
FROM nginx:1.27-alpine

# htpasswd, for the optional dashboard login
RUN apk add --no-cache apache2-utils

COPY deploy/nginx/default.conf /etc/nginx/conf.d/default.conf
COPY deploy/nginx/40-dashboard-auth.sh /docker-entrypoint.d/40-dashboard-auth.sh
COPY frontend/website/ /usr/share/nginx/html/
RUN chmod +x /docker-entrypoint.d/40-dashboard-auth.sh && mkdir -p /etc/nginx/auth

EXPOSE 80 8080
