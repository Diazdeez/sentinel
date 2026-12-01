import json
import socket
import subprocess


class NetworkError(Exception):
    pass


class NetworkControl:

    def __init__(self):
        pass

    # ======================================
    # IP CONFIGURATION
    # ==================================____

    def ip_config(self):
        try:
            result = subprocess.run(
                ["ipconfig", "/all"],
                capture_output=True, text=True, timeout=30,
            )
            if result.returncode != 0:
                return f"Could not read IP config: {result.stderr.strip()}"
            return result.stdout.strip()
        except Exception as error:
            raise NetworkError(f"Could not read IP config: {error}")

    def release_renew(self, confirmed=False):
        if not confirmed:
            return "APPROVAL REQUIRED: Type YES to release and renew DHCP lease."
        try:
            subprocess.run(["ipconfig", "/release"], capture_output=True, text=True, timeout=30)
            result = subprocess.run(
                ["ipconfig", "/renew"],
                capture_output=True, text=True, timeout=60,
            )
            if result.returncode == 0:
                return "DHCP lease renewed."
            return f"DHCP renew failed: {result.stderr.strip() or result.stdout.strip()}"
        except Exception as error:
            raise NetworkError(f"DHCP renew failed: {error}")

    def dns_flush(self, confirmed=False):
        if not confirmed:
            return "APPROVAL REQUIRED: Type YES to flush DNS resolver cache."
        try:
            result = subprocess.run(
                ["ipconfig", "/flushdns"],
                capture_output=True, text=True, timeout=30,
            )
            if result.returncode == 0:
                return "DNS cache flushed."
            return f"DNS flush failed: {result.stderr.strip() or result.stdout.strip()}"
        except Exception as error:
            raise NetworkError(f"DNS flush failed: {error}")

    # ======================================
    # PING / TRACE
    # ==================================____

    def ping(self, host, count=4):
        try:
            if not 1 <= count <= 20:
                return "Count must be between 1 and 20."
            result = subprocess.run(
                ["ping", "-n", str(count), host],
                capture_output=True, text=True, timeout=30,
            )
            return result.stdout.strip() or result.stderr.strip()
        except Exception as error:
            raise NetworkError(f"Ping failed: {error}")

    def trace_route(self, host):
        try:
            result = subprocess.run(
                ["tracert", host],
                capture_output=True, text=True, timeout=60,
            )
            return result.stdout.strip() or result.stderr.strip()
        except Exception as error:
            raise NetworkError(f"Trace route failed: {error}")

    # ======================================
    # CONNECTIONS / PORTS
    # ==================================____

    def connections(self):
        try:
            result = subprocess.run(
                ["netstat", "-ano"],
                capture_output=True, text=True, timeout=30,
            )
            if result.returncode != 0:
                return f"Could not list connections: {result.stderr.strip()}"
            return result.stdout.strip()
        except Exception as error:
            raise NetworkError(f"Could not list connections: {error}")

    def port_scan(self, port):
        try:
            port = int(port)
            if not 1 <= port <= 65535:
                return "Port must be between 1 and 65535."
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(2)
            result = sock.connect_ex(("127.0.0.1", port))
            sock.close()
            if result == 0:
                return f"Port {port} is open on localhost."
            return f"Port {port} is closed on localhost."
        except Exception as error:
            raise NetworkError(f"Port scan failed: {error}")

    # ======================================
    # WI-FI
    # ==================================____

    def wifi_list(self):
        try:
            result = subprocess.run(
                ["netsh", "wlan", "show", "networks", "mode=bssid"],
                capture_output=True, text=True, timeout=30,
            )
            if result.returncode != 0:
                return f"Could not list Wi-Fi networks: {result.stderr.strip()}"
            return result.stdout.strip() or "No Wi-Fi networks found."
        except Exception as error:
            raise NetworkError(f"Could not list Wi-Fi networks: {error}")

    def wifi_connect(self, ssid, confirmed=False):
        if not confirmed:
            return f"APPROVAL REQUIRED: Type YES to connect to Wi-Fi network {ssid}."
        try:
            result = subprocess.run(
                ["netsh", "wlan", "connect", f"name={ssid}"],
                capture_output=True, text=True, timeout=30,
            )
            if result.returncode == 0:
                return f"Connected to Wi-Fi network {ssid}."
            return f"Wi-Fi connect failed: {result.stderr.strip() or result.stdout.strip()}"
        except Exception as error:
            raise NetworkError(f"Wi-Fi connect failed: {error}")

    def wifi_profiles(self):
        try:
            result = subprocess.run(
                ["netsh", "wlan", "show", "profiles"],
                capture_output=True, text=True, timeout=30,
            )
            if result.returncode != 0:
                return f"Could not list Wi-Fi profiles: {result.stderr.strip()}"
            return result.stdout.strip()
        except Exception as error:
            raise NetworkError(f"Could not list Wi-Fi profiles: {error}")

    def wifi_password(self, ssid):
        try:
            result = subprocess.run(
                ["netsh", "wlan", "show", "profile", f"name={ssid}", "key=clear"],
                capture_output=True, text=True, timeout=30,
            )
            if result.returncode != 0:
                return f"Could not read Wi-Fi password: {result.stderr.strip()}"
            return result.stdout.strip()
        except Exception as error:
            raise NetworkError(f"Could not read Wi-Fi password: {error}")

    # ======================================
    # NETWORK DRIVES
    # ==================================____

    def network_drives(self):
        try:
            result = subprocess.run(
                ["net", "use"],
                capture_output=True, text=True, timeout=30,
            )
            if result.returncode != 0:
                return f"Could not list network drives: {result.stderr.strip()}"
            return result.stdout.strip()
        except Exception as error:
            raise NetworkError(f"Could not list network drives: {error}")

    def network_drive_map(self, drive, path, confirmed=False):
        if not confirmed:
            return f"APPROVAL REQUIRED: Type YES to map {drive} to {path}."
        try:
            result = subprocess.run(
                ["net", "use", drive, path],
                capture_output=True, text=True, timeout=30,
            )
            if result.returncode == 0:
                return f"Mapped {drive} to {path}."
            return f"Network drive map failed: {result.stderr.strip() or result.stdout.strip()}"
        except Exception as error:
            raise NetworkError(f"Network drive map failed: {error}")

    def network_drive_disconnect(self, drive, confirmed=False):
        if not confirmed:
            return f"APPROVAL REQUIRED: Type YES to disconnect {drive}."
        try:
            result = subprocess.run(
                ["net", "use", drive, "/delete"],
                capture_output=True, text=True, timeout=30,
            )
            if result.returncode == 0:
                return f"Disconnected {drive}."
            return f"Network drive disconnect failed: {result.stderr.strip() or result.stdout.strip()}"
        except Exception as error:
            raise NetworkError(f"Network drive disconnect failed: {error}")

    # ======================================
    # HOSTNAME / DNS
    # ==================================____

    def hostname(self):
        try:
            return socket.gethostname()
        except Exception as error:
            raise NetworkError(f"Could not get hostname: {error}")

    def dns_lookup(self, host):
        try:
            ip = socket.gethostbyname(host)
            return f"{host} resolves to {ip}"
        except Exception as error:
            raise NetworkError(f"DNS lookup failed: {error}")


network = NetworkControl()
