# TrialLens pages. Build from the repository root: /evals reads evals/last.json, one folder above web/.
FROM node:22-slim AS build
WORKDIR /srv/web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web ./
COPY evals/last.json /srv/evals/last.json
# Read while the site is built, not when it runs.
ARG API_URL=http://triallens-api:8000
RUN API_URL=$API_URL npm run build && chmod -R a+rX .next

FROM node:22-slim
ENV NODE_ENV=production HOSTNAME=0.0.0.0 PORT=3000
WORKDIR /srv
COPY --from=build /srv/web/.next/standalone ./
COPY --from=build /srv/web/.next/static ./.next/static
USER node
EXPOSE 3000
CMD ["node", "server.js"]
