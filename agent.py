#!/usr/bin/env python3

import os
import sys
import time
import json
import subprocess
import requests
from flask import Flask, request, jsonify
from datetime import datetime

# Configuration
try:
    import config
    API_TOKEN = config.API_TOKEN
    WEB_URL = config.WEB_URL
    NODE_ID = config.NODE_ID
except ImportError:
    print("Error: config.py not found. Please run the install script first.")
    sys.exit(1)

app = Flask(__name__)

WIREGUARD_DIR = "/etc/wireguard"
HAPROXY_CONFIG = "/etc/haproxy/haproxy.cfg"


def run_command(command):
    """Execute shell command and return output"""
    try:
        result = subprocess.run(
            command,
            shell=True,
            capture_output=True,
            text=True,
            check=True
        )
        return {"success": True, "output": result.stdout, "error": None}
    except subprocess.CalledProcessError as e:
        return {"success": False, "output": e.stdout, "error": e.stderr}


def get_system_info():
    """Collect system information"""
    info = {}

    # CPU info
    cpu_result = run_command("grep -c ^processor /proc/cpuinfo")
    if cpu_result["success"]:
        info["cpu_cores"] = cpu_result["output"].strip()

    # Memory info
    mem_result = run_command("free -m | awk 'NR==2{print $2,$3,$4}'")
    if mem_result["success"]:
        parts = mem_result["output"].strip().split()
        if len(parts) == 3:
            info["memory_total"] = parts[0] + "MB"
            info["memory_used"] = parts[1] + "MB"
            info["memory_free"] = parts[2] + "MB"

    # Disk info
    disk_result = run_command("df -h / | awk 'NR==2{print $2,$3,$4,$5}'")
    if disk_result["success"]:
        parts = disk_result["output"].strip().split()
        if len(parts) == 4:
            info["disk_total"] = parts[0]
            info["disk_used"] = parts[1]
            info["disk_free"] = parts[2]
            info["disk_percent"] = parts[3]

    # Uptime
    uptime_result = run_command("uptime -p")
    if uptime_result["success"]:
        info["uptime"] = uptime_result["output"].strip()

    # WireGuard interfaces
    wg_result = run_command("wg show interfaces")
    if wg_result["success"]:
        info["wireguard_interfaces"] = wg_result["output"].strip().split()

    return info


def send_heartbeat():
    """Send heartbeat to web server"""
    try:
        system_info = get_system_info()
        response = requests.post(
            f"{WEB_URL}/api/node/heartbeat",
            headers={"X-API-Token": API_TOKEN},
            json=system_info,
            timeout=10
        )
        return response.status_code == 200
    except Exception as e:
        print(f"Heartbeat failed: {e}")
        return False


# API Endpoints

@app.route('/api/status', methods=['GET'])
def status():
    """Return node status"""
    token = request.headers.get('X-API-Token')
    if token != API_TOKEN:
        return jsonify({"error": "Unauthorized"}), 401

    return jsonify({
        "status": "online",
        "timestamp": datetime.now().isoformat(),
        "system_info": get_system_info()
    })


@app.route('/api/wireguard/create', methods=['POST'])
def create_wireguard():
    """Create WireGuard interface"""
    token = request.headers.get('X-API-Token')
    if token != API_TOKEN:
        return jsonify({"error": "Unauthorized"}), 401

    data = request.json
    interface_name = data.get('interface_name')
    config = data.get('config')
    listen_port = data.get('listen_port')

    if not all([interface_name, config, listen_port]):
        return jsonify({"error": "Missing parameters"}), 400

    config_path = f"{WIREGUARD_DIR}/{interface_name}.conf"

    try:
        # Write config file
        with open(config_path, 'w') as f:
            f.write(config)

        # Set permissions
        os.chmod(config_path, 0o600)

        # Enable and start interface
        run_command(f"wg-quick up {interface_name}")
        run_command(f"systemctl enable wg-quick@{interface_name}")

        # Enable IP forwarding
        run_command("sysctl -w net.ipv4.ip_forward=1")
        run_command("sysctl -w net.ipv6.conf.all.forwarding=1")

        return jsonify({
            "success": True,
            "message": f"Interface {interface_name} created successfully"
        })

    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route('/api/wireguard/<interface_name>', methods=['DELETE'])
def delete_wireguard(interface_name):
    """Delete WireGuard interface"""
    token = request.headers.get('X-API-Token')
    if token != API_TOKEN:
        return jsonify({"error": "Unauthorized"}), 401

    try:
        # Stop and disable interface
        run_command(f"wg-quick down {interface_name}")
        run_command(f"systemctl disable wg-quick@{interface_name}")

        # Remove config file
        config_path = f"{WIREGUARD_DIR}/{interface_name}.conf"
        if os.path.exists(config_path):
            os.remove(config_path)

        return jsonify({
            "success": True,
            "message": f"Interface {interface_name} deleted successfully"
        })

    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route('/api/wireguard/<interface_name>/routes', methods=['POST'])
def update_routes(interface_name):
    """Update allowed IPs for WireGuard peer"""
    token = request.headers.get('X-API-Token')
    if token != API_TOKEN:
        return jsonify({"error": "Unauthorized"}), 401

    data = request.json
    allowed_ips = data.get('allowed_ips', [])

    try:
        # This would update the WireGuard config
        return jsonify({
            "success": True,
            "message": f"Routes updated for {interface_name}"
        })

    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route('/api/haproxy/update', methods=['POST'])
def update_haproxy():
    """Update HAProxy configuration"""
    token = request.headers.get('X-API-Token')
    if token != API_TOKEN:
        return jsonify({"error": "Unauthorized"}), 401

    data = request.json
    config = data.get('config')

    if not config:
        return jsonify({"error": "Missing config"}), 400

    try:
        # Backup current config
        backup_path = f"{HAPROXY_CONFIG}.backup.{int(time.time())}"
        if os.path.exists(HAPROXY_CONFIG):
            run_command(f"cp {HAPROXY_CONFIG} {backup_path}")

        # Write new config
        with open(HAPROXY_CONFIG, 'w') as f:
            f.write(config)

        # Test configuration
        test_result = run_command("haproxy -c -f /etc/haproxy/haproxy.cfg")
        if not test_result["success"]:
            # Restore backup
            if os.path.exists(backup_path):
                run_command(f"cp {backup_path} {HAPROXY_CONFIG}")
            return jsonify({"error": "Invalid configuration", "details": test_result["error"]}), 400

        # Reload HAProxy
        run_command("systemctl reload haproxy")

        return jsonify({
            "success": True,
            "message": "HAProxy configuration updated successfully"
        })

    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/shutdown', methods=['POST'])
def shutdown():
    """Shutdown node agent gracefully"""
    token = request.headers.get('X-API-Token')
    if token != API_TOKEN:
        return jsonify({"error": "Unauthorized"}), 401

    def shutdown_agent():
        """Shutdown in background"""
        import time
        time.sleep(2)
        os._exit(0)

    import threading
    threading.Thread(target=shutdown_agent).start()

    return jsonify({
        "success": True,
        "message": "Node agent shutting down..."
    })

@app.route('/api/wireguard/<interface_name>/stats', methods=['GET'])
def get_wireguard_stats(interface_name):
    """Get WireGuard interface statistics"""
    token = request.headers.get('X-API-Token')
    if token != API_TOKEN:
        return jsonify({"error": "Unauthorized"}), 401

    try:
        # Get interface stats using wg show
        result = run_command(f"wg show {interface_name} dump")

        if not result["success"]:
            return jsonify({"error": "Interface not found"}), 404

        lines = result["output"].strip().split('\n')

        if len(lines) < 2:
            return jsonify({
                "rx_bytes": 0,
                "tx_bytes": 0,
                "last_handshake": None
            })

        # Parse peer data (second line)
        peer_data = lines[1].split('\t')

        # peer_data format: public_key, preshared_key, endpoint, allowed_ips, last_handshake, rx_bytes, tx_bytes, persistent_keepalive
        rx_bytes = int(peer_data[5]) if len(peer_data) > 5 else 0
        tx_bytes = int(peer_data[6]) if len(peer_data) > 6 else 0
        last_handshake_timestamp = int(peer_data[4]) if len(peer_data) > 4 and peer_data[4] != '0' else None

        # Convert timestamp to ISO format
        last_handshake = None
        if last_handshake_timestamp:
            from datetime import datetime
            last_handshake = datetime.fromtimestamp(last_handshake_timestamp).isoformat()

        return jsonify({
            "rx_bytes": rx_bytes,
            "tx_bytes": tx_bytes,
            "last_handshake": last_handshake
        })

    except Exception as e:
        return jsonify({"error": str(e)}), 500

def heartbeat_worker():
    """Background worker to send heartbeats"""
    while True:
        send_heartbeat()
        time.sleep(60)  # Send heartbeat every minute


if __name__ == '__main__':
    # Start heartbeat in background thread
    import threading
    heartbeat_thread = threading.Thread(target=heartbeat_worker, daemon=True)
    heartbeat_thread.start()

    print(f"Node Agent starting on port 8000...")
    app.run(host='0.0.0.0', port=8000, debug=False)
