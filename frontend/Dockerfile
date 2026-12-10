FROM node:22-alpine AS builder
WORKDIR /app
COPY . .
RUN npm ci && npm run build && rm -rf node_modules

FROM nginxinc/nginx-unprivileged:stable-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=builder /app/dist /usr/share/nginx/html
EXPOSE 8080
