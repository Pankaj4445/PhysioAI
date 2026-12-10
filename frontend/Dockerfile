FROM node:22-alpine AS builder
WORKDIR /app
COPY . .
RUN npm ci && npm run build && rm -rf node_modules

FROM nginxinc/nginx-unprivileged:stable-alpine
COPY --chmod=644 nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=builder --chown=101:101 /app/dist /usr/share/nginx/html
EXPOSE 8080
