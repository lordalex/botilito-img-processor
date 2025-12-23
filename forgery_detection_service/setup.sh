#!/bin/bash

# Prompt for protocol
read -p "Do you want to use http or https? (http/https): " protocol

if [ "$protocol" == "https" ]; then
    read -p "Enter the full path to your SSL certificate file: " ssl_cert
    read -p "Enter the full path to your SSL key file: " ssl_key

    if [ ! -f "$ssl_cert" ] || [ ! -f "$ssl_key" ]; then
        echo "Error: Certificate or key file not found."
        exit 1
    fi
fi

# Create nginx directory if it doesn't exist
mkdir -p nginx

# Generate nginx.conf
if [ "$protocol" == "https" ]; then
    cat > nginx/nginx.conf <<EOL
events {}
http {
    client_max_body_size 100M;
    client_max_body_size 100M;
    server {
        listen 443 ssl;
        server_name localhost;

        ssl_certificate /etc/nginx/certs/cert.pem;
        ssl_certificate_key /etc/nginx/certs/key.pem;

        location /api {
            proxy_pass http://forgery-detector:8000;
            proxy_set_header Host \$host;
            proxy_set_header X-Real-IP \$remote_addr;
            proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
            proxy_set_header X-Forwarded-Proto \$scheme;
        }

        location / {
            proxy_pass http://frontend:5173;
            proxy_set_header Host \$host;
            proxy_set_header X-Real-IP \$remote_addr;
            proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
            proxy_set_header X-Forwarded-Proto \$scheme;
            proxy_http_version 1.1;
            proxy_set_header Upgrade \$http_upgrade;
            proxy_set_header Connection "upgrade";
        }
    }
}
EOL
else
    cat > nginx/nginx.conf <<EOL
events {}
http {
    client_max_body_size 100M;
    client_max_body_size 100M;
    server {
        listen 80;
        server_name localhost;

        location /api {
            proxy_pass http://forgery-detector:8000;
            proxy_set_header Host \$host;
            proxy_set_header X-Real-IP \$remote_addr;
            proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
            proxy_set_header X-Forwarded-Proto \$scheme;
        }

        location / {
            proxy_pass http://frontend:5173;
            proxy_set_header Host \$host;
            proxy_set_header X-Real-IP \$remote_addr;
            proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
            proxy_set_header X-Forwarded-Proto \$scheme;
            proxy_http_version 1.1;
            proxy_set_header Upgrade \$http_upgrade;
            proxy_set_header Connection "upgrade";
        }
    }
}
EOL
fi

# Generate docker-compose.yml
if [ "$protocol" == "https" ]; then
    cat > docker-compose.yml <<EOL
version: '3.8'
services:
  forgery-detector:
    build:
      context: .
      dockerfile: Dockerfile
    image: forgery-detector:latest
    ports:
      - "8000:8000"
    networks:
      - app-network

  frontend:
    build:
      context: ./frontend
      dockerfile: Dockerfile
    image: frontend:latest
    ports:
      - "5173:5173"
    networks:
      - app-network
    command: npm run dev

  nginx:
    image: nginx:latest
    ports:
      - "443:443"
    volumes:
      - ./nginx/nginx.conf:/etc/nginx/nginx.conf
      - $ssl_cert:/etc/nginx/certs/cert.pem
      - $ssl_key:/etc/nginx/certs/key.pem
    depends_on:
      - forgery-detector
      - frontend
    networks:
      - app-network

networks:
  app-network:
    driver: bridge
EOL
else
    cat > docker-compose.yml <<EOL
version: '3.8'
services:
  forgery-detector:
    build:
      context: .
      dockerfile: Dockerfile
    image: forgery-detector:latest
    ports:
      - "8000:8000"
    networks:
      - app-network

  frontend:
    build:
      context: ./frontend
      dockerfile: Dockerfile
    image: frontend:latest
    ports:
      - "5173:5173"
    networks:
      - app-network
    command: npm run dev

  nginx:
    image: nginx:latest
    ports:
      - "80:80"
    volumes:
      - ./nginx/nginx.conf:/etc/nginx/nginx.conf
    depends_on:
      - forgery-detector
      - frontend
    networks:
      - app-network

networks:
  app-network:
    driver: bridge
EOL
fi

echo "Setup complete. You can now run 'docker-compose up --build'"
