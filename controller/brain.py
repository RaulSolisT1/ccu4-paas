import os
import json
import time
import subprocess

import requests
from aws_node import spawn, terminate, log, NODE_PORT

PROM = os.getenv("PROM_URL", "http://localhost:9090")
LOCAL_NODES = int(os.getenv("LOCAL_NODES", "2"))
MAX_AWS = int(os.getenv("MAX_AWS", "2"))
HIGH = float(os.getenv("RPS_HIGH_PER_NODE", "60"))
LOW = float(os.getenv("RPS_LOW_PER_NODE", "15"))
UP_SECS = int(os.getenv("UP_SECS", "30"))
DOWN_SECS = int(os.getenv("DOWN_SECS", "120"))
COOLDOWN = int(os.getenv("COOLDOWN", "60"))
DRAIN = int(os.getenv("DRAIN", "20"))
BASE = os.path.dirname(os.path.abspath(__file__))
UPSTREAM = os.path.join(BASE, "../nginx/upstream.conf")
TARGETS = os.path.join(BASE, "../monitoring/targets/aws.json")

aws_nodes = []


def query_rps():
    q = "sum(rate(http_requests_total[30s]))"
    res = requests.get(f"{PROM}/api/v1/query", params={"query": q},
                       timeout=5).json()["data"]["result"]
    return float(res[0]["value"][1]) if res else 0.0


def publish_routes():
    # escribir en el mismo archivo (no reemplazarlo) para no romper el bind mount
    lines = ["server api:8000;"] + [f"server {n['ip']}:{NODE_PORT};" for n in aws_nodes]
    with open(UPSTREAM, "w") as f:
        f.write("\n".join(lines) + "\n")
    with open(TARGETS, "w") as f:
        json.dump([{"targets": [f"{n['ip']}:{NODE_PORT}"],
                    "labels": {"node": "aws"}} for n in aws_nodes], f)
    subprocess.run(["docker", "exec", "lb", "nginx", "-t"], check=True)
    subprocess.run(["docker", "exec", "lb", "nginx", "-s", "reload"], check=True)
    log("ROUTES upstream.conf actualizado:\n" + "\n".join(lines))


def scale_out():
    node = spawn()
    aws_nodes.append(node)
    publish_routes()


def scale_in():
    node = aws_nodes.pop()
    publish_routes()            # 1) sacar del pool
    log(f"DRAIN esperando {DRAIN}s conexiones activas de {node['ip']}")
    time.sleep(DRAIN)           # 2) dejar terminar conexiones
    terminate(node)             # 3) destruir


def main():
    high_since = low_since = None
    last_action = 0
    publish_routes()
    log(f"BRAIN iniciado HIGH={HIGH} LOW={LOW} UP={UP_SECS}s "
        f"DOWN={DOWN_SECS}s COOLDOWN={COOLDOWN}s")
    try:
        while True:
            now = time.time()
            rps = query_rps()
            nodes = LOCAL_NODES + len(aws_nodes)
            per = rps / nodes
            high_since = (high_since or now) if per > HIGH else None
            low_since = (low_since or now) if (per < LOW and aws_nodes) else None
            in_cd = now - last_action < COOLDOWN
            log(f"rps={rps:.1f} nodos={nodes} rps/nodo={per:.1f} cooldown={in_cd}")

            if (high_since and now - high_since >= UP_SECS and not in_cd
                    and len(aws_nodes) < MAX_AWS):
                log("DECISION scale-out")
                try:
                    scale_out()
                except Exception as e:
                    log(f"ERROR en scale-out: {e}")
                last_action, high_since = time.time(), None
            elif (low_since and now - low_since >= DOWN_SECS and not in_cd
                  and rps / max(nodes - 1, 1) < HIGH):
                log("DECISION scale-in")
                scale_in()
                last_action, low_since = time.time(), None
            time.sleep(5)
    except KeyboardInterrupt:
        log("BRAIN detenido, limpiando nodos AWS")
    finally:
        while aws_nodes:
            terminate(aws_nodes.pop())
        publish_routes()


if __name__ == "__main__":
    main()
