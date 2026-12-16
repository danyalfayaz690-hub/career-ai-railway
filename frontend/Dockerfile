# Frontend image: static React build served by nginx.
# Build context is the repository ROOT.
# Local:   docker compose up --build
# Railway: Root Directory "/" (empty), Dockerfile Path "frontend/Dockerfile",
#          and the service variable VITE_API_URL = the backend's public https URL.

# ---- Build stage ----
FROM node:22-alpine AS build
WORKDIR /app

COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

COPY frontend/ ./

# VITE_API_URL is baked into the bundle at build time. Refuse to build without it,
# otherwise the site would silently call localhost.
ARG VITE_API_URL
RUN test -n "$VITE_API_URL" || (echo "ERROR: VITE_API_URL build argument is required (the backend's public https URL)" >&2 && exit 1)
ENV VITE_API_URL=$VITE_API_URL
RUN npm run build

# ---- Runtime stage ----
FROM nginx:1.27-alpine

# The official nginx image renders /etc/nginx/templates/*.template into conf.d using PORT.
ENV PORT=80
COPY frontend/nginx.conf.template /etc/nginx/templates/default.conf.template
COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 80
