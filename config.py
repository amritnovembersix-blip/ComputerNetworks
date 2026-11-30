"""Load a topology file and stop with a clear message if it is wrong."""
import json


class ConfigError(Exception):
    pass


def load(path):
    try:
        with open(path) as f:
            cfg = json.load(f)
    except (OSError, ValueError) as e:
        raise ConfigError(f"can't read {path}: {e}")
    nodes = cfg.get("nodes", {})
    ports = set()
    for name, n in nodes.items():
        if n.get("kind") not in ("host", "router") or "port" not in n:
            raise ConfigError(f"{name} needs a kind (host or router) and a port")
        if n["port"] in ports:
            raise ConfigError(f"port {n['port']} is used twice")
        ports.add(n["port"])
        for nb in n.get("neighbors", []):
            if name not in nodes.get(nb, {}).get("neighbors", []):
                raise ConfigError(f"link {name}-{nb} must be listed on both nodes")
        if n["kind"] == "router" and "routes" not in n:
            raise ConfigError(f"router {name} has no routes")
    return cfg
