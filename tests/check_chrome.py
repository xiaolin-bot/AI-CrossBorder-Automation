"""检查 Chrome CDP 端口"""
import httpx

for port in [9222, 9223, 9224, 9225]:
    try:
        r = httpx.get(f"http://localhost:{port}/json/version", timeout=2)
        if r.status_code == 200:
            info = r.json()
            print(f"Chrome CDP found on port {port}")
            print(f"Browser: {info.get('browser', '?')}")
            exit(0)
    except Exception:
        pass

print("No CDP port found")
print("Will use fresh Chrome instance (may need 1688 login)")
