# HomeFlexSync Node Agent

This agent runs on each node and communicates with the HomeFlexSync web interface.

## Installation

The installation script will be provided by the web interface when you create a new node.

## Manual Installation

1. Install dependencies:
```bash
apt-get update
apt-get install -y wireguard haproxy python3 python3-pip
```

2. Clone and install agent:
```bash
cd /opt
git clone https://github.com/SpigotFehlerYT/HomeFlexSync-Agentwireguard-node-agent
cd wireguard-node-agent
pip3 install -r requirements.txt
```

3. Create config.py:
```python
API_TOKEN = "your-api-token-here"
WEB_URL = "https://your-web-interface-url"
NODE_ID = 1
```

4. Create systemd service:
```bash
cat > /etc/systemd/system/wg-node-agent.service << 'EOF'
[Unit]
Description=WireGuard Node Agent
After=network.target

[Service]
Type=simple
User=root
WorkingDirectory=/opt/wireguard-node-agent
ExecStart=/usr/bin/python3 /opt/wireguard-node-agent/agent.py
Restart=always

[Install]
WantedBy=multi-user.target
EOF
```

5. Start the service:
```bash
systemctl daemon-reload
systemctl enable wg-node-agent
systemctl start wg-node-agent
```

## Features

- Automatic WireGuard interface creation/deletion
- HAProxy configuration management
- System monitoring
- Heartbeat to web interface
- RESTful API

## API Endpoints

- `GET /api/status` - Get node status
- `POST /api/wireguard/create` - Create WireGuard interface
- `DELETE /api/wireguard/<interface>` - Delete WireGuard interface
- `POST /api/wireguard/<interface>/routes` - Update routes
- `POST /api/haproxy/update` - Update HAProxy configuration
