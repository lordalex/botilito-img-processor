#!/bin/bash

# Function to prompt for input with validation
prompt_input() {
    local prompt_text="$1"
    local variable_name="$2"
    local valid_options="$3"

    while true; do
        read -p "$prompt_text" input
        if [[ -n "$valid_options" ]]; then
            if [[ "$valid_options" == *"$input"* ]]; then
                eval $variable_name="'$input'"
                break
            else
                echo "Invalid option. Please choose from: $valid_options"
            fi
        else
            eval $variable_name="'$input'"
            break
        fi
    done
}

echo "Welcome to the Node Configurator"
echo "--------------------------------"

# 1. Select Node Type
echo "Select Node Type:"
echo "1) API Only"
echo "2) API + Frontend"
prompt_input "Enter your choice (1/2): " node_type_choice "1 2"

if [ "$node_type_choice" == "1" ]; then
    NODE_TYPE="api_only"
else
    NODE_TYPE="full_stack"
fi

# 2. Select Protocol
echo "Select Protocol:"
echo "1) HTTP"
echo "2) HTTPS"
prompt_input "Enter your choice (1/2): " protocol_choice "1 2"

if [ "$protocol_choice" == "1" ]; then
    PROTOCOL="http"
else
    PROTOCOL="https"
fi

# 3. Get SSL details if HTTPS
if [ "$PROTOCOL" == "https" ]; then
    while true; do
        read -p "Enter full path to SSL Certificate (e.g., fullchain.pem): " SSL_CERT
        if [ -f "$SSL_CERT" ]; then
            break
        else
            echo "File not found: $SSL_CERT"
        fi
    done

    while true; do
        read -p "Enter full path to SSL Key (e.g., privkey.pem): " SSL_KEY
        if [ -f "$SSL_KEY" ]; then
            break
        else
            echo "File not found: $SSL_KEY"
        fi
    done
fi

# Create nginx directory if not exists
mkdir -p nginx

# --- Generate nginx.conf ---
echo "Generating nginx/nginx.conf..."

cat > nginx/nginx.conf <<EOF
events {}

http {
    client_max_body_size 100M;
    client_max_body_size 100M;
    server {
EOF

if [ "$PROTOCOL" == "https" ]; then
    cat >> nginx/nginx.conf <<EOF
        listen 443 ssl;
        server_name localhost;

        ssl_certificate /etc/nginx/certs/cert.pem;
        ssl_certificate_key /etc/nginx/certs/key.pem;
EOF
else
    cat >> nginx/nginx.conf <<EOF
        listen 80;
        server_name localhost;
EOF
fi

if [ "$NODE_TYPE" == "api_only" ]; then
    # API Only: Root routes to API
    cat >> nginx/nginx.conf <<EOF
        location / {
            proxy_pass http://forgery-detector:8000;
            proxy_set_header Host \$host;
            proxy_set_header X-Real-IP \$remote_addr;
            proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
            proxy_set_header X-Forwarded-Proto \$scheme;
        }
    }
}
EOF
else
    # Full Stack: /api routes to API, / routes to Frontend
    cat >> nginx/nginx.conf <<EOF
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
EOF
fi

# --- Generate docker-compose.yml ---
echo "Generating docker-compose.yml..."

cat > docker-compose.yml <<EOF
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

EOF

if [ "$NODE_TYPE" == "full_stack" ]; then
    cat >> docker-compose.yml <<EOF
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

EOF
fi

# Nginx Service
cat >> docker-compose.yml <<EOF
  nginx:
    image: nginx:latest
EOF

if [ "$PROTOCOL" == "https" ]; then
    cat >> docker-compose.yml <<EOF
    ports:
      - "443:443"
    volumes:
      - ./nginx/nginx.conf:/etc/nginx/nginx.conf
      - $SSL_CERT:/etc/nginx/certs/cert.pem
      - $SSL_KEY:/etc/nginx/certs/key.pem
EOF
else
    cat >> docker-compose.yml <<EOF
    ports:
      - "80:80"
    volumes:
      - ./nginx/nginx.conf:/etc/nginx/nginx.conf
EOF
fi

cat >> docker-compose.yml <<EOF
    depends_on:
      - forgery-detector
EOF

if [ "$NODE_TYPE" == "full_stack" ]; then
    cat >> docker-compose.yml <<EOF
      - frontend
EOF
fi

cat >> docker-compose.yml <<EOF
    networks:
      - app-network

networks:
  app-network:
    driver: bridge
EOF

echo "Configuration complete!"
echo "Run 'docker-compose up --build -d' to start the services."
