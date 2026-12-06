FROM nginx:1.31.10@sha256:a786635fd3c7b9a57ea089ab1c0713e510f3b548b65fe699ce3d59e4a926b37e

RUN rm /etc/nginx/conf.d/default.conf
COPY nginx.conf /etc/nginx/nginx.conf
RUN mkdir -p /var/cache/nginx/pages
COPY errors /usr/share/nginx/errors
# The image renders /etc/nginx/templates/*.template into /etc/nginx/conf.d at start, replacing the
# environment variables matched by NGINX_ENVSUBST_FILTER only (nginx's own $variables stay).
COPY nginx.conf.template /etc/nginx/templates/default.conf.template
# NGINX_RESOLVER: DNS server of the container network (Docker: 127.0.0.11; Podman: the network
# gateway; Kubernetes: kube-dns). NGINX_UPSTREAM: the application, host:port.
ENV NGINX_ENVSUBST_FILTER=^NGINX_(RESOLVER|UPSTREAM)$ \
    NGINX_RESOLVER=127.0.0.11 \
    NGINX_UPSTREAM=web:8000
