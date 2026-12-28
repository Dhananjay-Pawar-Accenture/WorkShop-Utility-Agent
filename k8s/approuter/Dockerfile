FROM node:20-slim
WORKDIR /app
COPY package.json ./
RUN npm install --omit=dev && chown -R 1000:1000 /app
# xs-app.json is mounted from the ConfigMap at /app/xs-app.json
USER 1000
EXPOSE 5000
CMD ["npm", "start"]
