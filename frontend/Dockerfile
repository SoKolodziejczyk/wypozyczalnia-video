FROM nginx:alpine

ENV PORT=80
ENV BACKEND_URL=http://backend:8000

COPY index.html /usr/share/nginx/html/index.html
COPY default.conf.template /etc/nginx/templates/default.conf.template

EXPOSE 80