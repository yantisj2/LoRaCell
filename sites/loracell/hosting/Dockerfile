FROM nginx:stable-alpine
COPY default.conf /etc/nginx/conf.d/default.conf
COPY public/ /srv/loracell/
# ZIP archives can restore owner-only permissions. The worker reads public files as nginx.
RUN chmod -R a+rX /srv/loracell
EXPOSE 8080
