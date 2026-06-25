#!/bin/bash

# SECD Production Deployment Script
# This script automates the deployment process for production environments

set -e  # Exit on error

echo "============================================"
echo "  SECD Production Deployment Script"
echo "============================================"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Configuration
PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_DIR="$PROJECT_DIR/Backend"
FRONTEND_DIR="$PROJECT_DIR/Frontend"
BACKUP_DIR="/var/backups/secd"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)

# Functions
print_step() {
    echo -e "\n${GREEN}➜ $1${NC}"
}

print_warning() {
    echo -e "${YELLOW}⚠ $1${NC}"
}

print_error() {
    echo -e "${RED}✗ $1${NC}"
}

check_requirements() {
    print_step "Checking system requirements..."
    
    # Check Python
    if ! command -v python3 &> /dev/null; then
        print_error "Python 3 is not installed"
        exit 1
    fi
    
    # Check Node.js
    if ! command -v node &> /dev/null; then
        print_error "Node.js is not installed"
        exit 1
    fi
    
    # Check MySQL
    if ! command -v mysql &> /dev/null; then
        print_error "MySQL is not installed"
        exit 1
    fi
    
    # Check Nginx (optional but recommended)
    if ! command -v nginx &> /dev/null; then
        print_warning "Nginx is not installed. Recommended for production."
    fi
    
    echo "✓ All requirements met"
}

setup_database() {
    print_step "Setting up MySQL database..."
    
    read -p "Enter MySQL root password: " -s MYSQL_ROOT_PASS
    echo
    
    # Create database and user
    mysql -u root -p"$MYSQL_ROOT_PASS" <<EOF
CREATE DATABASE IF NOT EXISTS secd_production CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER IF NOT EXISTS 'secd_user'@'localhost' IDENTIFIED BY '$(openssl rand -base64 32)';
GRANT ALL PRIVILEGES ON secd_production.* TO 'secd_user'@'localhost';
FLUSH PRIVILEGES;
EOF
    
    # Import schema
    mysql -u root -p"$MYSQL_ROOT_PASS" secd_production < "$BACKEND_DIR/schema.sql"
    
    echo "✓ Database setup complete"
}

configure_environment() {
    print_step "Configuring environment variables..."
    
    # Generate secure keys
    JWT_SECRET=$(python3 -c "import secrets; print(secrets.token_urlsafe(32))")
    SECRET_KEY=$(python3 -c "import secrets; print(secrets.token_urlsafe(32))")
    FILE_ENCRYPTION_KEY=$(python3 -c "import secrets; print(secrets.token_urlsafe(32))")
    DESKTOP_AGENT_SECRET=$(python3 -c "import secrets; print(secrets.token_urlsafe(32))")
    
    # Copy and update .env file
    cp "$BACKEND_DIR/.env.production" "$BACKEND_DIR/.env"
    
    sed -i "s/CHANGE_THIS_TO_CRYPTOGRAPHICALLY_RANDOM_SECRET_KEY_xyz123/$JWT_SECRET/g" "$BACKEND_DIR/.env"
    sed -i "s/CHANGE_THIS_TO_ANOTHER_RANDOM_SECRET_KEY_abc456/$SECRET_KEY/g" "$BACKEND_DIR/.env"
    sed -i "s/CHANGE_THIS_TO_32_BYTE_ENCRYPTION_KEY_789def/$FILE_ENCRYPTION_KEY/g" "$BACKEND_DIR/.env"
    sed -i "s/CHANGE_THIS_AGENT_SECRET_ghi012/$DESKTOP_AGENT_SECRET/g" "$BACKEND_DIR/.env"
    
    # Update production URL
    read -p "Enter your domain name (e.g., exam.yourdomain.com): " DOMAIN_NAME
    echo "VITE_API_URL=https://$DOMAIN_NAME/api" > "$FRONTEND_DIR/.env.production"
    echo "VITE_SOCKET_URL=https://$DOMAIN_NAME" >> "$FRONTEND_DIR/.env.production"
    
    echo "✓ Environment configured"
}

install_dependencies() {
    print_step "Installing dependencies..."
    
    # Backend dependencies
    cd "$BACKEND_DIR"
    python3 -m pip install -r requirements_updated.txt
    
    # Frontend dependencies
    cd "$FRONTEND_DIR"
    npm ci --production
    
    echo "✓ Dependencies installed"
}

build_frontend() {
    print_step "Building frontend for production..."
    
    cd "$FRONTEND_DIR"
    npm run build
    
    echo "✓ Frontend built successfully"
}

setup_systemd_service() {
    print_step "Setting up systemd service..."
    
    sudo tee /etc/systemd/system/secd-backend.service > /dev/null <<EOF
[Unit]
Description=SECD Backend Service
After=network.target mysql.service

[Service]
Type=simple
User=$USER
WorkingDirectory=$BACKEND_DIR
Environment="PATH=$PATH"
ExecStart=/usr/bin/python3 -m gunicorn -w 4 -b 127.0.0.1:5000 --timeout 120 app:app
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
EOF
    
    sudo systemctl daemon-reload
    sudo systemctl enable secd-backend.service
    
    echo "✓ Systemd service configured"
}

setup_nginx() {
    print_step "Setting up Nginx reverse proxy..."
    
    read -p "Enter your domain name: " DOMAIN_NAME
    
    sudo tee /etc/nginx/sites-available/secd > /dev/null <<EOF
server {
    listen 80;
    server_name $DOMAIN_NAME;
    
    # Redirect HTTP to HTTPS
    return 301 https://\$server_name\$request_uri;
}

server {
    listen 443 ssl http2;
    server_name $DOMAIN_NAME;
    
    # SSL configuration (update paths after obtaining certificates)
    ssl_certificate /etc/letsencrypt/live/$DOMAIN_NAME/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/$DOMAIN_NAME/privkey.pem;
    
    # Security headers
    add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;
    add_header X-Frame-Options "SAMEORIGIN" always;
    add_header X-Content-Type-Options "nosniff" always;
    add_header X-XSS-Protection "1; mode=block" always;
    
    # Frontend
    location / {
        root $FRONTEND_DIR/dist;
        try_files \$uri \$uri/ /index.html;
    }
    
    # Backend API
    location /api {
        proxy_pass http://127.0.0.1:5000;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
    }
    
    # WebSocket
    location /socket.io {
        proxy_pass http://127.0.0.1:5000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade \$http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host \$host;
    }
}
EOF
    
    sudo ln -sf /etc/nginx/sites-available/secd /etc/nginx/sites-enabled/
    sudo nginx -t && sudo systemctl reload nginx
    
    echo "✓ Nginx configured"
}

setup_ssl() {
    print_step "Setting up SSL certificates..."
    
    read -p "Enter your domain name: " DOMAIN_NAME
    read -p "Enter your email address: " EMAIL
    
    if command -v certbot &> /dev/null; then
        sudo certbot certonly --nginx -d "$DOMAIN_NAME" -d "www.$DOMAIN_NAME" --email "$EMAIL" --agree-tos --non-interactive
        echo "✓ SSL certificates obtained"
    else
        print_warning "Certbot not installed. Please install certbot and run: sudo certbot --nginx -d $DOMAIN_NAME"
    fi
}

setup_backup() {
    print_step "Setting up automated backups..."
    
    sudo mkdir -p "$BACKUP_DIR"
    sudo chown $USER:$USER "$BACKUP_DIR"
    
    # Create backup script
    cat > "$BACKEND_DIR/backup.sh" <<'EOF'
#!/bin/bash
BACKUP_DIR="/var/backups/secd"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)

# Backup database
mysqldump -u secd_user -p secd_production | gzip > "$BACKUP_DIR/db_$TIMESTAMP.sql.gz"

# Backup uploads
tar -czf "$BACKUP_DIR/uploads_$TIMESTAMP.tar.gz" -C /path/to/Backend uploads/

# Remove backups older than 30 days
find "$BACKUP_DIR" -name "*.gz" -mtime +30 -delete

echo "Backup completed: $TIMESTAMP"
EOF
    
    chmod +x "$BACKEND_DIR/backup.sh"
    
    # Add to crontab (daily at 2 AM)
    (crontab -l 2>/dev/null; echo "0 2 * * * $BACKEND_DIR/backup.sh") | crontab -
    
    echo "✓ Backup scheduled"
}

start_services() {
    print_step "Starting services..."
    
    sudo systemctl start secd-backend
    sudo systemctl status secd-backend --no-pager
    
    echo "✓ Services started"
}

print_summary() {
    echo ""
    echo "============================================"
    echo "  Deployment Complete!"
    echo "============================================"
    echo ""
    echo "Backend API: http://localhost:5000"
    echo "Frontend: https://$DOMAIN_NAME"
    echo ""
    echo "Default Admin Credentials:"
    echo "  Email: admin@secd.com"
    echo "  Password: admin123"
    echo ""
    echo "⚠ IMPORTANT: Change default passwords immediately!"
    echo ""
    echo "Logs:"
    echo "  Backend: journalctl -u secd-backend -f"
    echo "  Nginx: tail -f /var/log/nginx/error.log"
    echo ""
    echo "Next steps:"
    echo "  1. Change default admin password"
    echo "  2. Configure SMS gateway for OTP"
    echo "  3. Test all features in production"
    echo "  4. Set up monitoring (Prometheus/Grafana)"
    echo "  5. Review security checklist"
    echo ""
}

# Main execution
main() {
    check_requirements
    setup_database
    configure_environment
    install_dependencies
    build_frontend
    setup_systemd_service
    setup_nginx
    setup_ssl
    setup_backup
    start_services
    print_summary
}

# Run main function
main
