FROM nginx:alpine
COPY nginx.conf /etc/nginx/nginx.conf
COPY site/index.html site/demo.js site/demo.css site/icon.png /srv/demo/
USER nginx
ENTRYPOINT ["nginx", "-g", "daemon off;"]
