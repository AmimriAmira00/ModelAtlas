FROM node:24-alpine AS build
WORKDIR /web
COPY package*.json ./
RUN npm ci --ignore-scripts
COPY . .
RUN npm run build
FROM caddy:2-alpine
COPY --from=build /web/dist /srv
COPY Caddyfile /etc/caddy/Caddyfile
