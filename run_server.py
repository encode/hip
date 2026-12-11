import hip

with hip.Server() as server:
    print(f"Open {server.url}")
    server.until_interrupt()
