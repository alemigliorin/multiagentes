# Portal de viagens: site estático servido pelo nginx.
# O supabase-js vem do npm, numa versão fixa, e fica junto com o site (sem CDN de terceiros no navegador).

FROM node:22-alpine AS preparo
WORKDIR /preparo
RUN npm install --ignore-scripts --no-audit --no-fund --omit=dev @supabase/supabase-js@2.120.0
COPY app.js ./app.mjs
# Pega erro de sintaxe antes de publicar
RUN node --check app.mjs

FROM nginx:1.29-alpine
ARG VERSAO=local
ARG SUPABASE_URL=""
ARG SUPABASE_KEY=""
ARG API_URL=""
COPY nginx.conf /etc/nginx/conf.d/default.conf
# Configuração errada quebra o build (no CI), não o site no ar
RUN nginx -t
COPY index.html app.js estilo.css manifest.webmanifest icone-180.png icone-192.png icone-512.png /usr/share/nginx/html/
COPY fotos /usr/share/nginx/html/fotos
COPY --from=preparo /preparo/node_modules/@supabase/supabase-js/dist/umd/supabase.js /usr/share/nginx/html/vendor/supabase.js
# Sem as variáveis (build de PR), o site abre em modo demonstração; sem API_URL, sem os botões do Planejador
RUN printf "export const CONFIG = { supabaseUrl: '%s', supabaseKey: '%s', apiUrl: '%s' };\n" "$SUPABASE_URL" "$SUPABASE_KEY" "$API_URL" > /usr/share/nginx/html/config.js \
 && printf '%s\n' "$VERSAO" > /usr/share/nginx/html/versao.txt
HEALTHCHECK --interval=10s --timeout=5s --retries=3 CMD wget -qO /dev/null http://127.0.0.1/versao.txt || exit 1
